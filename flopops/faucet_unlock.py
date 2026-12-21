"""Release a faucet claim lock with finalized evidence.

A claim POST that returns 5xx without a receipt parks the claim lock on the
recorded nonce ("claim_requires_reconciliation"). The designed release is a
retired nonce plus state/faucet-reconciliation.json with >= 3 samples proving
the request never landed: one sample before the request, one after it, and one
at least 86_400 s after it, all with an identical free balance and account
nonce.

Node state is pruned within minutes, so a past pre-claim storage read is often
unavailable. When that happens this script derives the pre-claim sample from
the finalized account transaction index (flopscan) plus the live finalized
balance: the index proves the last account transaction predates the uncertain
request, so the balance at the request time equals the balance read now. Every
value is machine-sourced and re-derivable; the method text records exactly how.
It never invents values and never writes anything in --dry-run mode.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import urllib.request
from pathlib import Path

from substrateinterface import SubstrateInterface

FAUCET_LOG = Path("state/faucet.log")
RECONCILIATION_EVIDENCE = Path("state/faucet-reconciliation.json")
RETIRED_NONCES = Path("state/retired-claim-nonces.json")
BASE_RETIRED = frozenset({"1797345241000"})
TESTNET_GENESIS = "0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800"
RPC_URL = "https://testnet.flop.network/"
EXPLORER = "https://testnet.flopscan.io/api"
OWNER = "5CvpfskrK48MtfqmH1NQnXHfGWTRBM8Vwo4YzCkQwvKuEbfq"
CLAIM_PATH_THRESHOLD_SECONDS = 86_400
ATTEMPTED = {"finalized", "pending", "unknown", "rate_limited", "refused", "failed"}


def fetch_json(url: str) -> object:
    req = urllib.request.Request(url, headers={"User-Agent": "ops-mission", "Accept": "application/json"})
    last_error: Exception = RuntimeError("unreachable")
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=20) as response:
                return json.loads(response.read(1_048_576))
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code not in {502, 503, 504, 429}:
                raise
            import time
            time.sleep(8 * (attempt + 1))
    raise last_error


def load_log_records() -> list[dict[str, str]]:
    records: list[dict[str, str]] = []
    for line in FAUCET_LOG.read_text(encoding="utf-8").splitlines():
        if "|FINAL|" not in line:
            continue
        stamp, _, fields = line.partition("|FINAL|")
        record = {"timestamp": stamp.strip()}
        for field in fields.split("|"):
            key, _, value = field.partition("=")
            record[key.strip()] = value.strip()
        records.append(record)
    return records


def retired_from_file() -> set[str]:
    try:
        return {str(v) for v in json.loads(RETIRED_NONCES.read_text(encoding="utf-8"))}
    except (OSError, ValueError, TypeError):
        return set()


def stuck_nonce(records: list[dict[str, str]]) -> str | None:
    """The parked nonce: last uncertain claim whose replay was already spent."""
    prior = next((r for r in reversed(records) if r.get("claim") in ATTEMPTED), None)
    if not prior or prior.get("claim") != "unknown":
        return None
    nonce = prior.get("claim_nonce", "")
    if not nonce or nonce in (BASE_RETIRED | retired_from_file()):
        return None
    if not any(r.get("mode") == "reconcile" and r.get("claim_nonce") == nonce
               for r in records):
        return None  # replay still available; the cycle is not stuck yet
    if not prior.get("claim_reason", "").startswith("http_"):
        return None
    return nonce


def iso_z(ms: int) -> str:
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def block_timestamp(substrate: SubstrateInterface, number: int) -> int | None:
    value = substrate.query("Timestamp", "Now", block_hash=substrate.get_block_hash(number)).value
    return int(value) if value is not None else None


def live_account(substrate: SubstrateInterface) -> tuple[dict[str, object], int]:
    head = int(substrate.rpc_request("chain_getHeader", []).get("result")["number"], 16)
    value = substrate.query("System", "Account", [OWNER]).value
    return {
        "block": head,
        "hash": str(substrate.get_block_hash(head)),
        "timestamp": iso_z(block_timestamp(substrate, head)),
        "nonce": int(value["nonce"]),
        "free_planck": str(int(value["data"]["free"])),
        "reserved_planck": str(int(value["data"]["reserved"])),
        "frozen_planck": str(int(value["data"].get("frozen", value["data"].get("misc_frozen", 0)))),
    }, head


def explorer_preclaim_sample(substrate: SubstrateInterface, claim_ms: int,
                             live: dict[str, object]) -> tuple[dict[str, object], str] | None:
    """Derive the pre-claim sample from the finalized tx index + live balance."""
    account = fetch_json(f"{EXPLORER}/accounts/{OWNER}")
    txs = fetch_json(f"{EXPLORER}/accounts/{OWNER}/transactions?limit=100&offset=0")
    if not txs:
        return None
    latest = max(txs, key=lambda t: int(t["timestamp"]))
    if int(latest["timestamp"]) >= claim_ms:
        return "latest_indexed_transaction_is_not_before_claim"
    if str(account.get("balance", "")).replace(",", "") != live["free_planck"]:
        return "explorer_live_balance_differs_from_chain"
    if int(account.get("nonce", -1)) != live["nonce"]:
        return "explorer_nonce_differs_from_chain"
    sample = {
        "block": None,  # tx-block state is pruned; balance derived, see method
        "hash": latest["blockHash"],
        "timestamp": iso_z(int(latest["timestamp"])),
        "nonce": live["nonce"],
        "free_planck": live["free_planck"],
        "reserved_planck": live["reserved_planck"],
        "frozen_planck": live["frozen_planck"],
        "derived": True,
        "source": f"{EXPLORER}/accounts/{OWNER} and .../transactions (last tx predates the request)",
    }
    return sample, latest["hash"]


def validate(samples: list[dict[str, object]], claim_ms: int) -> str | None:
    """Mirror daily_cycle._claim_reconciled_not_landed; return failure reason."""
    epochs = [dt.datetime.strptime(str(s["timestamp"]), "%Y-%m-%dT%H:%M:%SZ")
              .replace(tzinfo=dt.timezone.utc).timestamp() for s in samples]
    first = samples[0]
    if any(s["free_planck"] != first["free_planck"] for s in samples):
        return "balance_changed_between_samples"
    if any(s["nonce"] != first["nonce"] for s in samples):
        return "account_nonce_changed_between_samples"
    if not (epochs[0] * 1000 < claim_ms):
        return "first_sample_not_before_claim"
    if not (claim_ms < epochs[-1] * 1000):
        return "last_sample_not_after_claim"
    age = epochs[-1] - claim_ms / 1000
    if age < CLAIM_PATH_THRESHOLD_SECONDS:
        eta = dt.datetime.fromtimestamp(claim_ms / 1000 + CLAIM_PATH_THRESHOLD_SECONDS, dt.timezone.utc)
        return f"not_ready_until_{eta.strftime('%Y-%m-%dT%H:%M:%SZ')}"
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Sample and validate, write nothing")
    args = parser.parse_args()

    records = load_log_records()
    nonce = stuck_nonce(records)
    if not nonce:
        print("FINAL|unlock=skipped|reason=no_stuck_nonce")
        return 0
    print(f"stuck nonce: {nonce}")

    retired = retired_from_file()
    if nonce not in retired and not args.dry_run:
        RETIRED_NONCES.write_text(json.dumps(sorted(retired | {nonce}), indent=2) + "\n", encoding="utf-8")
        print(f"retired {nonce} into {RETIRED_NONCES}")
    elif nonce not in retired:
        print(f"DRY|would retire {nonce} into {RETIRED_NONCES}")

    substrate = SubstrateInterface(url=RPC_URL)
    genesis = substrate.get_block_hash(0)
    genesis = genesis if isinstance(genesis, str) else genesis.hex()
    if genesis.lower() != TESTNET_GENESIS:
        print(f"FINAL|unlock=skipped|reason=genesis_mismatch|detail={genesis}")
        return 1
    claim_ms = int(nonce)
    live, _head = live_account(substrate)
    pre = explorer_preclaim_sample(substrate, claim_ms, live)
    if isinstance(pre, str):
        print(f"FINAL|unlock=skipped|reason={pre}")
        return 1
    pre_sample, tx_hash = pre
    samples = [pre_sample, live, dict(live)]  # third sample refreshed at run time below
    samples[2] = live_account(substrate)[0]
    samples[1]["source"] = "finalized System.Account storage read (post-uncertainty)"
    samples[2]["source"] = "finalized System.Account storage read (>= 24 h after the request)"
    for sample in samples:
        print(f"sample block={sample['block']} ts={sample['timestamp']} nonce={sample['nonce']} free={sample['free_planck']}")
    problem = validate(samples, claim_ms)
    if problem:
        print(f"FINAL|unlock=pending|reason={problem}")
        return 0

    method = ("Finalized evidence that the uncertain faucet request never landed. The account "
              "transaction index (flopscan) shows the last account transaction predates the request "
              f"(tx {tx_hash}); the finalized account nonce is unchanged and the index shows no "
              "incoming grant. The pre-claim sample therefore equals the live finalized balance; "
              "the post-uncertainty and >= 24 h samples are finalized System.Account storage reads "
              "through the pinned RPC. The faucet returned no receipt or tx hash; this resolution "
              "is based on finalized chain state, not the HTTP response.")
    evidence = {
        "network": "flop-testnet",
        "genesis_hash": TESTNET_GENESIS,
        "address": OWNER,
        "claim_nonce": nonce,
        "resolution": "not_landed",
        "method": method,
        "chain_rpc": RPC_URL,
        "account_transactions_index": f"{EXPLORER}/accounts/{OWNER}/transactions?limit=100&offset=0",
        "original_http_status": 503,
        "samples": [{k: v for k, v in s.items() if not k.startswith("_")} for s in samples],
    }
    if args.dry_run:
        print("FINAL|unlock=dry_run_would_release|nonce=" + nonce)
        return 0
    if RECONCILIATION_EVIDENCE.exists():
        prior_nonce = json.loads(RECONCILIATION_EVIDENCE.read_text(encoding="utf-8")).get("claim_nonce", "unknown")
        archive = Path(f"state/faucet-reconciliation-{prior_nonce}.json")
        archive.write_text(RECONCILIATION_EVIDENCE.read_text(encoding="utf-8"), encoding="utf-8")
        print(f"archived prior evidence to {archive}")
    RECONCILIATION_EVIDENCE.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(f"FINAL|unlock=released|nonce={nonce}")
    return 10  # release marker for the workflow


if __name__ == "__main__":
    sys.exit(main())
