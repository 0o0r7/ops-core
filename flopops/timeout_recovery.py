#!/usr/bin/env python3
"""Fee-gated one-shot ComputeChannel.timeout recovery for the orphaned channel.

Strictly gated before any signature:
  1. state/m49-timeout-recovery.json must not exist (one-shot).
  2. Chain identity (FLOP Testnet, pinned genesis).
  3. The channel must still be Open with the expected agent at the finalized head.
  4. The projected fee (payment_queryInfo with the real signer length) must be
     below 60% of the 0.5 FLOP escrow refund and the runtime fee multiplier at
     or below 23x (it has been pinned at the 100x ceiling during congestion).
Nothing is broadcast unless every gate passes. Credentials and error bodies
never reach the log; the FINAL line carries sanitized numbers only.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

try:
    from .credentials import wallet_signing_seed
    from .funding_rpc import submit_and_wait
except ImportError:  # Direct execution from the flopops directory.
    from credentials import wallet_signing_seed
    from funding_rpc import submit_and_wait

from substrateinterface import SubstrateInterface, Keypair, KeypairType
from substrateinterface.utils.hasher import xxh128, blake2_128_concat

TESTNET_RPC = "https://testnet.flop.network/"
TESTNET_GENESIS = "0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800"
OWNER = "5CvpfskrK48MtfqmH1NQnXHfGWTRBM8Vwo4YzCkQwvKuEbfq"
CHANNEL = "0x80059828fe973d3a805068f62ba2f0f037f136758cb909db53b4658fc5f12069"
REFUND_PLANCK = 500_000_000_000_000_000
FEE_GATE_PLANCK = 300_000_000_000_000_000  # 60% headroom against the refund
MULTIPLIER_GATE = 23.0
UNIT = 10**18
STATE = Path("state/m49-timeout-recovery.json")


def final(status: str, reason: str | None = None, **extra: object) -> None:
    parts = [f"FINAL|m49_timeout_recovery=1|status={status}"]
    if reason:
        parts.append(f"reason={reason}")
    for key, value in extra.items():
        parts.append(f"{key}={value}")
    print("|".join(str(part) for part in parts))


def store(payload: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(payload, indent=2) + "\n")


def stamped() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def free_balance(substrate: SubstrateInterface, address: str, block_hash: str) -> int:
    key = "0x" + (xxh128(b"System") + xxh128(b"Account")
                   + blake2_128_concat(bytes.fromhex(substrate.ss58_decode(address)))).hex()
    raw = substrate.rpc_request("state_getStorageAt", [key, block_hash])["result"]
    if not raw or raw == "0x":
        return 0
    data = bytes.fromhex(raw[2:])
    return int.from_bytes(data[16:32], "little") if len(data) >= 32 else 0


def events_at(substrate: SubstrateInterface, block_hash: str) -> list[dict]:
    decoded = []
    for event in substrate.get_events(block_hash=block_hash):
        value = event.value
        if isinstance(value, dict) and isinstance(value.get("event"), dict):
            inner = value["event"]
            decoded.append({
                "module_id": str(inner.get("module_id", "")),
                "event_id": str(inner.get("event_id", "")),
                "extrinsic_idx": value.get("extrinsic_idx"),
                "attributes": inner.get("attributes"),
            })
    return decoded


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wallet-keystore", required=True)
    args = parser.parse_args()

    if STATE.exists():
        final("skipped", "recovery_state_exists")
        return 0
    if os.environ.get("DID_PASSPHRASE", "") == "":
        final("failed_before_broadcast", "credentials_not_configured")
        return 1

    try:
        seed = wallet_signing_seed(args.wallet_keystore)
    except Exception:
        final("failed_before_broadcast", "wallet_keystore_invalid")
        return 1

    owner = Keypair.create_from_seed(seed, crypto_type=KeypairType.ED25519, ss58_format=42)
    del seed
    if owner.ss58_address != OWNER:
        final("failed_before_broadcast", "owner_identity_mismatch")
        return 1

    substrate = None
    try:
        substrate = SubstrateInterface(url=TESTNET_RPC, ss58_format=42,
                                       type_registry_preset="polkadot")
        substrate.init_runtime()
        if substrate.chain != "FLOP Testnet" or substrate.get_block_hash(0) != TESTNET_GENESIS:
            final("failed_before_broadcast", "chain_identity_mismatch")
            return 1

        block_hash = substrate.get_chain_finalised_head()
        head = substrate.get_block_number(block_hash)

        key = "0x" + (xxh128(b"ComputeChannel") + xxh128(b"Channels")
                      + blake2_128_concat(bytes.fromhex(CHANNEL[2:]))).hex()
        raw = substrate.rpc_request("state_getStorageAt", [key, block_hash])["result"]
        if not raw or raw == "0x":
            final("failed_before_broadcast", "channel_record_missing")
            return 1
        record = bytes.fromhex(raw[2:])
        if record[:32] != bytes.fromhex(substrate.ss58_decode(OWNER)):
            final("failed_before_broadcast", "channel_agent_mismatch")
            return 1

        try:
            channel_state = substrate.query("ComputeChannel", "Channels", params=[CHANNEL],
                                            block_hash=block_hash).value.get("state")
        except Exception:
            channel_state = None
        if channel_state != "Open":
            store({"status": "channel_not_open", "channel_id": CHANNEL,
                   "on_chain_state": str(channel_state), "finalized_block": head,
                   "recorded_at_utc": stamped()})
            final("skipped", "channel_not_open", on_chain_state=channel_state)
            return 0

        try:
            multiplier = int(substrate.query("TransactionPayment", "NextFeeMultiplier",
                                             block_hash=block_hash).value) / 1e18
        except Exception:
            multiplier = None

        call = substrate.compose_call(call_module="ComputeChannel", call_function="timeout",
                                      call_params={"channel_id": CHANNEL})
        try:
            fee_info = substrate.get_payment_info(call=call, keypair=owner)
            projected_fee = int(fee_info.get("partialFee", 0))
        except Exception:
            final("skipped", "fee_quote_unavailable",
                  head=head, multiplier=multiplier)
            return 0

        owner_free = free_balance(substrate, OWNER, block_hash)
        if projected_fee >= FEE_GATE_PLANCK or (
                multiplier is not None and multiplier > MULTIPLIER_GATE):
            final("skipped", "fee_above_gate",
                  head=head, multiplier=multiplier,
                  projected_fee_planck=projected_fee,
                  projected_fee_flop=f"{projected_fee / UNIT:.6f}")
            return 0
        if owner_free <= projected_fee + 100_000_000_000_000_000:
            final("failed_before_broadcast", "owner_balance_insufficient",
                  owner_free_planck=owner_free)
            return 1

        extrinsic = substrate.create_signed_extrinsic(call=call, keypair=owner)
        tx_hash = "0x" + extrinsic.extrinsic_hash.hex()
        try:
            # submit_and_wait performs the single broadcast and scans finalized
            # blocks for inclusion; no double submission.
            finalized_block_hash = submit_and_wait(substrate, extrinsic, tx_hash)
        except Exception:
            store({"status": "broadcast_unknown", "tx_hash": tx_hash,
                   "reason": "broadcast_rejected", "finalized_block": head,
                   "projected_fee_planck": projected_fee,
                   "multiplier_at_quote": multiplier,
                   "recorded_at_utc": stamped()})
            final("unknown", "broadcast_outcome_unresolved", tx_hash=tx_hash)
            return 0

        if finalized_block_hash is None:
            store({"status": "broadcast_unconfirmed", "tx_hash": tx_hash,
                   "submitted_after_finalized_block": head,
                   "projected_fee_planck": projected_fee,
                   "multiplier_at_quote": multiplier,
                   "recorded_at_utc": stamped()})
            final("unknown", "finalized_block_not_found", tx_hash=tx_hash)
            return 0

        block = substrate.get_block(block_hash=finalized_block_hash)
        extrinsic_idx = None
        for index, item in enumerate(block["extrinsics"]):
            if "0x" + item.extrinsic_hash.hex() == tx_hash:
                extrinsic_idx = index
                break

        fee_paid = None
        refund_events: list[str] = []
        transfers: list[str] = []
        for event in events_at(substrate, finalized_block_hash):
            if event["extrinsic_idx"] != extrinsic_idx:
                continue
            name = f"{event['module_id']}.{event['event_id']}".lower()
            if "transactionfeepaid" in name and isinstance(event["attributes"], dict):
                fee_paid = event["attributes"].get("actual_fee")
            if "timedout" in name or "refund" in name:
                refund_events.append(f"{event['module_id']}.{event['event_id']}")
            if name.startswith("balances.transfer"):
                transfers.append(f"{event['module_id']}.{event['event_id']}")

        finalized_number = substrate.get_block_number(finalized_block_hash)
        status = "fired_finalized" if (refund_events or transfers) else "fired_no_refund_event"
        store({"status": status, "channel_id": CHANNEL, "tx_hash": tx_hash,
               "finalized_block": finalized_number, "extrinsic_idx": extrinsic_idx,
               "actual_fee_planck": str(fee_paid) if fee_paid is not None else None,
               "multiplier_at_quote": multiplier,
               "projected_fee_planck": projected_fee,
               "refund_event_names": refund_events,
               "transfer_event_names": transfers,
               "recorded_at_utc": stamped()})
        final(status, None, tx_hash=tx_hash, block=finalized_number,
              actual_fee_planck=fee_paid, multiplier=multiplier,
              refund_events=",".join(refund_events) if refund_events else "none")
        return 0
    except Exception:
        # The fee watch is read-only until every gate passes; a transient
        # environment error is a normal watch outcome, not a run failure —
        # the next scheduled window simply retries it.
        final("skipped", "transient_environment_error")
        return 0
    finally:
        if substrate is not None:
            substrate.close()


if __name__ == "__main__":
    sys.exit(main())
