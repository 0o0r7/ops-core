import assert from "node:assert/strict";
import test from "node:test";
import { M49, v7Escrow, eligibleM49, pinnedM49ProofIdentity } from "../flopops/m49_policy.mjs";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { sdkDistDirectory } from "../flopops/sdk_dist.mjs";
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
test("proof hash binds the signed backend name absent from the registry projection", async () => {
  const directory = sdkDistDirectory(createRequire(new URL("../flopops/package.json", import.meta.url)).resolve);
  const { modelIdentityHash } = await import(pathToFileURL(resolve(directory, "miner-admission.js")).href);
  const registry = {
    requestedSlug: M49.model, registryModel: M49.model, registryVersion: "1",
    modelHash: Buffer.from(M49.modelHash, "hex"), precision: 2,
    decodePolicyHash: Buffer.alloc(32, 1), measuredRoot: Buffer.alloc(32, 2),
  };
  const expected = pinnedM49ProofIdentity(registry);
  assert.equal(expected.backendModelName, "Qwen/Qwen3-14B");
  assert.equal(registry.backendModelName, undefined);
  assert.notDeepEqual(modelIdentityHash(expected),
    modelIdentityHash({ ...expected, backendModelName: "different-backend" }));
});

test("funded v7 covers the full-payout refill threshold within the existing session cap", () => {
  assert.equal(v7Escrow(escrow) * 85n / 100n, 425_000_000_000_000_000n);
  assert.equal(v7Escrow(850_000_000_000_000_000n), 850_000_000_000_000_000n);
  assert.equal(v7Escrow(M49.maxEscrow), M49.maxEscrow);
  assert.throws(() => v7Escrow(0n));
  assert.throws(() => v7Escrow(M49.maxEscrow + 1n));
});
