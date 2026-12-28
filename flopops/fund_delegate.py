"""One-shot transfer from the existing owner wallet to its registered session delegate.

No stage retries or replaces a signed transaction. A signed but unconfirmed
attempt stays parked for finalized reconciliation.
"""

import argparse
import json
import os
from pathlib import Path

from substrateinterface import ExtrinsicReceipt, Keypair, KeypairType, SubstrateInterface

try:
    from .credentials import wallet_decrypt
    from .funding_policy import (FUND_AMOUNT, MAX_FUNDING_FEE, V7_AMOUNT, V8_AMOUNT, V8_EXPECTED_DELEGATE,
                                 V8_MAX_FEE, V9_AMOUNT, V9_MAX_FEE, funding_gate, v7_funding_allowed,
                                 v8_funding_gate, v9_funding_gate)
    from .funding_rpc import submit_and_wait, submit_with_pool_retry
except ImportError:
    from credentials import wallet_decrypt
    from funding_policy import (FUND_AMOUNT, MAX_FUNDING_FEE, V7_AMOUNT, V8_AMOUNT, V8_EXPECTED_DELEGATE,
                                V8_MAX_FEE, V9_AMOUNT, V9_MAX_FEE, funding_gate, v7_funding_allowed,
                                v8_funding_gate, v9_funding_gate)
    from funding_rpc import submit_and_wait, submit_with_pool_retry


RPC = "https://testnet.flop.network/"
GENESIS = "0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800"
STATE = Path("state/m49-delegate-funding.json")
REGISTRATION = Path("state/session-registration.json")


def fail(reason: str) -> int:
    print(f"FINAL|delegate_funding=skipped|reason={reason}")
    return 1


def store(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")
    temp.replace(path)


def free_balance(substrate: SubstrateInterface, address: str, block_hash: str | None = None) -> int:
    value = substrate.query("System", "Account", [address], block_hash=block_hash).value
    return int(value["data"]["free"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "sign", "mark", "submit", "reconcile"))
    parser.add_argument("--wallet-keystore", type=Path, required=True)
    parser.add_argument("--v7", action="store_true", help="Use the one-time v7 top-up policy")
    parser.add_argument("--v8", action="store_true", help="Use the one-time v8 delegate top-up policy")
    parser.add_argument("--v9", action="store_true",
                        help="Use the one-time v9 re-provision policy for the owner-drained delegate")
    args = parser.parse_args()
    if len([f for f in (args.v7, args.v8, args.v9) if f]) > 1:
        return fail("v7_v8_v9_are_exclusive")
    path = (Path("state/m49-v7-funding.json") if args.v7
            else Path("state/m49-v8-funding.json") if args.v8
            else Path("state/m49-v9-funding.json") if args.v9 else STATE)
    amount = V9_AMOUNT if args.v9 else V8_AMOUNT if args.v8 else V7_AMOUNT if args.v7 else FUND_AMOUNT
    prior = json.loads(path.read_text()) if path.exists() else None
    if args.stage == "prepare" and path.exists():
        return fail("funding_attempt_already_exists")
    expected = {"sign": ("pending",), "mark": ("signed", "transport_reconciled_no_broadcast"),
                "submit": ("broadcast_attempted",),
                "reconcile": ("reconciliation_required", "broadcast_attempted", "signed")}
    binding = {}
    if args.v7 or args.v8 or args.v9:
        run = os.environ.get("GITHUB_RUN_ID", "")
        attempt = os.environ.get("GITHUB_RUN_ATTEMPT", "")
        if not run.isdecimal() or attempt != "1" or os.environ.get("GITHUB_REF") != "refs/heads/main":
            return fail("v7_requires_fresh_main_run")
        binding = {"funding_run_id": run, "funding_run_attempt": attempt}
        # Reconciliation runs in a fresh runner by design: it completes an
        # already-parked signed attempt, so the same-run binding equality is
        # relaxed for it while the exact prepared bytes stay mandatory.
        if args.stage != "reconcile" and prior and any(prior.get(k) != v for k, v in binding.items()):
            return fail("funding_resume_prohibited")
        if args.v7 and not v7_funding_allowed(json.loads(STATE.read_text()), json.loads(REGISTRATION.read_text()), GENESIS):
            return fail("v7_previous_funding_or_registration_invalid")
        expected["mark"] = ("signed",)
    if args.stage != "prepare" and (not prior or prior.get("status") not in expected[args.stage]):
        return fail("funding_state_not_ready")
    if args.stage == "mark":
        store(path, {**prior, "status": "broadcast_attempted"})
        print("FINAL|delegate_funding=broadcast_attempted")
        return 0

    seed_hex = os.environ.get("SESSION_KEY_SEED_HEX", "")
    if len(seed_hex) != 64 or any(ch not in "0123456789abcdefABCDEF" for ch in seed_hex):
        return fail("delegate_secret_missing")
    if not os.environ.get("DID_PASSPHRASE"):
        return fail("owner_passphrase_missing")

    substrate = None
    try:
        keystore = json.loads(args.wallet_keystore.read_text())
        os.environ["WALLET_PASSPHRASE"] = os.environ["DID_PASSPHRASE"]
        plaintext = wallet_decrypt(args.wallet_keystore)
        owner = Keypair.create_from_seed(plaintext[16:48], crypto_type=KeypairType.ED25519, ss58_format=42)
        del plaintext
        delegate = Keypair.create_from_seed(bytes.fromhex(seed_hex), crypto_type=KeypairType.ED25519, ss58_format=42)
        registration = json.loads(REGISTRATION.read_text())
        if (owner.ss58_address != keystore.get("address") or owner.ss58_address != registration.get("owner")
                or delegate.ss58_address != registration.get("delegate") or owner.ss58_address == delegate.ss58_address):
            return fail("wallet_or_delegate_identity_mismatch")

        substrate = SubstrateInterface(url=RPC, ss58_format=42, type_registry_preset="polkadot")
        substrate.init_runtime()
        if substrate.chain != "FLOP Testnet" or substrate.get_block_hash(0) != GENESIS:
            return fail("chain_identity_mismatch")
        spec_version = int(substrate.runtime_version)
        head = substrate.get_chain_finalised_head() if (args.v7 or args.v8 or args.v9) else None
        multiplier_raw = int(substrate.query("TransactionPayment", "NextFeeMultiplier", block_hash=head).value)
        existential_deposit = int(substrate.get_constant("Balances", "ExistentialDeposit").value)
        owner_before = free_balance(substrate, owner.ss58_address, head)
        delegate_before = free_balance(substrate, delegate.ss58_address, head)
        if args.stage == "reconcile":
            # Finalized reconciliation first: the parked attempt may have been
            # included after its run ended (drain precedent: a 42-minute pool
            # inclusion latency). An exact-amount delegate balance proves the
            # prepared transfer landed; nothing is re-broadcast then.
            if delegate_before == amount:
                store(path, {**prior, "status": "funded", "tx_hash": prior.get("tx_hash"),
                             "observed": "finalized_balance_verdict",
                             "delegate_free_planck": str(delegate_before),
                             "owner_free_planck": str(owner_before)})
                print(f"FINAL|delegate_funding=funded_landed_unobserved|delegate={delegate_before}")
                return 0
            if delegate_before > 500_000_000_000_000_000:
                return fail("delegate_balance_changed_unexpected_funds")
        call = substrate.compose_call("Balances", "transfer_keep_alive", {
            "dest": delegate.ss58_address, "value": amount,
        })
        if args.v7 or args.v8 or args.v9:
            # Pin query_info and the multiplier to the same finalized block.
            # Like get_payment_info, use an inert signature for the size estimate.
            probe = substrate.create_signed_extrinsic(call=call, keypair=owner, signature="0x" + "00" * 64)
            length = substrate.runtime_config.create_scale_object("u32")
            length.encode(len(probe.data))
            quote = substrate.runtime_call("TransactionPaymentApi", "query_info", [probe, length],
                                           block_hash=head).value
        else:
            quote = substrate.get_payment_info(call=call, keypair=owner)
        quoted_fee = int(quote["partialFee"])
        if args.v9:
            bound = v9_funding_gate(quoted_fee=quoted_fee, multiplier_raw=multiplier_raw,
                                    owner_free=owner_before, delegate_free=delegate_before,
                                    existential_deposit=existential_deposit)
        elif args.v8:
            bound = v8_funding_gate(quoted_fee=quoted_fee, multiplier_raw=multiplier_raw,
                                    owner_free=owner_before, delegate_free=delegate_before,
                                    existential_deposit=existential_deposit)
        else:
            bound = funding_gate(quoted_fee=quoted_fee, multiplier_raw=multiplier_raw,
                                 spec_version=spec_version, owner_free=owner_before,
                                 delegate_free=delegate_before, existential_deposit=existential_deposit, v7=args.v7)
        if prior and (prior.get("owner") != owner.ss58_address
                      or prior.get("delegate") != delegate.ss58_address
                      or prior.get("amount_planck") != str(amount)):
            return fail("funding_intent_mismatch")

        if args.stage == "prepare":
            store(path, {**binding, "status": "pending", "network": "testnet", "genesis": GENESIS,
                   "owner": owner.ss58_address, "delegate": delegate.ss58_address,
                   "amount_planck": str(amount), "max_funding_fee_planck": str(MAX_FUNDING_FEE),
                   "quoted_fee_planck": str(quoted_fee), "worst_case_fee_planck": str(bound),
                   "runtime_spec_version": spec_version})
            print(f"FINAL|delegate_funding=pending|amount_planck={amount}")
            return 0

        if spec_version != prior.get("runtime_spec_version"):
            return fail("runtime_changed_since_intent")
        extrinsic = substrate.create_signed_extrinsic(call=call, keypair=owner)
        tx_hash = "0x" + extrinsic.extrinsic_hash.hex()
        if args.stage == "sign":
            store(path, {**prior, "status": "signed", "tx_hash": tx_hash,
                   "quoted_fee_planck": str(quoted_fee), "worst_case_fee_planck": str(bound)})
            print(f"FINAL|delegate_funding=signed|tx={tx_hash}")
            return 0
        if tx_hash != prior.get("tx_hash"):
            return fail("signed_transaction_changed")

        if args.stage == "reconcile":
            block_hash = submit_with_pool_retry(substrate, extrinsic, tx_hash)
        else:
            if args.v7 or args.v8 or args.v9:
                # A crash or timeout must leave no locally reusable submission state.
                store(path, {**prior, "status": "reconciliation_required"})
            block_hash = submit_and_wait(substrate, extrinsic, tx_hash)
        if block_hash is None:
            return fail("finalization_unconfirmed")
        receipt = ExtrinsicReceipt(substrate=substrate, extrinsic_hash=tx_hash,
                                   block_hash=block_hash, finalized=True)
        if not receipt.is_success:
            return fail("finalized_transfer_not_confirmed")
        owner_after = free_balance(substrate, owner.ss58_address, block_hash)
        delegate_after = free_balance(substrate, delegate.ss58_address, block_hash)
        fee_paid = owner_before - owner_after - amount
        state = {**prior, "status": "funded", "tx_hash": tx_hash,
                 "block_number": substrate.get_block_number(block_hash),
                 "owner_fee_paid_planck": str(fee_paid), "delegate_free_planck": str(delegate_after)}
        if fee_paid < 0 or fee_paid > (V9_MAX_FEE if args.v9 else V8_MAX_FEE if args.v8 else MAX_FUNDING_FEE) \
                or delegate_after != delegate_before + amount:
            state["status"] = "reconciliation_required"
        if args.v7 or args.v8 or args.v9:
            state.update(owner_free_planck=str(owner_after), delegate_before_planck=str(delegate_before),
                         owner_before_planck=str(owner_before), finalized_hash=block_hash)
        store(path, state)
        print(f"FINAL|delegate_funding={state['status']}|tx={tx_hash}|block={state['block_number']}")
        return 0 if state["status"] == "funded" else 1
    except Exception as exc:
        detail = type(exc).__name__ + (": " + str(exc)[:160] if str(exc) else "")
        if "PASSPHRASE" in detail or "SEED" in detail or "keystore" in detail.lower():
            detail = type(exc).__name__
        print(f"FINAL|delegate_funding=skipped|reason=verification_or_rpc_error|detail={detail}")
        return 1
    finally:
        os.environ.pop("SESSION_KEY_SEED_HEX", None)
        os.environ.pop("WALLET_PASSPHRASE", None)
        os.environ.pop("DID_PASSPHRASE", None)
        if substrate is not None:
            try:
                substrate.close()
            except Exception:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
