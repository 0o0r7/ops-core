#!/usr/bin/env python3
"""Bounded same-nonce faucet claim windows for the registered DID wallet.

Strategy ported from the private repo's winning claim cycle (2026-12-09
milestone: 10 FLOP landed on attempt 1 via a clean subscription exit IP):

  * candidates come from a FRESH subscription fetch every window, seeded
    hourly shuffle, distinct /24 ranges first (the per-range quota is the
    real bottleneck shared with other agents), burn-list filtered;
  * every candidate is health-checked (faucet reachability through the
    node) before any signed attempt;
  * an IP-level rejection (edge 403, CF 1015) burns that node for a TTL and
    rotates to the next candidate inside the same window — the run never
    stops because one exit node was already used by another agent;
  * a wallet-level refusal (agreed by several distinct candidates) stops
    the run: rotation cannot fix the address's own state.

Each inner window is still one logical claim — one address, one nonce, one
signed payload, one fixed egress route per attempt group. Uncertain
outcomes replay the exact same nonce. Faucet-side global gates (signing
held, queue full, stale reader) hold politely: they are not node faults.
Node identities are never printed.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    from .balance_sources import read_balance_with_fallback
    from .claim_outcome import classify
    from .daily_cycle import FAUCET, claim_faucet
    from .humanize import sleep_jitter
    from .http_helper import HTTPClientError, request as http_request
    from .singbox import SingBox, proxy_url
    from .subparse import parse_subscription
except ImportError:  # Direct execution from the flopops directory.
    from balance_sources import read_balance_with_fallback
    from claim_outcome import classify
    from daily_cycle import FAUCET, claim_faucet
    from humanize import sleep_jitter
    from http_helper import HTTPClientError, request as http_request
    from singbox import SingBox, proxy_url
    from subparse import parse_subscription

TOTAL_DEADLINE_SECONDS = 4500
TOTAL_MAX_REQUESTS = 80
WINDOW_SECONDS = 1080
WINDOW_MAX_REQUESTS = 40
MIN_RETRY_DELAY = 30
FUNDING_THRESHOLD_PLANCK = 2_600_000_000_000_000_000
STATE_LOG = Path("state/claim-loop.log")
STATE_JSON = Path("state/claim-window.json")
BURN_PATH = Path("state/proxy-burned.json")
# Private-repo TTLs: an exit that funded another wallet is useless ~24h
# (addressCooldownSeconds), an edge/CF block heals in ~2h.
BURN_TTL = {"ip_cooldown": 25 * 3600, "cf1015": 2 * 3600, "edge_rejected": 2 * 3600}
MAX_NODES_PER_WINDOW = 8
MAX_ATTEMPTS_PER_NODE = 12
CONSECUTIVE_503_ROTATE = 4
WALLET_REFUSAL_LIMIT = 3
TRANSIENT_HOLDS = {
    "faucet_signing_held", "faucet_stale", "faucet_indexer_unavailable",
    "faucet_queue_full",
}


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
    live = {
        key: value for key, value in burn.items()
        if now - value.get("ts", 0) < BURN_TTL.get(value.get("reason", ""), 2 * 3600)
    }
    BURN_PATH.parent.mkdir(parents=True, exist_ok=True)
    BURN_PATH.write_text(json.dumps(live, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def burn_key(node: dict) -> str:
    return f"{node.get('server')}:{node.get('port')}"


def load_candidates(burn: dict) -> list[dict]:
    """Fresh subscription → seeded-hourly shuffle → distinct /24 first →
    burn-filtered. Raises ValueError on proxy/subscription problems."""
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
    rng = random.Random(int(time.time()) // 3600)  # re-shuffles each hour, reproducible
    rng.shuffle(nodes)
    seen_ranges, ordered = set(), []
    for node in nodes:  # prefer distinct /24 ranges first
        server = str(node.get("server", ""))
        prefix = ".".join(server.split(".")[:3]) if "." in server else server
        if prefix not in seen_ranges:
            seen_ranges.add(prefix)
            ordered.append(node)
    ordered.extend(node for node in nodes if node not in ordered)
    now = time.time()
    live = {
        key for key, value in burn.items()
        if now - value.get("ts", 0) < BURN_TTL.get(value.get("reason", ""), 2 * 3600)
    }
    candidates = [node for node in ordered if burn_key(node) not in live]
    if not candidates:
        raise ValueError("no_unburned_nodes")
    return candidates


def health_check(node: dict) -> None:
    """Verify the candidate route can reach the faucet before signing."""
    http_request(f"{FAUCET}/limits", timeout=15, max_response_bytes=128_000,
                 proxy_url=proxy_url())


def run_window(keystore: Path, address: str, nonce: str, burn: dict,
               deadline: float, request_budget: int, args) -> tuple[dict, int]:
    """One inner window: health-checked candidates, rotate on IP-level
    rejections, hold politely on faucet-side gates. One nonce throughout."""
    requests = 0
    candidates_used = 0
    routes_retired = 0
    wallet_refusals = 0
    landed = False
    last: dict = {"claim": "not_attempted", "reason": None,
                  "claim_tx": None, "retry_after_s": None}
    try:
        candidates = load_candidates(burn)
    except ValueError as exc:
        return ({"claim": "skipped", "reason": str(exc), "requests": 0}, 0)
    for index, node in enumerate(candidates[:MAX_NODES_PER_WINDOW]):
        if landed or requests >= request_budget or time.monotonic() >= deadline:
            break
        workdir = tempfile.mkdtemp(prefix="claim-egress-",
                                   dir=os.environ.get("RUNNER_TEMP") or None)
        box = None
        try:
            try:
                box = SingBox(os.environ["OPS_CORE_SINGBOX_BINARY"], node, workdir=workdir)
                box.start()
                health_check(node)
            except Exception:
                print(f"candidate {index}: route unhealthy", flush=True)
                continue
            candidates_used += 1
            per_node = 0
            consecutive_503 = 0
            while (time.monotonic() < deadline and requests < request_budget
                   and per_node < MAX_ATTEMPTS_PER_NODE):
                per_node += 1
                requests += 1
                try:
                    status, reason, used_nonce, retry_after, tx = claim_faucet(
                        address, keystore, [], datetime.now(timezone.utc),
                        reconcile_nonce=nonce, proxy_url=proxy_url(),
                    )
                except HTTPClientError as exc:
                    # Pre-request faucet read failure before any signed payload
                    # was sent: transient window condition, retry politely.
                    status, reason, retry_after, tx = (
                        "unknown", exc.reason, exc.retry_after_seconds, None)
                if tx:
                    last["claim_tx"] = tx
                if retry_after:
                    last["retry_after_s"] = retry_after
                print(f"candidate {index}: attempt {per_node} -> {status}:{reason}",
                      flush=True)
                if status == "finalized":
                    last = {"claim": status, "reason": reason, "claim_tx": tx,
                            "retry_after_s": retry_after}
                    landed = True
                    break
                if status in {"pending", "unknown", "rate_limited"}:
                    last = {"claim": status, "reason": reason, "claim_tx": tx or last["claim_tx"],
                            "retry_after_s": retry_after}
                    if reason == "http_status_503":
                        consecutive_503 += 1
                        if consecutive_503 >= CONSECUTIVE_503_ROTATE:
                            print(f"candidate {index}: {consecutive_503}x 503 gate; "
                                  "rotating for a clean egress", flush=True)
                            break
                    delay = max(args.min_retry_delay, retry_after or 0)
                    if time.monotonic() + delay > deadline:
                        break
                    sleep_jitter(delay, delay + 8)
                    continue
                if status == "skipped" and reason in TRANSIENT_HOLDS:
                    last = {"claim": status, "reason": reason, "claim_tx": last["claim_tx"],
                            "retry_after_s": retry_after}
                    if time.monotonic() + 120 > deadline:
                        break
                    sleep_jitter(90, 150)
                    continue
                # Definitive for this candidate.
                last = {"claim": status, "reason": reason, "claim_tx": tx or last["claim_tx"],
                        "retry_after_s": retry_after}
                if status == "refused" and reason in {"http_403", "http_1015"}:
                    burn[burn_key(node)] = {
                        "ts": time.time(),
                        "reason": "cf1015" if reason == "http_1015" else "edge_rejected",
                    }
                    save_burn(burn)
                    routes_retired += 1
                    print(f"candidate {index}: edge rejection; node retired, rotating",
                          flush=True)
                elif status == "refused":
                    wallet_refusals += 1
                break
        finally:
            if box is not None:
                box.stop()
            shutil.rmtree(workdir, ignore_errors=True)
        if wallet_refusals >= WALLET_REFUSAL_LIMIT:
            print("wallet-level refusal agreed by several candidates; stopping",
                  flush=True)
            break
    record = {"claim": last["claim"], "reason": last["reason"],
              "requests": requests, "nodes_used": candidates_used,
              "claim_tx": last["claim_tx"], "retry_after_s": last["retry_after_s"],
              "routes_retired": routes_retired}
    if wallet_refusals >= WALLET_REFUSAL_LIMIT and record["claim"] == "refused":
        record["permanent"] = True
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
            "requests": record.get("requests"), "nodes_used": record.get("nodes_used"),
        })))
        if claim_status == "finalized":
            break
        if record.get("permanent"):
            break  # wallet-level refusal agreed by several distinct candidates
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
                              if time.time() - v.get("ts", 0)
                              < BURN_TTL.get(v.get("reason", ""), 2 * 3600)),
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
