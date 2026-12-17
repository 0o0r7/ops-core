import assert from "node:assert/strict";
import test from "node:test";
import { M49, eligibleM49 } from "../flopops/m49_policy.mjs";
const offer = { nonce: M49.nonce, miner: M49.miner, forward: false,
  minEscrow: M49.escrow, maxDuration: 1200n, expiry: 1201n, precision: 2,
  modelHash: Buffer.from(M49.modelHash, "hex"), enclaveKey: Buffer.from(M49.enclaveKey, "hex") };
test("only exact authorized miner, nonce, identity and fresh terms qualify", () => {
  assert.equal(eligibleM49(offer, 1000n), true);
  for (const update of [{ nonce: 1n }, { expiry: 1200n }, { minEscrow: M49.escrow+1n },
    { forward: true }, { precision: 1 }, { miner: "other" }, { maxDuration: 1199n },
    { enclaveKey: Buffer.alloc(32) }, { modelHash: Buffer.alloc(32) }]) {
    assert.equal(eligibleM49({ ...offer, ...update }, 1000n), false);
  }
});
