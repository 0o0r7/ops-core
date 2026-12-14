"""Offline readiness check for secret-backed main DID credentials.

The command reports only whether the public DID and wallet address match the
supplied credentials. It never prints private key material or API responses.
"""

import argparse
import base64
import hashlib
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

from nacl.secret import SecretBox
from nacl.signing import SigningKey


ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
ED25519_SPKI_PREFIX = bytes.fromhex("302a300506032b6570032100")


def base58_encode(data: bytes) -> str:
    number = int.from_bytes(data, "big")
    encoded = ""
    while number:
        number, digit = divmod(number, 58)
        encoded = ALPHABET[digit] + encoded
    return "1" * (len(data) - len(data.lstrip(b"\x00"))) + encoded


def identity_did(pem: Path) -> str:
    result = subprocess.run(
        ["openssl", "pkey", "-in", str(pem), "-passin", "env:DID_PASSPHRASE",
         "-pubout", "-outform", "DER"],
        capture_output=True,
        check=False,
    )
    if result.returncode or not result.stdout.startswith(ED25519_SPKI_PREFIX):
        raise ValueError("identity PEM could not be verified")
    public_key = result.stdout[len(ED25519_SPKI_PREFIX):]
    if len(public_key) != 32:
        raise ValueError("identity PEM has an unexpected public key")
    return "did:key:z" + base58_encode(b"\xed\x01" + public_key)


def wallet_address(keystore: Path) -> tuple[str, str]:
    data = json.loads(keystore.read_text(encoding="utf-8"))
    encrypted = base64.b64decode(data["encoded"], validate=True)
    if len(encrypted) < 68:
        raise ValueError("wallet keystore is incomplete")
    salt = encrypted[:32]
    n, p, r = struct.unpack("<III", encrypted[32:44])
    if not (n and n & (n - 1) == 0 and n <= 131072 and 1 <= p <= 16 and 1 <= r <= 16):
        raise ValueError("wallet keystore has unsupported scrypt parameters")
    passphrase = os.environ["DID_PASSPHRASE"]
    key = hashlib.scrypt(
        passphrase.encode(), salt=salt, n=n, r=r, p=p, dklen=64,
        maxmem=256 * 1024 * 1024,
    )[:32]
    plaintext = SecretBox(key).decrypt(encrypted[44:])
    if len(plaintext) != 117:
        raise ValueError("wallet keystore has an unexpected key layout")
    seed, public_key = plaintext[16:48], plaintext[-32:]
    if bytes(SigningKey(seed).verify_key) != public_key:
        raise ValueError("wallet keystore public key does not match its seed")
    payload = b"\x2a" + public_key  # SS58 prefix 42.
    checksum = hashlib.blake2b(b"SS58PRE" + payload, digest_size=64).digest()[:2]
    return base58_encode(payload + checksum), data["address"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity-pem", type=Path, required=True)
    parser.add_argument("--wallet-keystore", type=Path, required=True)
    parser.add_argument("--did-document", type=Path, default=Path("identity/did.json"))
    args = parser.parse_args()
    if not os.environ.get("DID_PASSPHRASE"):
        print("Credential verification failed: DID_PASSPHRASE is absent", file=sys.stderr)
        return 1
    try:
        expected_did = json.loads(args.did_document.read_text(encoding="utf-8"))["id"]
        did = identity_did(args.identity_pem)
        address, declared = wallet_address(args.wallet_keystore)
        if did != expected_did or address != declared:
            raise ValueError("public identifiers do not match")
    except Exception:
        # Decryption libraries can include input details in exceptions. Keep CI
        # logs intentionally generic, including on malformed secret input.
        print("Credential verification failed: check the three configured secrets", file=sys.stderr)
        return 1
    print("Credential verification passed: public DID and wallet address match")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
