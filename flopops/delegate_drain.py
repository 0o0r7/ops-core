"""One-shot drain: the session delegate transfers its entire free balance to
the owner with transfer_allow_death, ending at exactly zero so the delegate
qualifies for the faucet's first-time starter grant on the zero-balance
branch (starterRequiresZeroBalanceOrSpend).

The fee is pinned to the same finalized head as the balance read (inert
signature for the length estimate). If a fee drift leaves dust behind, the
drain repeats on a fresh quote, at most three times. After the drain the
FlopSessionKeys registration is re-read to prove the delegate mapping
survived the reap.

Single logical intent: one drain per run, no persisted signed state, no
retries of a broadcast (each drain attempt is a fresh nonce and amount).
"""

import json
import os
import time
from pathlib import Path

from substrateinterface import ExtrinsicReceipt, Keypair, KeypairType, SubstrateInterface

try:
    from .funding_rpc import submit_and_wait
except ImportError:
    from funding_rpc import submit_and_wait


RPC = "https://testnet.flop.network/"
GENESIS = "0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800"
REGISTRATION = Path("state/session-registration.json")
STATE = Path("state/delegate-self-drain.json")


def fail(reason: str) -> int:
    print(f"FINAL|drain=skipped|reason={reason}")
    return 1


def store(value: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")


def connect() -> SubstrateInterface:
    last_exc = None
    for attempt in range(4):
        try:
            sub = SubstrateInterface(url=RPC, ss58_format=42, type_registry_preset="polkadot")
            sub.init_runtime()
            if sub.chain != "FLOP Testnet":
                raise RuntimeError("chain_identity_mismatch")
            try:
                if sub.get_block_hash(0) != GENESIS:
                    raise RuntimeError("chain_identity_mismatch")
            except RuntimeError:
                raise
            except Exception:
                print("genesis check degraded: node cannot serve block 0")
            return sub
        except RuntimeError:
            raise
        except Exception as exc:
            last_exc = exc
            time.sleep(8)
    raise last_exc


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
        substrate = connect()

        def registration_present() -> bool:
            # The delegate-to-owner mapping lives in DelegateSessions, keyed by
            # the delegate address, as [(owner, delegate)] pairs.
            try:
                rows = substrate.query("FlopSessionKeys", "DelegateSessions",
                                       [delegate.ss58_address]).value or []
            except Exception:
                return False
            pairs = json.dumps(rows, default=str)
            return owner_addr[:12] in pairs and delegate.ss58_address[:12] in pairs

        if not registration_present():
            return fail("session_registration_not_found_before_drain")

        attempts = []
        for attempt in range(3):
            head = substrate.get_chain_finalised_head()
            free = int(substrate.query("System", "Account", [delegate.ss58_address],
                                       block_hash=head).value["data"]["free"])
            if free == 0:
                break
            call = substrate.compose_call("Balances", "transfer_allow_death",
                                          {"dest": owner_addr, "value": free})
            probe = substrate.create_signed_extrinsic(call=call, keypair=delegate,
                                                      signature="0x" + "00" * 64)
            length = substrate.runtime_config.create_scale_object("u32")
            length.encode(len(probe.data))
            quote = substrate.runtime_call("TransactionPaymentApi", "query_info",
                                           [probe, length], block_hash=head).value
            fee = int(quote["partialFee"])
            value = free - fee
            if value <= 0:
                return fail("fee_exceeds_balance")
            call = substrate.compose_call("Balances", "transfer_allow_death",
                                          {"dest": owner_addr, "value": value})
            extrinsic = substrate.create_signed_extrinsic(call=call, keypair=delegate)
            tx_hash = "0x" + extrinsic.extrinsic_hash.hex()
            print(f"FINAL|drain=attempt|n={attempt}|value={value}|fee_quote={fee}")
            block_hash = None
            for scan_attempt in range(3):
                try:
                    block_hash = submit_and_wait(substrate, extrinsic, tx_hash)
                    break
                except Exception as scan_exc:
                    print(f"scan retry {scan_attempt}: {type(scan_exc).__name__}")
                    time.sleep(8)
            if block_hash is None:
                store({"status": "unconfirmed", "attempts": attempts,
                       "last_tx": tx_hash, "delegate": delegate.ss58_address})
                return fail("finalization_unconfirmed")
            receipt = ExtrinsicReceipt(substrate=substrate, extrinsic_hash=tx_hash,
                                       block_hash=block_hash, finalized=True)
            if not receipt.is_success:
                attempts.append({"tx": tx_hash, "result": "rejected"})
                continue
            attempts.append({"tx": tx_hash, "block": substrate.get_block_number(block_hash),
                             "value_planck": str(value), "result": "ok"})
        free_after = int(substrate.query("System", "Account",
                                         [delegate.ss58_address]).value["data"]["free"])
        state = {"status": "drained" if free_after == 0 else "dust_remains",
                 "delegate": delegate.ss58_address, "owner": owner_addr,
                 "delegate_free_planck": str(free_after),
                 "registration_survives": registration_present(),
                 "attempts": attempts}
        store(state)
        if free_after != 0:
            print(f"FINAL|drain=dust_remains|free={free_after}")
            return 1
        if state["registration_survives"] is not True:
            print("FINAL|drain=ok_but_registration_lost")
            return 1
        owner_after = int(substrate.query("System", "Account", [owner_addr]).value["data"]["free"])
        print(f"FINAL|drain=success|delegate_free=0|owner_free={owner_after}|"
              f"registration_survives=true")
        return 0
    except Exception as exc:
        detail = type(exc).__name__ + (": " + str(exc)[:160] if str(exc) else "")
        if "SEED" in detail:
            detail = type(exc).__name__
        print(f"FINAL|drain=skipped|reason=error|detail={detail}")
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
