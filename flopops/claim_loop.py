#!/usr/bin/env python3
"""Bounded same-nonce faucet claim window for the registered DID wallet.

One logical claim — one address, one nonce, one signed payload — replayed
politely while the faucet's global queue gate answers 503 with Retry-After.
The window stops on any definitive outcome, on a quota rejection (429/1015 or
a Cloudflare 403), on an address cooldown, or on the deadline. No nonce refresh
and no exit-IP rotation ever happen inside a window: the fixed egress route is
selected once and kept for the whole window, and every replay honors the
faucet's Retry-After plus a small randomized delay.
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    from .daily_cycle import claim_faucet, read_balance
    from .humanize import sleep_jitter
    from .proxy_preflight import fixed_faucet_egress
except ImportError:  # Direct execution from the flopops directory.
    from daily_cycle import claim_faucet, read_balance
    from humanize import sleep_jitter
    from proxy_preflight import fixed_faucet_egress

DEFAULT_DEADLINE_SECONDS = 4500
DEFAULT_MAX_REQUESTS = 80
MIN_RETRY_DELAY = 30
FUNDING_THRESHOLD_PLANCK = 2_600_000_000_000_000_000
STATE_LOG = Path("state/claim-loop.log")
STATE_JSON = Path("state/claim-window.json")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def final_line(**fields: object) -> str:
    return "|".join(
        ["FINAL|mode=claim-window"] + [f"{k}={v}" for k, v in fields.items() if v is not None]
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wallet-keystore", required=True)
    parser.add_argument("--deadline-seconds", type=int, default=DEFAULT_DEADLINE_SECONDS)
    parser.add_argument("--max-requests", type=int, default=DEFAULT_MAX_REQUESTS)
    parser.add_argument("--min-retry-delay", type=int, default=MIN_RETRY_DELAY)
    args = parser.parse_args()

    keystore = Path(args.wallet_keystore)
    wallet = json.loads(keystore.read_text(encoding="utf-8"))
    address = wallet.get("address", "")
    if not isinstance(address, str) or not address:
        print(final_line(claim="failed", reason="wallet_address_missing"))
        return 0

    deadline = time.monotonic() + args.deadline_seconds
    requests = 0
    claim_status = "not_attempted"
    claim_reason: str | None = None
    claim_nonce: str | None = None
    claim_tx: str | None = None
    last_retry_after: int | None = None
    balance: int | None = None

    nonce = str(int(time.time() * 1000))
    try:
        with fixed_faucet_egress() as proxy:
            while time.monotonic() < deadline and requests < args.max_requests:
                requests += 1
                status, reason, used_nonce, retry_after, tx = claim_faucet(
                    address, keystore, [], datetime.now(timezone.utc),
                    reconcile_nonce=nonce, proxy_url=proxy,
                )
                claim_status, claim_reason = status, reason
                claim_nonce = used_nonce or claim_nonce
                claim_tx = tx or claim_tx
                last_retry_after = retry_after
                if status == "finalized":
                    break
                if status in {"pending", "unknown"}:
                    # Pending work or an uncertain outcome (the 503 queue gate):
                    # replay the exact same signed payload after Retry-After.
                    delay = max(args.min_retry_delay, retry_after or 0)
                    if time.monotonic() + delay > deadline:
                        break
                    sleep_jitter(delay, delay + 8)
                    continue
                if status == "skipped" and reason in {
                    "faucet_signing_held", "faucet_stale", "faucet_indexer_unavailable",
                }:
                    # A global signing hold is a server-side toggle, not a
                    # rejection of this address: keep the window open and wait
                    # for the hold to lift before replaying the same payload.
                    if time.monotonic() + 120 > deadline:
                        break
                    sleep_jitter(90, 150)
                    continue
                # Every other skipped / rate_limited / refused / failed outcome
                # is definitive for this window: honor the stop, record, end.
                break
    except Exception:
        claim_status = "failed"
        claim_reason = "window_environment_error"

    try:
        balance = read_balance(address)
    except Exception:
        balance = None

    funded = balance is not None and balance >= FUNDING_THRESHOLD_PLANCK
    record = {
        "recorded_at_utc": utc_now_iso(),
        "claim": claim_status,
        "reason": claim_reason,
        "claim_nonce": claim_nonce,
        "claim_tx": claim_tx,
        "requests": requests,
        "retry_after_s": last_retry_after,
        "owner_free_planck": str(balance) if balance is not None else None,
        "funded": funded,
    }
    STATE_LOG.parent.mkdir(parents=True, exist_ok=True)
    with STATE_LOG.open("a", encoding="utf-8") as handle:
        handle.write(
            final_line(
                claim=claim_status, reason=claim_reason, nonce=claim_nonce, tx=claim_tx,
                requests=requests, balance=balance, funded=str(funded).lower(),
            )
            + "\n"
        )
    STATE_JSON.write_text(json.dumps(record, indent=2) + "\n")
    print(
        final_line(
            claim=claim_status, reason=claim_reason, nonce=claim_nonce, tx=claim_tx,
            requests=requests, balance=balance, funded=str(funded).lower(),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
