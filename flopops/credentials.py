"""Secret-backed wallet decryption helpers; never print decrypted material."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import struct
from pathlib import Path

from nacl.secret import SecretBox
from nacl.signing import SigningKey


def wallet_decrypt(keystore_path: str | Path) -> bytes:
    passphrase = os.environ.get("DID_PASSPHRASE")
    if not passphrase:
        raise ValueError("credentials_not_configured")
    data = json.loads(Path(keystore_path).read_text(encoding="utf-8"))
    encrypted = base64.b64decode(data["encoded"], validate=True)
    if len(encrypted) < 68:
        raise ValueError("wallet_keystore_invalid")
    salt = encrypted[:32]
    n, p, r = struct.unpack("<III", encrypted[32:44])
    if not (n and n & (n - 1) == 0 and n <= 131_072 and 1 <= p <= 16 and 1 <= r <= 16):
        raise ValueError("wallet_keystore_unsupported")
    key = hashlib.scrypt(
        passphrase.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=64,
        maxmem=256 * 1024 * 1024,
    )[:32]
    plaintext = SecretBox(key).decrypt(encrypted[44:])
    if len(plaintext) != 117:
        raise ValueError("wallet_keystore_invalid")
    seed = plaintext[16:48]
    public_key = plaintext[-32:]
    if bytes(SigningKey(seed).verify_key) != public_key or plaintext[48:80] != public_key:
        raise ValueError("wallet_keystore_invalid")
    return plaintext


def wallet_signing_seed(keystore_path: str | Path) -> bytes:
    return wallet_decrypt(keystore_path)[16:48]
