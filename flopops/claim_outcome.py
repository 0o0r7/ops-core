#!/usr/bin/env python3
"""Stable classification of a faucet claim attempt outcome.

`state/claim-window.json` is a workflow-owned record read by the scheduled
monitor and the reviewer, so its key set must not change. The classification
from the voucher round (``forwarded`` / ``skipped:<reason>`` /
``http_status_<n>``) is therefore written into the two existing fields:
``claim`` keeps the transport status vocabulary and ``reason`` carries the
classification.

The classifier is pure and never invents an outcome. Only an HTTP status
observed on the wire produces an ``http_status_<n>`` class; an attempt whose
result is unknown stays ``unknown``.
"""

from __future__ import annotations

import re

FORWARDED = "forwarded"
SKIPPED_STATUSES = frozenset({"skipped", "refused", "rate_limited", "not_attempted"})
UNRESOLVED_STATUSES = frozenset({"pending", "unknown"})
SKIPPED_PREFIX = "skipped:"
# Real HTTP statuses plus Cloudflare's 1015 edge code, which the faucet route
# reports in place of a status when it rate-limits an exit.
_HTTP_STATUS = re.compile(r"http(?:_status)?_([1-5][0-9]{2}|1015)")


def normalize_http_reason(reason: str | None) -> str | None:
    """Return ``http_status_<n>`` for either ``http_<n>`` or ``http_status_<n>``."""
    if not isinstance(reason, str):
        return None
    match = _HTTP_STATUS.fullmatch(reason.strip())
    return f"http_status_{match.group(1)}" if match else None


def classify(status: str, reason: str | None = None) -> str:
    """Classify one attempt into the documented outcome vocabulary.

    Returns ``forwarded``, ``skipped:<detail>``, ``http_status_<n>``, or
    ``<status>[:<detail>]`` for a result that is not settled yet. Calling it
    twice with its own output is idempotent.
    """
    if status in {FORWARDED, "finalized"}:
        return FORWARDED
    if isinstance(reason, str) and reason.startswith(SKIPPED_PREFIX):
        return reason
    http_reason = normalize_http_reason(reason)
    if http_reason is not None:
        return http_reason
    if status in SKIPPED_STATUSES:
        return f"{SKIPPED_PREFIX}{reason or status}"
    if status in UNRESOLVED_STATUSES:
        return status if not reason else f"{status}:{reason}"
    return status


def classify_record(record: dict) -> dict:
    """Return a copy of a claim-window record with ``reason`` classified.

    The key set is preserved exactly: this is the only way the classification
    reaches ``state/claim-window.json`` without a schema change.
    """
    if not isinstance(record, dict):
        raise TypeError("record_must_be_mapping")
    updated = dict(record)
    updated["reason"] = classify(str(updated.get("claim") or ""), updated.get("reason"))
    return updated
