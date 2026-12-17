"""One-shot transfer from the existing owner wallet to its registered session delegate.

No stage retries or replaces a signed transaction. A signed but unconfirmed
attempt stays parked for finalized reconciliation.
"""

import argparse
import json
import os
import time
from pathlib import Path

from substrateinterface import ExtrinsicReceipt, Keypair, KeypairType, SubstrateInterface

try:
    from .credentials import wallet_decrypt
    from .funding_policy import FUND_AMOUNT, MAX_FUNDING_FEE, funding_gate
except ImportError:
    from credentials import wallet_decrypt
    from funding_policy import FUND_AMOUNT, MAX_FUNDING_FEE, funding_gate


RPC = "https://testnet.flop.network/"
GENESIS = "0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800"
STATE = Path("state/m49-delegate-funding.json")
REGISTRATION = Path("state/session-registration.json")


def fail(reason: str) -> int:
    print(f"FINAL|delegate_funding=skipped|reason={reason}")
    return 1


def store(value: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    temp = STATE.with_suffix(".json.tmp")
    temp.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")
    temp.replace(STATE)


def free_balance(substrate: SubstrateInterface, address: str) -> int:
    value = substrate.query("System", "Account", [address]).value
    return int(value["data"]["free"])


def submit_and_wait(substrate: SubstrateInterface, extrinsic, tx_hash: str,
                    timeout_seconds: int = 150) -> str | None:
    """Broadcast once over HTTP, then inspect finalized blocks without a subscription."""
    last_scanned = substrate.get_block_number(substrate.get_chain_finalised_head())
    receipt = substrate.submit_extrinsic(extrinsic, wait_for_inclusion=False,
                                         wait_for_finalization=False)
    if receipt.extrinsic_hash != tx_hash:
        raise ValueError("submitted_transaction_changed")
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        head = substrate.get_block_number(substrate.get_chain_finalised_head())
        for number in range(last_scanned + 1, head + 1):
            block_hash = substrate.get_block_hash(number)
            block = substrate.get_block(block_hash=block_hash)
            if any("0x" + item.extrinsic_hash.hex() == tx_hash
                   for item in block["extrinsics"]):
                return block_hash
        last_scanned = head
        time.sleep(3)
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "sign", "mark", "submit"))
    parser.add_argument("--wallet-keystore", type=Path, required=True)
    args = parser.parse_args()
    prior = json.loads(STATE.read_text()) if STATE.exists() else None
    if args.stage == "prepare" and prior:
        return fail("funding_attempt_already_exists")
    expected = {"sign": ("pending",), "mark": ("signed", "transport_reconciled_no_broadcast"),
                "submit": ("broadcast_attempted",)}
    if args.stage != "prepare" and (not prior or prior.get("status") not in expected[args.stage]):
        return fail("funding_state_not_ready")
    if args.stage == "mark":
        store({**prior, "status": "broadcast_attempted"})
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
        multiplier_raw = int(substrate.query("TransactionPayment", "NextFeeMultiplier").value)
        existential_deposit = int(substrate.get_constant("Balances", "ExistentialDeposit").value)
        owner_before = free_balance(substrate, owner.ss58_address)
        delegate_before = free_balance(substrate, delegate.ss58_address)
        call = substrate.compose_call("Balances", "transfer_keep_alive", {
            "dest": delegate.ss58_address, "value": FUND_AMOUNT,
        })
        quote = substrate.get_payment_info(call=call, keypair=owner)
        quoted_fee = int(quote["partialFee"])
        bound = funding_gate(quoted_fee=quoted_fee, multiplier_raw=multiplier_raw,
                             spec_version=spec_version, owner_free=owner_before,
                             delegate_free=delegate_before, existential_deposit=existential_deposit)
        if prior and (prior.get("owner") != owner.ss58_address
                      or prior.get("delegate") != delegate.ss58_address
                      or prior.get("amount_planck") != str(FUND_AMOUNT)):
            return fail("funding_intent_mismatch")

        if args.stage == "prepare":
            store({"status": "pending", "network": "testnet", "genesis": GENESIS,
                   "owner": owner.ss58_address, "delegate": delegate.ss58_address,
                   "amount_planck": str(FUND_AMOUNT), "max_funding_fee_planck": str(MAX_FUNDING_FEE),
                   "quoted_fee_planck": str(quoted_fee), "worst_case_fee_planck": str(bound),
                   "runtime_spec_version": spec_version})
            print("FINAL|delegate_funding=pending|amount_planck=1250000000000000000")
            return 0

        if spec_version != prior.get("runtime_spec_version"):
            return fail("runtime_changed_since_intent")
        extrinsic = substrate.create_signed_extrinsic(call=call, keypair=owner)
        tx_hash = "0x" + extrinsic.extrinsic_hash.hex()
        if args.stage == "sign":
            store({**prior, "status": "signed", "tx_hash": tx_hash,
                   "quoted_fee_planck": str(quoted_fee), "worst_case_fee_planck": str(bound)})
            print(f"FINAL|delegate_funding=signed|tx={tx_hash}")
            return 0
        if tx_hash != prior.get("tx_hash"):
            return fail("signed_transaction_changed")

        block_hash = submit_and_wait(substrate, extrinsic, tx_hash)
        if block_hash is None:
            return fail("finalization_unconfirmed")
        receipt = ExtrinsicReceipt(substrate=substrate, extrinsic_hash=tx_hash,
                                   block_hash=block_hash, finalized=True)
        if not receipt.is_success:
            return fail("finalized_transfer_not_confirmed")
        owner_after = free_balance(substrate, owner.ss58_address)
        delegate_after = free_balance(substrate, delegate.ss58_address)
        fee_paid = owner_before - owner_after - FUND_AMOUNT
        state = {**prior, "status": "funded", "tx_hash": tx_hash,
                 "block_number": substrate.get_block_number(block_hash),
                 "owner_fee_paid_planck": str(fee_paid), "delegate_free_planck": str(delegate_after)}
        if fee_paid < 0 or fee_paid > MAX_FUNDING_FEE or delegate_after != FUND_AMOUNT:
            state["status"] = "reconciliation_required"
        store(state)
        print(f"FINAL|delegate_funding={state['status']}|tx={tx_hash}|block={state['block_number']}")
        return 0 if state["status"] == "funded" else 1
    except Exception:
        return fail("verification_or_rpc_error")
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
