"""Register one tightly capped ComputeChannel session key on FLOP Testnet.

The delegate seed is supplied only through SESSION_KEY_SEED_HEX. The main
wallet signs one create_session call in the legacy registration path. Explicit
--migrate mode uses the separate finalized-counter migration state machine;
uncertain outcomes stop without replay or replacement budget resets.
"""

import argparse
import json
import os
from pathlib import Path

from substrateinterface import Keypair, KeypairType, SubstrateInterface

try:
    from .credentials import wallet_decrypt
except ImportError:  # Running this module directly from its file path.
    from credentials import wallet_decrypt

RPC = "https://testnet.flop.network/"
TESTNET_GENESIS = "0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800"
FLOP = 10**18
PER_TX_LIMIT = 9 * 10**17       # 0.9 FLOP
DAILY_CAP = 9 * 10**17          # 0.9 FLOP per 86,400-block budget window
LIFETIME_CAP = 9 * FLOP         # 9 FLOP across the full session
DURATION_BLOCKS = 864_000       # Yellowpaper R6.2 maximum (~10 days at target cadence)
ALLOWED_PALLETS = [list(b"ComputeChannel")]
DEFAULT_STATE = Path("state/session-registration.json")


def fail(code: str) -> int:
    print(f"FINAL|registration=failed|reason={code}")
    return 1


def store_state(path: Path, state: dict) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temp.replace(path)


def runtime_constant(substrate: SubstrateInterface, name: str) -> int:
    value = substrate.get_metadata_constant("FlopSessionKeys", name)["value"]
    encoded = value.encode("latin-1") if isinstance(value, str) else bytes(value)
    return int.from_bytes(encoded, "little")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "sign", "submit"))
    parser.add_argument("--wallet-keystore", type=Path, required=True)
    parser.add_argument("--state-file", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--migrate", action="store_true", help="Migrate the existing policy using immutable evidence")
    args = parser.parse_args()

    seed_hex = os.environ.get("SESSION_KEY_SEED_HEX", "")
    if len(seed_hex) != 64 or any(c not in "0123456789abcdefABCDEF" for c in seed_hex):
        return fail("session_key_not_configured")
    if not os.environ.get("DID_PASSPHRASE"):
        return fail("credentials_not_configured")

    substrate = None
    try:
        keystore = json.loads(args.wallet_keystore.read_text(encoding="utf-8"))
        # wallet_decrypt reads only the passphrase from the environment and
        # returns the encrypted keystore's PKCS#8 payload in memory.
        os.environ["WALLET_PASSPHRASE"] = os.environ["DID_PASSPHRASE"]
        wallet_plaintext = wallet_decrypt(args.wallet_keystore)
        owner_seed = wallet_plaintext[16:48]
        owner = Keypair.create_from_seed(
            owner_seed, crypto_type=KeypairType.ED25519, ss58_format=42
        )
        delegate = Keypair.create_from_seed(
            bytes.fromhex(seed_hex), crypto_type=KeypairType.ED25519, ss58_format=42
        )
        if owner.ss58_address != keystore.get("address"):
            return fail("wallet_address_mismatch")
        if owner.ss58_address == delegate.ss58_address:
            return fail("delegate_must_be_distinct")

        substrate = SubstrateInterface(
            url=RPC, ss58_format=42, type_registry_preset="polkadot"
        )
        substrate.init_runtime()
        if substrate.chain != "FLOP Testnet" or substrate.get_block_hash(0) != TESTNET_GENESIS:
            return fail("network_identity_mismatch")
        if substrate.runtime_version is None or substrate.get_metadata_call_function(
            "FlopSessionKeys", "create_session"
        ) is None:
            return fail("session_api_unavailable")
        if runtime_constant(substrate, "MaxSessionDuration") < DURATION_BLOCKS:
            return fail("runtime_duration_limit_changed")
        if runtime_constant(substrate, "MaxAllowedPallets") < len(ALLOWED_PALLETS):
            return fail("runtime_pallet_allowlist_unavailable")

        if args.migrate:
            try:
                from .session_migration import migrate
            except ImportError:
                from session_migration import migrate
            status = migrate(substrate, owner, delegate.ss58_address, args.stage)
            print(f"FINAL|migration={status}|network=testnet")
            return 0

        existing = substrate.query(
            "FlopSessionKeys", "DelegateSessions", [delegate.ss58_address]
        ).value
        prior = json.loads(args.state_file.read_text(encoding="utf-8")) if args.state_file.exists() else None
        if prior and (
            prior.get("owner") != owner.ss58_address
            or prior.get("delegate") != delegate.ss58_address
        ):
            return fail("registration_state_identity_mismatch")
        if existing:
            if prior and prior.get("status") == "registered":
                print(
                    "FINAL|registration=already_registered|network=testnet|"
                    f"delegate={delegate.ss58_address}|tx={prior.get('tx_hash', 'not_recorded')}"
                )
                return 0
            state = {
                **(prior or {}),
                "status": "registered",
                "network": "testnet",
                "owner": owner.ss58_address,
                "delegate": delegate.ss58_address,
                "scope": "ComputeChannel",
                "per_tx_flop": "0.9",
                "daily_flop": "0.9",
                "lifetime_flop": "9",
                "duration_blocks": DURATION_BLOCKS,
                "observed_existing_session": True,
            }
            if prior and prior.get("submitted_extrinsic_hash"):
                state["tx_hash"] = prior["submitted_extrinsic_hash"]
            store_state(args.state_file, state)
            print(
                "FINAL|registration=already_registered|network=testnet|"
                f"delegate={delegate.ss58_address}|active_sessions={len(existing)}"
            )
            return 0

        if prior:
            if prior.get("status") == "registered":
                return fail("registered_state_not_confirmed_on_chain")
            if prior.get("status") != "pending":
                return fail("registration_state_invalid")
            if prior.get("submitted_extrinsic_hash") and args.stage != "submit":
                return fail("pending_submission_requires_reconciliation")

        state = prior or {
            "status": "pending",
            "network": "testnet",
            "genesis": TESTNET_GENESIS,
            "owner": owner.ss58_address,
            "delegate": delegate.ss58_address,
            "scope": "ComputeChannel",
            "per_tx_flop": "0.9",
            "daily_flop": "0.9",
            "lifetime_flop": "9",
            "duration_blocks": DURATION_BLOCKS,
        }
        if args.stage == "prepare":
            store_state(args.state_file, state)
            print(
                "FINAL|registration=pending|network=testnet|"
                f"delegate={delegate.ss58_address}|scope=ComputeChannel"
            )
            return 0

        call = substrate.compose_call(
            call_module="FlopSessionKeys",
            call_function="create_session",
            call_params={
                "delegate": delegate.ss58_address,
                "spending_cap": LIFETIME_CAP,
                "per_tx_limit": PER_TX_LIMIT,
                "daily_cap": DAILY_CAP,
                "duration_blocks": DURATION_BLOCKS,
                "allowed_pallets": ALLOWED_PALLETS,
            },
        )
        extrinsic = substrate.create_signed_extrinsic(call=call, keypair=owner)
        extrinsic_hash = "0x" + extrinsic.extrinsic_hash.hex()
        if args.stage == "sign":
            if not prior:
                return fail("pending_intent_not_committed")
            state["submitted_extrinsic_hash"] = extrinsic_hash
            store_state(args.state_file, state)
            print(f"FINAL|registration=signed|network=testnet|tx={extrinsic_hash}")
            return 0
        if args.stage == "submit":
            if not prior or prior.get("submitted_extrinsic_hash") != extrinsic_hash:
                return fail("signed_submission_mismatch")
        else:
            return 0
        receipt = substrate.submit_extrinsic(
            extrinsic, wait_for_inclusion=True, wait_for_finalization=True
        )
        if not receipt.is_success:
            return fail("transaction_rejected")
        confirmed = substrate.query(
            "FlopSessionKeys", "DelegateSessions", [delegate.ss58_address]
        ).value
        if not confirmed:
            return fail("finalized_state_not_confirmed")
        block_number = substrate.get_block_number(receipt.block_hash)
        state.update(
            status="registered",
            tx_hash=receipt.extrinsic_hash,
            block_number=block_number,
            observed_existing_session=False,
        )
        store_state(args.state_file, state)
        print(
            "FINAL|registration=registered|network=testnet|"
            f"owner={owner.ss58_address}|delegate={delegate.ss58_address}|"
            f"block={block_number}|tx={receipt.extrinsic_hash}|"
            "scope=ComputeChannel|per_tx_flop=0.9|daily_flop=0.9|"
            "lifetime_flop=9|duration_blocks=864000"
        )
        return 0
    except Exception:
        # Do not let crypto, RPC, or server exceptions echo secret-bearing
        # request data into GitHub Actions logs.
        return fail("verification_or_rpc_error")
    finally:
        os.environ.pop("SESSION_KEY_SEED_HEX", None)
        os.environ.pop("WALLET_PASSPHRASE", None)
        if substrate is not None:
            try:
                substrate.close()
            except Exception:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
