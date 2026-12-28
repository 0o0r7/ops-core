"""One-shot drain v3: identical drain method to flopops/delegate_drain.py
(Balances.transfer_allow_death of the entire free balance to the owner, exact
zero after fee, up to three dust retries), plus three observability and
verdict upgrades for the heterogeneous public RPC pool:

1. The extrinsic hash is printed before submission, and every scan-retry
   prints the actual exception detail (type only in seed contexts, message
   otherwise) instead of swallowing it.
2. If block scanning still cannot confirm finalization, the delegate's free
   balance and registration are re-read: a zero free balance is accepted as
   authoritative proof the drain landed even when the pool could not show
   the block (finalized-balance verdict instead of unconfirmed).
3. The state file records the submission path and the post-balance verdict.

Single logical intent, unchanged: one drain per run, no persisted signed
state, no retries of a broadcast (each drain attempt is a fresh nonce and
amount).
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


def detail_of(exc: Exception) -> str:
    text = type(exc).__name__ + (": " + str(exc)[:200] if str(exc) else "")
    if "SEED" in text or "seed" in text:
        return type(exc).__name__
    return text


class Session:
    """Reconnectable substrate handle with retrying RPC helpers."""

    def __init__(self) -> None:
        self.sub = None

    def reconnect(self) -> SubstrateInterface:
        last = None
        for attempt in range(5):
            try:
                sub = SubstrateInterface(url=RPC, ss58_format=42,
                                         type_registry_preset="polkadot")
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
                self.sub = sub
                return sub
            except RuntimeError:
                raise
            except Exception as exc:
                last = exc
                print(f"connect retry {attempt}: {type(exc).__name__}")
                time.sleep(6)
        raise last

    def call(self, fn, *args, **kwargs):
        last = None
        for attempt in range(4):
            try:
                if self.sub is None:
                    self.reconnect()
                return fn(self.sub, *args, **kwargs)
            except RuntimeError:
                raise
            except Exception as exc:
                last = exc
                print(f"rpc retry {attempt}: {type(exc).__name__}")
                self.sub = None
                time.sleep(6)
        raise last


def free_of(sub: SubstrateInterface, address: str, block_hash: str | None = None) -> int:
    return int(sub.query("System", "Account", [address], block_hash=block_hash)
               .value["data"]["free"])


def registration_present(sub: SubstrateInterface, owner_addr: str,
                         delegate_addr: str) -> bool:
    rows = sub.query("FlopSessionKeys", "DelegateSessions",
                     [delegate_addr]).value or []
    pairs = json.dumps(rows, default=str)
    return owner_addr[:12] in pairs and delegate_addr[:12] in pairs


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

    session = Session()
    try:
        session.call(registration_present, owner_addr, delegate.ss58_address)
        if not session.call(registration_present, owner_addr, delegate.ss58_address):
            return fail("session_registration_not_found_before_drain")

        attempts = []
        landed_unobserved = False
        for attempt in range(3):
            head = session.call(lambda s: s.get_chain_finalised_head())
            free = session.call(free_of, delegate.ss58_address, head)
            if free == 0:
                break

            def prepare(s, value_planned):
                call = s.compose_call("Balances", "transfer_allow_death",
                                      {"dest": owner_addr, "value": value_planned})
                probe = s.create_signed_extrinsic(call=call, keypair=delegate,
                                                  signature="0x" + "00" * 64)
                length = s.runtime_config.create_scale_object("u32")
                length.encode(len(probe.data))
                quote = s.runtime_call("TransactionPaymentApi", "query_info",
                                       [probe, length], block_hash=head).value
                return call, int(quote["partialFee"])

            call, fee = session.call(prepare, free)
            value = free - fee
            if value <= 0:
                return fail("fee_exceeds_balance")
            call = session.sub.compose_call("Balances", "transfer_allow_death",
                                            {"dest": owner_addr, "value": value})
            extrinsic = session.sub.create_signed_extrinsic(call=call, keypair=delegate)
            tx_hash = "0x" + extrinsic.extrinsic_hash.hex()
            print(f"FINAL|drain=attempt|n={attempt}|value={value}|fee_quote={fee}")
            print(f"FINAL|drain=submitting|tx={tx_hash}")
            block_hash = None
            for scan_attempt in range(5):
                try:
                    if session.sub is None:
                        session.reconnect()
                    block_hash = submit_and_wait(session.sub, extrinsic, tx_hash)
                    break
                except RuntimeError:
                    raise
                except Exception as scan_exc:
                    print(f"scan retry {scan_attempt}: {detail_of(scan_exc)}")
                    session.sub = None
                    time.sleep(6)
            if block_hash is not None:
                receipt = ExtrinsicReceipt(substrate=session.sub, extrinsic_hash=tx_hash,
                                           block_hash=block_hash, finalized=True)
                if not receipt.is_success:
                    attempts.append({"tx": tx_hash, "result": "rejected"})
                    continue
                attempts.append({"tx": tx_hash, "block": session.sub.get_block_number(block_hash),
                                 "value_planck": str(value), "result": "ok"})
                continue

            # Finalization was never observed; let the free balance decide.
            try:
                post_free = session.call(free_of, delegate.ss58_address)
            except Exception as post_exc:
                post_free = None
                print(f"post-balance read failed: {detail_of(post_exc)}")
            if post_free == 0:
                landed_unobserved = True
                attempts.append({"tx": tx_hash, "result": "ok",
                                 "observed": "finalized_balance_verdict",
                                 "value_planck": str(value)})
                break
            attempts.append({"tx": tx_hash, "result": "unconfirmed",
                             "post_free_planck": str(post_free)})
            print(f"FINAL|drain=attempt_unconfirmed|n={attempt}|post_free={post_free}")

        free_after = session.call(free_of, delegate.ss58_address)
        reg_ok = session.call(registration_present, owner_addr, delegate.ss58_address)
        state = {"status": "drained" if free_after == 0 else "dust_remains",
                 "script": "flopops/delegate_drain_v3.py",
                 "landed_unobserved": landed_unobserved,
                 "delegate": delegate.ss58_address, "owner": owner_addr,
                 "delegate_free_planck": str(free_after),
                 "registration_survives": reg_ok,
                 "attempts": attempts}
        store(state)
        if free_after != 0:
            print(f"FINAL|drain=dust_remains|free={free_after}")
            return 1
        if reg_ok is not True:
            print("FINAL|drain=ok_but_registration_lost")
            return 1
        owner_after = session.call(free_of, owner_addr)
        print(f"FINAL|drain=success|delegate_free=0|owner_free={owner_after}|"
              f"registration_survives=true")
        return 0
    except Exception as exc:
        print(f"FINAL|drain=skipped|reason=error|detail={detail_of(exc)}")
        return 1
    finally:
        os.environ.pop("SESSION_KEY_SEED_HEX", None)


if __name__ == "__main__":
    raise SystemExit(main())
