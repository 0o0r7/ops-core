import assert from "node:assert/strict";
import test from "node:test";
import { availableEscrow, DAILY, escrowWithinCaps, LIFETIME, PER_TX } from "../flopops/session_caps.mjs";

test("planck caps allow 3.5 FLOP within a 4 FLOP daily session", () => {
  const limits = {
    perTxLimit: PER_TX,
    dailyRemaining: DAILY,
    lifetimeRemaining: LIFETIME,
  };
  assert.equal(escrowWithinCaps(PER_TX, limits), true);
  assert.equal(availableEscrow(limits), PER_TX);
  assert.equal(escrowWithinCaps(PER_TX + 1n, limits), false);
  assert.equal(escrowWithinCaps(0n, limits), false);
  assert.equal(escrowWithinCaps(PER_TX, { ...limits, dailyRemaining: PER_TX - 1n }), false);
  assert.equal(escrowWithinCaps(PER_TX, { ...limits, lifetimeRemaining: PER_TX - 1n }), false);
  assert.equal(escrowWithinCaps(PER_TX, { ...limits, perTxLimit: PER_TX - 1n }), false);
  assert.equal(availableEscrow({ ...limits, dailyRemaining: 500_000_000_000_000_000n }),
    500_000_000_000_000_000n);
  assert.equal(escrowWithinCaps(500_000_000_000_000_000n,
    { ...limits, dailyRemaining: 500_000_000_000_000_000n }), true);
  assert.equal(DAILY, 4_000_000_000_000_000_000n);
  assert.equal(LIFETIME, 9_000_000_000_000_000_000n);
});
