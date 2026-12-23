#!/usr/bin/env python3
"""Balance reads with an explicit source label and an RPC fallback.

Flopscan is the primary public source. It intermittently answers
``{"error":"Era-T reader unavailable"}`` and rejects requests without a browser
``User-Agent``, so reads are bounded: a few attempts with a fixed backoff that
honors ``Retry-After``, then the pinned-genesis Substrate RPC reader as the
fallback. Every reading records which source produced the number, and an
unavailable read never reports a balance.

No randomization is introduced here: ``flopops/humanize.py`` owns all timing
jitter. The delays below are plain retry backoff.
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Callable

try:
    from .http_helper import HTTPClientError, request as http_request
except ImportError:  # Direct execution from the flopops directory.
    from http_helper import HTTPClientError, request as http_request

BROWSER_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)
FLOPSCAN_ACCOUNTS = "https://testnet.flopscan.io/api/accounts/"
FLOPSCAN_ATTEMPTS = 3
BACKOFF_SECONDS = (2, 5)
MAX_RETRY_AFTER_SECONDS = 20
MAX_RESPONSE_BYTES = 65_536
FLOPSCAN = "flopscan"
RPC = "rpc"
UNAVAILABLE = "unavailable"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass(frozen=True)
class BalanceReading:
    """One balance observation and the source that produced it."""

    address: str
    free_planck: int | None
    source: str
    live_balance: bool | None
    attempts: int
    retry_after_seconds: int | None
    detail: str | None
    observed_at_utc: str

    def normalized(self) -> dict[str, object]:
        """Sanitized JSON-ready form: no raw response body is ever included."""
        return {
            "address": self.address,
            "free_planck": self.free_planck,
            "free_flop": (None if self.free_planck is None else
                          f"{self.free_planck // 10**18}."
                          f"{self.free_planck % 10**18:018d}"),
            "source": self.source,
            "live_balance": self.live_balance,
            "attempts": self.attempts,
            "retry_after_seconds": self.retry_after_seconds,
            "detail": self.detail,
            "observed_at_utc": self.observed_at_utc,
        }


def _parse_account(payload: object) -> tuple[int | None, bool | None, str | None]:
    """Extract (free_planck, live_balance, detail) from a flopscan account row."""
    if not isinstance(payload, dict):
        return None, None, "response_not_object"
    if "balance" not in payload:
        error = payload.get("error")
        if isinstance(error, str) and error:
            return None, None, f"flopscan_error:{error[:60]}"
        return None, None, "balance_missing"
    balance = payload.get("balance")
    if isinstance(balance, bool) or not isinstance(balance, str) or not balance.isdecimal():
        return None, None, "balance_invalid"
    live = payload.get("liveBalance")
    return int(balance), (live if isinstance(live, bool) else None), None


def _backoff(attempt: int, retry_after: int | None) -> int:
    if retry_after is not None and retry_after >= 0:
        return min(retry_after, MAX_RETRY_AFTER_SECONDS)
    index = min(max(attempt - 1, 0), len(BACKOFF_SECONDS) - 1)
    return BACKOFF_SECONDS[index]


def read_flopscan(address: str, *, fetch: Callable[..., object] = http_request,
                  sleep: Callable[[float], None] = time.sleep,
                  attempts: int = FLOPSCAN_ATTEMPTS,
                  now: Callable[[], str] = _utc_now) -> BalanceReading:
    """Read one account from flopscan with a browser UA and bounded backoff."""
    if not isinstance(address, str) or not address:
        raise ValueError("address_required")
    if not isinstance(attempts, int) or attempts < 1:
        raise ValueError("attempts_must_be_positive")
    detail: str | None = None
    retry_after: int | None = None
    used = 0
    for attempt in range(1, attempts + 1):
        used = attempt
        try:
            response = fetch(
                f"{FLOPSCAN_ACCOUNTS}{address}",
                headers={"User-Agent": BROWSER_UA, "Accept": "application/json"},
                timeout=20,
                max_response_bytes=MAX_RESPONSE_BYTES,
            )
        except HTTPClientError as exc:
            detail = exc.reason
            retry_after = exc.retry_after_seconds
            if attempt < attempts:
                sleep(_backoff(attempt, retry_after))
            continue
        except (OSError, ValueError, TypeError):
            detail = "network_unavailable"
            if attempt < attempts:
                sleep(_backoff(attempt, None))
            continue
        status = getattr(response, "status", None)
        if status != 200:
            detail = f"http_status_{status}"
            retry_after = None
            if attempt < attempts:
                sleep(_backoff(attempt, None))
            continue
        try:
            payload = json.loads(getattr(response, "body", b""))
        except (ValueError, UnicodeDecodeError):
            detail = "response_invalid"
            if attempt < attempts:
                sleep(_backoff(attempt, None))
            continue
        free, live, problem = _parse_account(payload)
        if free is None:
            detail = problem
            if attempt < attempts:
                sleep(_backoff(attempt, None))
            continue
        return BalanceReading(address, free, FLOPSCAN, live, attempt, None, None, now())
    return BalanceReading(address, None, UNAVAILABLE, None, used, retry_after, detail, now())


def _rpc_reader() -> Callable[[str], int]:
    try:
        from .daily_cycle import read_balance
    except ImportError:  # Direct execution from the flopops directory.
        from daily_cycle import read_balance
    return read_balance


def read_balance_with_fallback(address: str, *,
                               flopscan_reader: Callable[..., BalanceReading] = read_flopscan,
                               rpc_reader: Callable[[str], int] | None = None,
                               now: Callable[[], str] = _utc_now) -> BalanceReading:
    """Flopscan first, pinned-genesis RPC second; the source is always labelled."""
    reading = flopscan_reader(address)
    if reading.free_planck is not None:
        return reading
    reader = rpc_reader if rpc_reader is not None else _rpc_reader()
    try:
        free = int(reader(address))
    except Exception:  # noqa: BLE001 - any RPC failure leaves the read unavailable
        return replace(reading, source=UNAVAILABLE,
                       detail=reading.detail or "rpc_unavailable", observed_at_utc=now())
    return BalanceReading(address, free, RPC, None, reading.attempts,
                          reading.retry_after_seconds, reading.detail, now())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--address", required=True)
    parser.add_argument("--flopscan-only", action="store_true")
    args = parser.parse_args()
    reading = (read_flopscan(args.address) if args.flopscan_only
               else read_balance_with_fallback(args.address))
    print(json.dumps(reading.normalized(), sort_keys=True))
    return 0 if reading.free_planck is not None else 1


if __name__ == "__main__":
    raise SystemExit(main())
