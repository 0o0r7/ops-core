#!/usr/bin/env python3
"""Refund-ratio miner filter for the independent-miner spend path.

The design is borrowed from ``kriptolia/flop-agent`` (MIT, Tier 3) and
re-expressed against our own records: the mailbox's public ``onChainFacts`` are
used only to rank and, above a cap, to drop a candidate. A missing fact never
excludes a miner and never produces an invented ratio — an unmeasured miner is
kept and simply ranked below a measured, low-refund one.

The ratio is the observed refund share of a miner's settled-or-refunded
sessions. It is a selection hint only: every admission, capacity, nonce and fee
gate in the runner still binds the actual spend.
"""

from __future__ import annotations

from typing import Mapping

MAX_REFUND_RATIO = 0.25
REFUND_KEYS = ("refundedCount", "refundCount", "timeoutRefundCount", "timedOutCount")
SETTLED_KEYS = ("settledCount", "settled")


def _int(value: object) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def _first(reliability: Mapping[str, object], keys: tuple[str, ...]) -> int | None:
    for key in keys:
        value = _int(reliability.get(key))
        if value is not None:
            return value
    return None


def refund_ratio(facts: Mapping[str, object] | None) -> float | None:
    """Observed refund share, or ``None`` when the public facts do not measure it."""
    if not isinstance(facts, Mapping):
        return None
    reliability = facts.get("reliability")
    if not isinstance(reliability, Mapping):
        return None
    refunded = _first(reliability, REFUND_KEYS)
    settled = _first(reliability, SETTLED_KEYS)
    if refunded is None or settled is None:
        return None
    total = settled + refunded
    if total <= 0:
        return None
    return refunded / total


def refund_ratio_exceeds(facts: Mapping[str, object] | None,
                         cap: float = MAX_REFUND_RATIO) -> bool:
    """True only when a measured ratio is above the cap; unknown never excludes."""
    ratio = refund_ratio(facts)
    return ratio is not None and ratio > cap


def candidate_rank(candidate: Mapping[str, object]) -> tuple:
    """Rank candidates: free capacity, measured-low refunds, cost, then history."""
    ratio = candidate.get("refund_ratio")
    measured = isinstance(ratio, float)
    return (
        not bool(candidate.get("fits", True)),
        not measured,
        ratio if measured else 0.0,
        int(candidate.get("escrow") or 0),  # type: ignore[arg-type]
        int(candidate.get("open_failed") or 0),  # type: ignore[arg-type]
        -int(candidate.get("settled") or 0),  # type: ignore[arg-type]
        -int(candidate.get("expiry") or 0),  # type: ignore[arg-type]
    )


def observed_refund_ratio(records: list[Mapping[str, object]]) -> float | None:
    """Refund share over our own channel-pattern records, or ``None``."""
    refunded = 0
    total = 0
    for record in records:
        outcome = record.get("outcome") if isinstance(record, Mapping) else None
        if outcome not in {"settled", "refunded"}:
            continue
        total += 1
        if outcome == "refunded":
            refunded += 1
    return refunded / total if total else None
