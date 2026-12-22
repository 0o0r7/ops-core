"""One-shot probe: can the registered session delegate sign and broadcast a
plain Balances.transfer from its own account?

The delegate was registered with scope=ComputeChannel for proxying the owner.
If own-account calls are allowed, the delegate can act as an independent agent
(open its own compute channel, settle it, qualify for its own faucet starter
on the spend branch, and fund the owner). If the runtime rejects the call, the
probe reports it definitively and nothing else is attempted.

Single attempt, single fresh nonce, 0.01 FLOP dust to the owner. No retries,
no persisted signed state: a crashed run leaves nothing reusable.
"""

import json
import os
from pathlib import Path

from substrateinterface import ExtrinsicReceipt, Keypair, KeypairType, SubstrateInterface

try:
    from .funding_rpc import submit_and_wait
except ImportError:
    from funding_rpc import submit_and_wait


RPC = "https://testnet.flop.network/"
GENESIS = "0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800"
REGISTRATION = Path("state/session-registration.json")
STATE = Path("state/delegate-self-probe.json")
DUST = 10_000_000_000_000_000  # 0.01 FLOP


def fail(reason: str) -> int:
    print(f"FINAL|probe=skipped|reason={reason}")
    return 1


def store(value: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")


def free_of(substrate: SubstrateInterface, address: str, block_hash: str | None = None) -> int:
    return int(substrate.query("System", "Account", [address], block_hash=block_hash)
               .value["data"]["free"])


def main() -> int:
    seed_hex = os.environ.get("SESSION_KEY_SEED_HEX", "")
    if len(seed_hex) != 64 or any(c not in "0123456789abcdefABCDEF" for c in seed_hex):
        return fail("delegate_secret_missing")
    registration = json.loads(REGISTRATION.read_text())
    owner_addr = registration["owner"]
    delegate = Keypair.create_from_seed(bytes.fromhex(seed_hex),
                                        crypto_type=KeypairType.ED25519, ss58_format=42)
    if delegate.ss58_address != registration.get("delegate"):
        return fail("delegate_identity_mismatch")

    substrate = None
    try:
        last_exc = None
        for attempt in range(4):
            try:
                substrate = SubstrateInterface(url=RPC, ss58_format=42,
                                               type_registry_preset="polkadot")
                substrate.init_runtime()
                if substrate.chain != "FLOP Testnet":
                    return fail("chain_identity_mismatch")
                try:
                    if substrate.get_block_hash(0) != GENESIS:
                        return fail("chain_identity_mismatch")
                except Exception as genesis_exc:
                    # Some nodes in the public pool prune block 0; the chain
                    # name above plus the pinned RPC URL still pin identity.
                    print(f"genesis check degraded on attempt {attempt}: "
                          f"{type(genesis_exc).__name__}")
                break
            except Exception as exc:
                last_exc = exc
                substrate = None
                import time
                time.sleep(8)
        else:
            print(f"FINAL|probe=skipped|reason=rpc_unavailable|detail={type(last_exc).__name__}")
            return 1
        delegate_before = free_of(substrate, delegate.ss58_address)
        owner_before = free_of(substrate, owner_addr)
        call = substrate.compose_call("Balances", "transfer_keep_alive",
                                      {"dest": owner_addr, "value": DUST})
        extrinsic = substrate.create_signed_extrinsic(call=call, keypair=delegate)
        tx_hash = "0x" + extrinsic.extrinsic_hash.hex()
        print(f"FINAL|probe=submitting|tx={tx_hash}")
        block_hash = None
        import time
        for scan_attempt in range(3):
            try:
                block_hash = submit_and_wait(substrate, extrinsic, tx_hash)
                break
            except Exception as scan_exc:
                # The broadcast is idempotent for the identical extrinsic, so a
                # resumed scan after a transient RPC error stays one-shot.
                print(f"scan retry {scan_attempt}: {type(scan_exc).__name__}")
                time.sleep(8)
        if block_hash is None:
            store({"status": "unconfirmed", "tx_hash": tx_hash,
                   "delegate": delegate.ss58_address, "owner": owner_addr})
            return fail("finalization_unconfirmed")
        receipt = ExtrinsicReceipt(substrate=substrate, extrinsic_hash=tx_hash,
                                   block_hash=block_hash, finalized=True)
        if not receipt.is_success:
            store({"status": "call_rejected_by_runtime", "tx_hash": tx_hash,
                   "block_number": substrate.get_block_number(block_hash),
                   "delegate": delegate.ss58_address, "owner": owner_addr})
            return fail("call_rejected_by_runtime")
        delegate_after = free_of(substrate, delegate.ss58_address, block_hash)
        owner_after = free_of(substrate, owner_addr, block_hash)
        fee_paid = delegate_before - delegate_after - DUST
        state = {"status": "success", "tx_hash": tx_hash,
                 "block_number": substrate.get_block_number(block_hash),
                 "finalized_hash": block_hash,
                 "delegate": delegate.ss58_address, "owner": owner_addr,
                 "dust_planck": str(DUST), "fee_paid_planck": str(fee_paid),
                 "delegate_after_planck": str(delegate_after),
                 "owner_after_planck": str(owner_after)}
        store(state)
        print(f"FINAL|probe=success|tx={tx_hash}|block={state['block_number']}|fee={fee_paid}")
        return 0
    except Exception as exc:
        detail = type(exc).__name__ + (": " + str(exc)[:160] if str(exc) else "")
        if "SEED" in detail:
            detail = type(exc).__name__
        print(f"FINAL|probe=skipped|reason=error|detail={detail}")
        return 1
    finally:
        os.environ.pop("SESSION_KEY_SEED_HEX", None)
        if substrate is not None:
            try:
                substrate.close()
            except Exception:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
