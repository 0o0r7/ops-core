#!/usr/bin/env python3
"""Read-only in-run discovery of one independent-miner settlement candidate.

Selects exactly one fresh signed offer from the public mailbox whose miner is a
calibrated operator-registry endpoint serving the registered model. The selected
row is re-verified by the pinned SDK inside the settlement runner; this script
only narrows the field and never trusts the row beyond structural filters.

Outputs (under RUNNER_TEMP or --out):
  m49-supplied-offer.json : {"data": [<raw mailbox row>]}
  m49-selected.json       : {nonce, escrow_planck, miner, endpoint, expiry_margin}
"""

import argparse
import json
import os
import sys
import urllib.request

try:
    from .miner_selection import candidate_rank, refund_ratio, refund_ratio_exceeds
except ImportError:  # Direct execution from the flopops directory.
    from miner_selection import candidate_rank, refund_ratio, refund_ratio_exceeds

MODEL_HASH = "0x4f8fcb1427199f8eaeaab751b6df123366a5792d021a695223c2c78e9e2634ce"
MODEL_ID = "qwen/qwen3-14b"
MAX_ESCROW_PLANCK = 900_000_000_000_000_000
MIN_V7_ESCROW_PLANCK = 500_000_000_000_000_000
EXPIRY_MARGIN_BLOCKS = 300
RPC = "https://testnet.flop.network"
# all=1 lists every public miner of every operator (the OpenAPI contract); the
# default response is capped to the least-loaded page (77 of 711 ready rows),
# which silently hides valid offers whose miner is not on that page.
REGISTRY = "https://flopmesh.com/api/miners?all=1&model=" + MODEL_ID
MAILBOX = "https://mailbox.testnet.flop.network/api/session-offers"
# The mailbox is a firehose (~5.7k standing offers) and the default response is
# only 20 newest rows; the server caps limit at 100 per page.
MAILBOX_PAGE_LIMIT = 100
MAILBOX_MAX_PAGES = 5


def mailbox_rows(pages: int = MAILBOX_MAX_PAGES) -> list[dict]:
    """Newest-first signed offers across bounded mailbox pages."""
    rows: list[dict] = []
    seen: set[str] = set()
    for page in range(pages):
        url = f"{MAILBOX}?limit={MAILBOX_PAGE_LIMIT}&offset={page * MAILBOX_PAGE_LIMIT}"
        payload = get_json(url)
        data = payload.get("data") or []
        for row in data:
            offer = row.get("offer") or {}
            key = f"{offer.get('miner')}:{offer.get('nonce')}"
            if key in seen:
                continue
            seen.add(key)
            rows.append(row)
        pagination = payload.get("pagination") or {}
        if not data or pagination.get("hasMore") is False:
            break
    return rows


def offer_priority(candidate):
    """Compare actual escrow exposure for the same workload and route.

    Below the policy floor, lower advertised minima save nothing. Prefer fewer
    observed open failures, then more settlements and a longer expiry margin.
    These public hints never replace finalized admission or exact fee quotes.
    """
    return (max(candidate["escrow"], MIN_V7_ESCROW_PLANCK),
            candidate["open_failed"], -candidate["settled"],
            -int(candidate["row"]["offer"]["expiry"]))


def get_json(url, timeout=25):
    request = urllib.request.Request(url, headers={"User-Agent": "ops-core-independent-pick"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read(2_000_000))


def chain_head():
    request = urllib.request.Request(
        RPC, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "chain_getHeader",
                              "params": []}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=25) as response:
        payload = json.loads(response.read(65536))
    return int(payload["result"]["number"], 16)


def capacity_fits(head, miner):
    """Mirror the SDK's readMinerCapacity/minerCapacity: does this miner have free
    capacity for one more session reservation at the finalized head?"""
    try:
        from substrateinterface import SubstrateInterface
    except ImportError:
        return True  # dependency missing upstream: keep old behaviour, runner re-checks
    try:
        sub = SubstrateInterface(url=RPC)
        block = sub.get_block_number(sub.get_block_hash(head))
    except Exception:
        return True  # RPC hiccup: keep old behaviour, runner re-checks
    try:
        pending = sub.query("HwCalibration", "RecoveryRenewals", params=[miner], block_hash=head).value
        pending = bool(pending) and getattr(pending, "isSome", bool(pending))
        lease = int(sub.get_constant("HwCalibration", "CalibrationLeaseBlocks").value)
        caps = sub.query("HwCalibration", "BenchmarkBurstCaps", params=[miner], block_hash=head).value
        rate_raw = sub.query("ComputeChannel", "MinerCapacityReservationRate", params=[miner], block_hash=head).value
        res = sub.query("ComputeChannel", "MinerCapacityReservations", params=[miner], block_hash=head).value
        max_res = sub.get_constant("ComputeChannel", "MaxCapacityReservationsPerMiner").value
    except Exception:
        return True  # unknown runtime shape: keep old behaviour, runner re-checks
    def f(value, camel, snake):
        if value is None:
            return None
        if isinstance(value, dict):
            return value.get(camel, value.get(snake))
        return value
    cap_raw = f(caps, "capGflopsPerSec", "cap_gflops_per_sec")
    accepted = f(caps, "acceptedAt", "accepted_at")
    cap = 0
    if not pending and cap_raw is not None and accepted is not None:
        at = block + 30  # CAPACITY_INCLUSION_MARGIN_BLOCKS
        if (at - accepted if at > accepted else 0) < lease:
            cap = int(cap_raw)
    rate = int(rate_raw) if rate_raw else cap
    live = [r for r in (res or []) if int(f(r, "lapsesAt", "lapses_at") or 0) > block]
    reserved = sum(int(f(r, "rateGnPerSec", "rate_gn_per_sec") or 0) for r in live)
    if cap == 0 or rate == 0:
        return False
    if reserved + rate > cap:
        return False
    if max_res and len(live) >= int(max_res):
        return False
    return True


def attempted_nonces(repo_root):
    nonces = set()
    state_dir = os.path.join(repo_root, "state")
    if not os.path.isdir(state_dir):
        return nonces
    for name in os.listdir(state_dir):
        if not (name.startswith("m49-attempt") and name.endswith(".json")):
            continue
        try:
            with open(os.path.join(state_dir, name)) as handle:
                value = json.load(handle).get("offer_nonce")
            if value:
                nonces.add(str(value))
        except (OSError, ValueError):
            continue
    return nonces


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=os.environ.get("RUNNER_TEMP", "/tmp"))
    parser.add_argument("--repo-root", default=os.environ.get("GITHUB_WORKSPACE", "."))
    args = parser.parse_args()

    head = chain_head()
    registry = get_json(REGISTRY)
    endpoints = {}
    for row in registry.get("data", []):
        if row.get("ready") is not True or row.get("model") != MODEL_ID:
            continue
        if row.get("modelHash") != MODEL_HASH or row.get("gasPaused") is True:
            continue
        endpoint = row.get("endpoint") or ""
        if not endpoint.startswith("https://"):
            continue
        endpoints[row["miner"]] = endpoint.rstrip("/")

    used_nonces = attempted_nonces(args.repo_root)
    candidates = []
    for row in mailbox_rows():
        offer = row.get("offer") or {}
        miner = offer.get("miner") or ""
        nonce = str(offer.get("nonce") or "")
        facts = row.get("onChainFacts") or {}
        if not miner or miner not in endpoints or nonce in used_nonces:
            continue
        if offer.get("forward") or offer.get("modelHash") != MODEL_HASH or offer.get("precision") != 2:
            continue
        try:
            min_escrow = int(offer["minEscrow"])
            expiry = int(offer["expiry"])
            max_duration = int(offer["maxDuration"])
        except (KeyError, ValueError, TypeError):
            continue
        # The 0.5 FLOP floor is the escrow policy: 85% of 0.50 FLOP reaches the
        # 0.425 FLOP refill threshold on a full cooperative payout, and both
        # settlement workflows compare escrow_planck with the offer minEscrow.
        if not MIN_V7_ESCROW_PLANCK <= min_escrow <= MAX_ESCROW_PLANCK or max_duration < 1200:
            continue
        if expiry <= head + EXPIRY_MARGIN_BLOCKS:
            continue
        if facts.get("active") is not True or facts.get("blacklisted") is True:
            continue
        reliability = facts.get("reliability") or {}
        if int(reliability.get("settledCount") or 0) < 100:
            continue
        # Refund-ratio filter (Tier-3 design, evaluated on public facts only): drop
        # a miner whose measured refund share is above the cap. An unmeasured miner
        # is kept and merely ranked below a measured, low-refund one.
        if refund_ratio_exceeds(facts):
            continue
        candidates.append({
            "escrow": min_escrow,
            "miner": miner,
            "endpoint": endpoints[miner],
            "row": row,
            "settled": int(reliability.get("settledCount") or 0),
            "open_failed": int(reliability.get("offerOpenFailedCount") or 0),
            "refund_ratio": refund_ratio(facts),
            "expiry": int(offer["expiry"]),
        })

    if not candidates:
        print("independent_pick=no_candidate")
        return 1
    fits_cache = {}
    for candidate in candidates:
        miner = candidate["miner"]
        if miner not in fits_cache:
            fits_cache[miner] = capacity_fits(head, miner)
        candidate["fits"] = fits_cache[miner]
    # Prefer miners with free capacity: a full-capacity miner fails the runner's
    # capacity gate after the expensive verification stages.
    candidates.sort(key=candidate_rank)
    chosen = candidates[0]
    print("independent_pick=capacity fits=%s chosen=%s of=%d refund_ratio=%s" % (
        chosen["fits"], chosen["miner"][:12],
        sum(1 for v in fits_cache.values() if v), chosen["refund_ratio"]))
    escrow_planck = max(chosen["escrow"], MIN_V7_ESCROW_PLANCK)
    if escrow_planck > MAX_ESCROW_PLANCK:
        print("independent_pick=escrow_cap_exceeded")
        return 1

    selected = {
        "nonce": str(chosen["row"]["offer"]["nonce"]),
        "escrow_planck": str(escrow_planck),
        "miner": chosen["miner"],
        "endpoint": chosen["endpoint"],
        "expiry_margin": str(int(chosen["row"]["offer"]["expiry"]) - head),
    }
    with open(os.path.join(args.out, "m49-selected.json"), "w") as handle:
        json.dump(selected, handle)
    # The verifier envelope accepts exactly ONE row (suppliedOfferResponse hard-checks
    # rows.length === 1 and rejects anything else as nonce_missing_or_duplicate);
    # supply only the chosen candidate.
    with open(os.path.join(args.out, "m49-supplied-offer.json"), "w") as handle:
        json.dump({"data": [chosen["row"]]}, handle)
    print("independent_pick=selected nonce=%s miner=%s escrow=%s margin=%s settled=%s" % (
        selected["nonce"], selected["miner"][:12], escrow_planck / 1e18,
        selected["expiry_margin"], chosen["settled"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
