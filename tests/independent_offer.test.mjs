import test from "node:test";
import assert from "node:assert/strict";
import { eligibleIndependentOffer } from "../flopops/m49_policy.mjs";

const MINER = "5H6PoCb3KF9wv57H4jge1BbpyPzXYS9F7jkfehJUGyrxwqBm";
const OTHER = "5DegktgyqcFjEwYZSe9QxSc8rHSz26w9xe3K94yQRoGUmXKG";
const MODEL = Buffer.from(
  "4f8fcb1427199f8eaeaab751b6df123366a5792d021a695223c2c78e9e2634ce", "hex");
const WRONG_MODEL = Buffer.from("11".repeat(32), "hex");
const ENCLAVE = Buffer.from("de".repeat(32), "hex");

function offer(overrides = {}) {
  return {
    nonce: "12345", miner: MINER, forward: false,
    minEscrow: 460_000_000_000_000_000n, maxDuration: 1800n, expiry: 2000n,
    precision: 2, modelHash: MODEL, enclaveKey: ENCLAVE, ...overrides,
  };
}

test("independent offer with own miner and pinned model is eligible", () => {
  assert.equal(eligibleIndependentOffer(offer(), 1500n, 12345n, 500_000_000_000_000_000n, MINER), true);
});

test("a different miner address is rejected", () => {
  assert.equal(eligibleIndependentOffer(offer(), 1500n, 12345n, 500_000_000_000_000_000n, OTHER), false);
});

test("foreign model hash is rejected", () => {
  assert.equal(eligibleIndependentOffer(offer({ modelHash: WRONG_MODEL }),
    1500n, 12345n, 500_000_000_000_000_000n, MINER), false);
});

test("short expiry margin is rejected", () => {
  assert.equal(eligibleIndependentOffer(offer({ expiry: 1700n }),
    1500n, 12345n, 500_000_000_000_000_000n, MINER), false);
});

test("escrow above the registered cap is rejected", () => {
  assert.equal(eligibleIndependentOffer(offer(),
    1500n, 12345n, 900_000_000_000_000_001n, MINER), false);
});

test("escrow below the signed minimum is rejected", () => {
  assert.equal(eligibleIndependentOffer(offer({ minEscrow: 600_000_000_000_000_000n }),
    1500n, 12345n, 500_000_000_000_000_000n, MINER), false);
});

test("forwarded offers are rejected", () => {
  assert.equal(eligibleIndependentOffer(offer({ forward: true }),
    1500n, 12345n, 500_000_000_000_000_000n, MINER), false);
});
