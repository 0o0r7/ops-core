import assert from "node:assert/strict";
import test from "node:test";
import { registeredPolicy, sessionMatchesPolicy, policyBudget } from "../flopops/session_policy.mjs";
const F = 10n ** 18n;
const original = { owner: "owner", delegate: "delegate", status: "registered",
  genesis: "0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800",
  scope: "ComputeChannel", per_tx_flop: "0.9", daily_flop: "0.9", lifetime_flop: "9" };

test("unmigrated session permits 0.47 FLOP while retaining 0.9 caps", () => {
  const policy = registeredPolicy(original, null);
  const session = { active: true, perTxLimit: 9n*F/10n, dailyCap: 9n*F/10n, spendingCap: 9n*F };
  assert.equal(sessionMatchesPolicy(session, policy), true);
  const budget = policyBudget({ perTxLimit: session.perTxLimit, dailyRemaining: 9n*F/10n,
    lifetimeRemaining: 9n*F }, policy);
  assert.equal(budget, 9n*F/10n);
  assert.ok(47n*F/100n <= budget);
  assert.ok(9n*F/10n + 1n > budget);
  assert.equal(sessionMatchesPolicy({ ...session, perTxLimit: 35n*F/10n }, policy), false);
});

test("remaining daily allowance further restricts legacy escrow", () => {
  const policy = registeredPolicy(original, null);
  assert.equal(policyBudget({ perTxLimit: F, dailyRemaining: F/10n,
    lifetimeRemaining: 9n*F }, policy), F/10n);
});

test("pending or malformed migration cannot silently fall back", () => {
  assert.throws(() => registeredPolicy(original, null, true));
  assert.throws(() => registeredPolicy(original, {}));
});

test("migrated session retains carried lifetime consumption", () => {
  const migration = { ...original, per_tx_flop: "3.5", daily_flop: "4",
    carried_spent_planck: (2n*F).toString(), session_cap_planck: (7n*F).toString(),
    lifetime_ceiling_planck: (9n*F).toString() };
  const policy = registeredPolicy(original, migration, true);
  assert.equal(sessionMatchesPolicy({ active: true, perTxLimit: 35n*F/10n,
    dailyCap: 4n*F, spendingCap: 7n*F }, policy), true);
  assert.throws(() => registeredPolicy(original, { ...migration, session_cap_planck: (9n*F).toString() }));
});
