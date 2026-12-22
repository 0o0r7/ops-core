#!/usr/bin/env python3
"""One-shot return transfer: the funded delegate sends its entire free balance
back to the owner (transfer_keep_alive — the delegate is alive and stays above
the existential deposit). Fee pinned to the same finalized head as the balance
read. Single attempt, fresh nonce, no persisted signed state."""
import json, os, time
from pathlib import Path
from substrateinterface import ExtrinsicReceipt, Keypair, KeypairType, SubstrateInterface
try:
    from .funding_rpc import submit_and_wait
except ImportError:
    from funding_rpc import submit_and_wait

RPC = "https://testnet.flop.network/"
GENESIS = "0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800"
REGISTRATION = Path("state/session-registration.json")
STATE = Path("state/delegate-return.json")

def fail(reason):
    print(f"FINAL|return=skipped|reason={reason}")
    return 1

def store(value):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")

def free_of(sub, address, block_hash=None):
    return int(sub.query("System", "Account", [address], block_hash=block_hash).value["data"]["free"])

def main():
    seed_hex = os.environ.get("SESSION_KEY_SEED_HEX", "")
    if len(seed_hex) != 64 or any(c not in "0123456789abcdefABCDEF" for c in seed_hex):
        return fail("delegate_secret_missing")
    registration = json.loads(REGISTRATION.read_text())
    owner_addr = registration["owner"]
    delegate = Keypair.create_from_seed(bytes.fromhex(seed_hex), crypto_type=KeypairType.ED25519, ss58_format=42)
    if delegate.ss58_address != registration.get("delegate"):
        return fail("delegate_identity_mismatch")

    sub = None
    try:
        for attempt in range(5):
            try:
                sub = SubstrateInterface(url=RPC, ss58_format=42, type_registry_preset="polkadot")
                sub.init_runtime()
                if sub.chain != "FLOP Testnet":
                    return fail("chain_identity_mismatch")
                break
            except Exception as exc:
                print(f"connect retry {attempt}: {type(exc).__name__}")
                sub = None
                time.sleep(6)
        if sub is None:
            return fail("rpc_unavailable")
        head = sub.get_chain_finalised_head()
        free = free_of(sub, delegate.ss58_address, head)
        if free <= 0:
            return fail("delegate_balance_zero")
        call = sub.compose_call("Balances", "transfer_keep_alive", {"dest": owner_addr, "value": free})
        probe = sub.create_signed_extrinsic(call=call, keypair=delegate, signature="0x" + "00" * 64)
        length = sub.runtime_config.create_scale_object("u32")
        length.encode(len(probe.data))
        fee = int(sub.runtime_call("TransactionPaymentApi", "query_info", [probe, length], block_hash=head).value["partialFee"])
        value = free - fee
        if value <= 0:
            return fail("fee_exceeds_balance")
        call = sub.compose_call("Balances", "transfer_keep_alive", {"dest": owner_addr, "value": value})
        extrinsic = sub.create_signed_extrinsic(call=call, keypair=delegate)
        tx_hash = "0x" + extrinsic.extrinsic_hash.hex()
        print(f"FINAL|return=attempt|value={value}|fee_quote={fee}")
        block_hash = None
        for scan_attempt in range(4):
            try:
                block_hash = submit_and_wait(sub, extrinsic, tx_hash)
                break
            except Exception as scan_exc:
                print(f"scan retry {scan_attempt}: {type(scan_exc).__name__}")
                time.sleep(6)
        if block_hash is None:
            store({"status": "unconfirmed", "tx_hash": tx_hash})
            return fail("finalization_unconfirmed")
        receipt = ExtrinsicReceipt(substrate=sub, extrinsic_hash=tx_hash, block_hash=block_hash, finalized=True)
        if not receipt.is_success:
            store({"status": "rejected", "tx_hash": tx_hash})
            return fail("transfer_rejected")
        delegate_after = free_of(sub, delegate.ss58_address, block_hash)
        owner_after = free_of(sub, owner_addr, block_hash)
        fee_paid = free - delegate_after - value
        store({"status": "success", "tx_hash": tx_hash, "block_number": sub.get_block_number(block_hash),
               "value_planck": str(value), "fee_quote_planck": str(fee), "fee_paid_planck": str(fee_paid),
               "delegate_after_planck": str(delegate_after), "owner_after_planck": str(owner_after)})
        print(f"FINAL|return=success|tx={tx_hash}|block={sub.get_block_number(block_hash)}|owner_free={owner_after}")
        return 0
    except Exception as exc:
        detail = type(exc).__name__ + (": " + str(exc)[:160] if str(exc) else "")
        if "SEED" in detail:
            detail = type(exc).__name__
        print(f"FINAL|return=skipped|reason=error|detail={detail}")
        return 1
    finally:
        os.environ.pop("SESSION_KEY_SEED_HEX", None)

if __name__ == "__main__":
    raise SystemExit(main())
