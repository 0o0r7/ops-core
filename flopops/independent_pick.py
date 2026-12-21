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
import random
import time
import urllib.request

MODEL_HASH = "0x4f8fcb1427199f8eaeaab751b6df123366a5792d021a695223c2c78e9e2634ce"
MODEL_ID = "qwen/qwen3-14b"
MAX_ESCROW_PLANCK = 900_000_000_000_000_000
MIN_V7_ESCROW_PLANCK = int(os.environ.get("FLOP_MIN_ESCROW_PLANCK", "0"))
EXPIRY_MARGIN_BLOCKS = 300
RPC = "https://testnet.flop.network"
REGISTRY = "https://flopmesh.com/api/miners?model=" + MODEL_ID
MAILBOX = "https://mailbox.testnet.flop.network/api/session-offers"


def get_json(url, timeout=25, attempts=5):
    """Fetch JSON with bounded retries: discovery must survive transient 5xx/502."""
    last_error = None
    for attempt in range(attempts):
        request = urllib.request.Request(url, headers={"User-Agent": "ops-core-independent-pick"})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read(2_000_000))
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code < 500 and exc.code != 429:
                raise
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
        if attempt + 1 < attempts:
            time.sleep(min(30, 5 * (2 ** attempt) + random.randint(0, 5)))
    raise last_error


def chain_head(attempts=4):
    """Finalized-head lookup with bounded retries; a blip here must not kill the run."""
    last_error = None
    for attempt in range(attempts):
        request = urllib.request.Request(
            RPC, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "chain_getHeader",
                                  "params": []}).encode(),
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=25) as response:
                payload = json.loads(response.read(65536))
            return int(payload["result"]["number"], 16)
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError,
                OSError, KeyError, ValueError) as exc:
            last_error = exc
            if attempt + 1 < attempts:
                time.sleep(min(20, 4 * (2 ** attempt) + random.randint(0, 4)))
    raise last_error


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


def offer_priority(candidate):
    """Compare actual escrow exposure for the same workload and route.

    Below the policy floor, lower advertised minima save nothing. Prefer fewer
    observed open failures, then more settlements and a longer expiry margin.
    These public hints never replace finalized admission or exact fee quotes.
    """
    return (max(candidate["escrow"], MIN_V7_ESCROW_PLANCK),
            candidate["open_failed"], -candidate["settled"],
            -int(candidate["row"]["offer"]["expiry"]))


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
    for row in get_json(MAILBOX).get("data", []):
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
        if not 0 < min_escrow <= MAX_ESCROW_PLANCK or max_duration < 1200:
            continue
        if expiry <= head + EXPIRY_MARGIN_BLOCKS:
            continue
        if facts.get("active") is not True or facts.get("blacklisted") is True:
            continue
        reliability = facts.get("reliability") or {}
        if int(reliability.get("settledCount") or 0) < 100:
            continue
        candidates.append({
            "escrow": min_escrow,
            "miner": miner,
            "endpoint": endpoints[miner],
            "row": row,
            "settled": int(reliability.get("settledCount") or 0),
            "open_failed": int(reliability.get("offerOpenFailedCount") or 0),
        })

    if not candidates:
        print("independent_pick=no_candidate")
        return 1
    candidates.sort(key=offer_priority)
    chosen = candidates[0]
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
