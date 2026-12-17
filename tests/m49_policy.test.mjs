import assert from "node:assert/strict";
import test from "node:test";
import { M49, eligibleM49 } from "../flopops/m49_policy.mjs";
const nonce = 16478076379769810960n;
const escrow = 470_000_000_000_000_000n;
const offer = { nonce, miner: M49.miner, forward: false,
  minEscrow: escrow, maxDuration: 1200n, expiry: 1201n, precision: 2,
  modelHash: Buffer.from(M49.modelHash, "hex"), enclaveKey: Buffer.from(M49.enclaveKey, "hex") };
test("only exact authorized miner, nonce, identity and fresh terms qualify", () => {
  assert.equal(eligibleM49(offer, 1000n, nonce, escrow), true);
  for (const update of [{ nonce: 1n }, { expiry: 1200n }, { minEscrow: escrow+1n },
    { forward: true }, { precision: 1 }, { miner: "other" }, { maxDuration: 1199n },
    { enclaveKey: Buffer.alloc(32) }, { modelHash: Buffer.alloc(32) }]) {
    assert.equal(eligibleM49({ ...offer, ...update }, 1000n, nonce, escrow), false);
  }
  assert.equal(eligibleM49(offer, 1000n, nonce, 0n), false);
  assert.equal(eligibleM49({ ...offer, minEscrow: M49.maxEscrow }, 1000n, nonce, M49.maxEscrow + 1n), false);
});
