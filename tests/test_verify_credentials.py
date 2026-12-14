"""Exercise credential checks with generated keys, never production material."""

import base64
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from nacl.secret import SecretBox
from nacl.signing import SigningKey


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "flopops"))
from verify_credentials import base58_encode, identity_did  # noqa: E402


class CredentialReadinessTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.env = dict(os.environ, DID_PASSPHRASE="synthetic-did-passphrase")

        generated = subprocess.run(
            ["openssl", "genpkey", "-algorithm", "ed25519"],
            capture_output=True, check=True,
        ).stdout
        self.pem = self.directory / "identity.pem"
        subprocess.run(
            ["openssl", "pkey", "-aes-256-cbc", "-passout", "env:DID_PASSPHRASE",
             "-out", str(self.pem)],
            input=generated, env=self.env, capture_output=True, check=True,
        )
        self.document = self.directory / "did.json"
        original_env = os.environ.copy()
        os.environ["DID_PASSPHRASE"] = self.env["DID_PASSPHRASE"]
        try:
            did = identity_did(self.pem)
        finally:
            os.environ.clear()
            os.environ.update(original_env)
        self.document.write_text(json.dumps({"id": did}), encoding="utf-8")

        signing = SigningKey.generate()
        public_key = bytes(signing.verify_key)
        payload = b"\x2a" + public_key
        checksum = hashlib.blake2b(b"SS58PRE" + payload, digest_size=64).digest()[:2]
        address = base58_encode(payload + checksum)
        plaintext = b"h" * 16 + bytes(signing) + public_key + b"d" * 5 + public_key
        salt = b"s" * 32
        key = hashlib.scrypt(self.env["DID_PASSPHRASE"].encode(), salt=salt,
                             n=1024, p=1, r=8, dklen=64)[:32]
        encrypted = salt + struct.pack("<III", 1024, 1, 8) + SecretBox(key).encrypt(plaintext)
        self.keystore = self.directory / "keystore.json"
        self.keystore.write_text(json.dumps({"address": address,
                                             "encoded": base64.b64encode(encrypted).decode()}),
                                 encoding="utf-8")

    def verify(self, env=None):
        return subprocess.run(
            [sys.executable, str(ROOT / "flopops/verify_credentials.py"),
             "--identity-pem", str(self.pem), "--wallet-keystore", str(self.keystore),
             "--did-document", str(self.document)],
            env=env or self.env, capture_output=True, text=True,
        )

    def test_matching_credentials_pass(self):
        result = self.verify()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("verification passed", result.stdout)

    def test_wrong_passphrase_fails_without_leaking_input(self):
        env = dict(self.env, DID_PASSPHRASE="deliberately-wrong-secret")
        result = self.verify(env)
        self.assertEqual(result.returncode, 1)
        self.assertIn("verification failed", result.stderr)
        self.assertNotIn(env["DID_PASSPHRASE"], result.stderr)

    def test_mismatched_public_did_fails(self):
        self.document.write_text('{"id":"did:key:zwrong"}', encoding="utf-8")
        result = self.verify()
        self.assertEqual(result.returncode, 1)


if __name__ == "__main__":
    unittest.main()
