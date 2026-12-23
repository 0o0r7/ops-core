#!/usr/bin/env python3
"""Bounded same-nonce faucet claim windows for the registered DID wallet.

Each inner window is one logical claim — one address, one nonce, one signed
payload, one fixed egress route — replayed politely while the faucet's global
queue gate answers 503 with Retry-After, and held open while the faucet
reports a transient global hold (signing held, stale reader, indexer down).

An inner window stops on any definitive outcome, on a quota rejection
(429/1015), or on an address cooldown. An edge rejection of the route itself
(Cloudflare 403) retires that exit node for the burn-list TTL and the next
inner window selects the next unburned node from the subscription — one node
per window, never mid-window rotation, never a second nonce for a request
whose outcome is uncertain. The subscription is fetched fresh each window;
node identities are never printed.
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    from .balance_sources import read_balance_with_fallback
    from .claim_outcome import classify
    from .daily_cycle import claim_faucet
    from .humanize import sleep_jitter
    from .http_helper import HTTPClientError, request as http_request
    from .singbox import SingBox, proxy_url
    from .subparse import parse_subscription
except ImportError:  # Direct execution from the flopops directory.
    from balance_sources import read_balance_with_fallback
    from claim_outcome import classify
    from daily_cycle import claim_faucet
    from humanize import sleep_jitter
    from http_helper import HTTPClientError, request as http_request
    from singbox import SingBox, proxy_url
    from subparse import parse_subscription

TOTAL_DEADLINE_SECONDS = 4500
TOTAL_MAX_REQUESTS = 80
WINDOW_SECONDS = 1080
WINDOW_MAX_REQUESTS = 25
MIN_RETRY_DELAY = 30
FUNDING_THRESHOLD_PLANCK = 2_600_000_000_000_000_000
STATE_LOG = Path("state/claim-loop.log")
STATE_JSON = Path("state/claim-window.json")
BURN_PATH = Path("state/proxy-burned.json")
BURN_TTL_SECONDS = 2 * 3600  # an edge-blocked exit route heals in a few hours
TRANSIENT_HOLDS = {
    "faucet_signing_held", "faucet_stale", "faucet_indexer_unavailable",
    "faucet_queue_full",
}
EDGE_REJECTIONS = {"http_403", "http_1015"}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def final_line(**fields: object) -> str:
    return "|".join(
        ["FINAL|mode=claim-window"] + [f"{k}={v}" for k, v in fields.items() if v is not None]
    )


def load_burn() -> dict:
    try:
        return json.loads(BURN_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_burn(burn: dict) -> None:
    now = time.time()
    live = {k: v for k, v in burn.items() if now - v.get("ts", 0) < BURN_TTL_SECONDS}
    BURN_PATH.parent.mkdir(parents=True, exist_ok=True)
    BURN_PATH.write_text(json.dumps(live, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def select_node(burn: dict) -> tuple[dict, int]:
    """First unburned node from a fresh subscription fetch; never its identity."""
    source = os.environ.get("PROXY_SUB_URL", "")
    binary = os.environ.get("OPS_CORE_SINGBOX_BINARY", "")
    if not source or not binary or not Path(binary).is_file():
        raise ValueError("proxy_unavailable")
    try:
        response = http_request(source, timeout=45, max_response_bytes=2_097_152)
    except HTTPClientError:
        raise ValueError("proxy_unavailable") from None
    nodes = parse_subscription(response.body.decode("utf-8", "replace"))
    if not nodes:
        raise ValueError("subscription_empty")
    for index, node in enumerate(nodes):
        if isinstance(node, dict) and f"{node.get('server')}:{node.get('port')}" not in burn:
            return node, index
    raise ValueError("no_unburned_nodes")


def run_window(keystore: Path, address: str, nonce: str, burn: dict,
               deadline: float, request_budget: int, args) -> tuple[dict, int]:
    """One inner window: one node, one nonce, polite replays. Returns record."""
    status, reason, claim_tx, retry_after = "not_attempted", None, None, None
    requests = 0
    node_index = -1
    try:
        node, node_index = select_node(burn)
    except ValueError as exc:
        return ({"claim": "skipped", "reason": str(exc), "requests": 0}, 0)
    with tempfile.TemporaryDirectory(prefix="claim-egress-",
                                      dir=os.environ.get("RUNNER_TEMP") or None) as workdir:
        box = SingBox(os.environ["OPS_CORE_SINGBOX_BINARY"], node, workdir=workdir)
        try:
            box.start()
        except Exception:
            return ({"claim": "skipped", "reason": "route_start_failed",
                     "node_index": node_index, "requests": 0}, 0)
        try:
            while time.monotonic() < deadline and requests < request_budget:
                requests += 1
                try:
                    status, reason, used_nonce, retry_after, tx = claim_faucet(
                        address, keystore, [], datetime.now(timezone.utc),
                        reconcile_nonce=nonce, proxy_url=proxy_url(),
                    )
                except HTTPClientError as exc:
                    # The pre-request faucet metadata read failed before any
                    # signed payload was sent. Treat it as a transient window
                    # condition and retry politely instead of aborting the run
                    # without a state record.
                    status, reason, retry_after, tx = (
                        "unknown", exc.reason, exc.retry_after_seconds, None)
                claim_tx = tx or claim_tx
                if status == "finalized":
                    break
                if status in {"pending", "unknown", "rate_limited"}:
                    delay = max(args.min_retry_delay, retry_after or 0)
                    if time.monotonic() + delay > deadline:
                        break
                    sleep_jitter(delay, delay + 8)
                    continue
                if status == "skipped" and reason in TRANSIENT_HOLDS:
                    if time.monotonic() + 120 > deadline:
                        break
                    sleep_jitter(90, 150)
                    continue
                # Definitive for this window (and possibly the route).
                break
        finally:
            box.stop()
    record = {"claim": status, "reason": reason, "requests": requests,
              "node_index": node_index, "claim_tx": claim_tx,
              "retry_after_s": retry_after}
    if status == "refused" and reason in EDGE_REJECTIONS:
        key = f"{node.get('server')}:{node.get('port')}"
        burn[key] = {"ts": time.time(), "reason": "edge_rejected"}
        save_burn(burn)
        record["reason"] = f"{reason}_route_retired"
        record["route_retired"] = True
    return record, requests


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wallet-keystore", required=True)
    parser.add_argument("--total-deadline-seconds", type=int, default=TOTAL_DEADLINE_SECONDS)
    parser.add_argument("--total-max-requests", type=int, default=TOTAL_MAX_REQUESTS)
    parser.add_argument("--window-seconds", type=int, default=WINDOW_SECONDS)
    parser.add_argument("--window-max-requests", type=int, default=WINDOW_MAX_REQUESTS)
    parser.add_argument("--min-retry-delay", type=int, default=MIN_RETRY_DELAY)
    args = parser.parse_args()

    keystore = Path(args.wallet_keystore)
    wallet = json.loads(keystore.read_text(encoding="utf-8"))
    address = wallet.get("address", "")
    if not isinstance(address, str) or not address:
        print(final_line(claim="failed", reason="wallet_address_missing"))
        return 0

    hard_deadline = time.monotonic() + args.total_deadline_seconds
    requests_total = 0
    windows = 0
    claim_status, claim_reason, claim_tx = "not_attempted", None, None
    burn = load_burn()
    balance: int | None = None

    while (time.monotonic() < hard_deadline
           and requests_total < args.total_max_requests and windows < 6):
        window_deadline = min(time.monotonic() + args.window_seconds, hard_deadline)
        budget = min(args.window_max_requests,
                     args.total_max_requests - requests_total)
        nonce = str(int(time.time() * 1000))
        record, used = run_window(keystore, address, nonce, burn,
                                  window_deadline, budget, args)
        windows += 1
        requests_total += used
        claim_status = record.get("claim", claim_status)
        claim_reason = record.get("reason", claim_reason)
        claim_tx = record.get("claim_tx") or claim_tx
        print("window %d: %s" % (windows, final_line(**{
            "claim": record.get("claim"), "reason": record.get("reason"),
            "requests": record.get("requests"), "node_index": record.get("node_index"),
        })))
        if claim_status == "finalized":
            break
        if record.get("claim") == "refused" and not record.get("route_retired"):
            break  # application-level refusal: stop the whole run
        if claim_status == "skipped" and claim_reason in {
            "proxy_unavailable", "subscription_empty", "no_unburned_nodes",
            "faucet_closed", "faucet_unfunded", "faucet_metadata_invalid",
            "claim_nonce_retired",
        }:
            break  # hard states: stop the whole run
        if time.monotonic() >= hard_deadline or requests_total >= args.total_max_requests:
            break
        wait = max(20, int(record.get("retry_after_s") or 0))
        sleep_jitter(wait, wait + 25)

    try:
        reading = read_balance_with_fallback(address)
        balance = reading.free_planck
        balance_source = reading.source
    except Exception:
        balance = None
        balance_source = "unavailable"

    funded = balance is not None and balance >= FUNDING_THRESHOLD_PLANCK
    # Same key set as before: the outcome classification lands in `reason`
    # (forwarded / skipped:<reason> / http_status_<n>) with `claim` unchanged.
    claim_reason = classify(claim_status, claim_reason)
    record = {
        "recorded_at_utc": utc_now_iso(),
        "claim": claim_status,
        "reason": claim_reason,
        "claim_tx": claim_tx,
        "requests": requests_total,
        "windows": windows,
        "routes_retired": sum(1 for v in burn.values()
                              if time.time() - v.get("ts", 0) < BURN_TTL_SECONDS),
        "owner_free_planck": str(balance) if balance is not None else None,
        "funded": funded,
    }
    STATE_LOG.parent.mkdir(parents=True, exist_ok=True)
    with STATE_LOG.open("a", encoding="utf-8") as handle:
        handle.write(
            final_line(
                claim=claim_status, reason=claim_reason, tx=claim_tx,
                requests=requests_total, windows=windows, balance=balance,
                balance_source=balance_source, funded=str(funded).lower(),
            )
            + "\n"
        )
    STATE_JSON.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(final_line(
        claim=claim_status, reason=claim_reason, tx=claim_tx,
        requests=requests_total, windows=windows, balance=balance,
        funded=str(funded).lower(),
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
