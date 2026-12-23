import assert from "node:assert/strict";
import test from "node:test";
import {
  describeSdkSupport,
  MAX_TURNS_PER_CYCLE,
  MULTI_TURN_FLAG,
  multiTurnEnabled,
  planTurns,
} from "../flopops/multi_turn.mjs";

const ESCROW = 500_000_000_000_000_000n;

test("the flag is opt-in and never inferred", () => {
  assert.equal(multiTurnEnabled({}), false);
  assert.equal(multiTurnEnabled({ [MULTI_TURN_FLAG]: "" }), false);
  assert.equal(multiTurnEnabled({ [MULTI_TURN_FLAG]: "true" }), false);
  assert.equal(multiTurnEnabled({ [MULTI_TURN_FLAG]: "0" }), false);
  assert.equal(multiTurnEnabled({ [MULTI_TURN_FLAG]: "1" }), true);
  assert.equal(multiTurnEnabled(undefined), false);
});

test("with the flag off the plan keeps single-turn behavior", () => {
  assert.deepEqual(
    planTurns({ enabled: false, perTx: ESCROW, dailyRemaining: ESCROW * 8n,
      lifetimeRemaining: ESCROW * 18n, escrow: ESCROW }),
    { enabled: false, planned: 1, reason: "flag_off" },
  );
});

test("the plan is bounded by the remaining daily and lifetime budget", () => {
  const dailyLimited = planTurns({
    enabled: true, perTx: ESCROW, dailyRemaining: ESCROW * 2n,
    lifetimeRemaining: ESCROW * 18n, escrow: ESCROW,
  });
  assert.equal(dailyLimited.planned, 2);
  assert.equal(dailyLimited.reason, "budget_limited");

  const lifetimeLimited = planTurns({
    enabled: true, perTx: ESCROW, dailyRemaining: ESCROW * 8n,
    lifetimeRemaining: ESCROW, escrow: ESCROW,
  });
  assert.equal(lifetimeLimited.planned, 1);

  const capped = planTurns({
    enabled: true, perTx: ESCROW, dailyRemaining: ESCROW * 8n,
    lifetimeRemaining: ESCROW * 18n, escrow: ESCROW,
  });
  assert.equal(capped.planned, MAX_TURNS_PER_CYCLE);
  assert.equal(capped.reason, "max_turns");
});

test("an exhausted or inconsistent budget plans nothing", () => {
  assert.equal(planTurns({ enabled: true, perTx: ESCROW, dailyRemaining: 0n,
    lifetimeRemaining: ESCROW * 9n, escrow: ESCROW }).reason, "budget_exhausted");
  assert.equal(planTurns({ enabled: true, perTx: ESCROW / 2n, dailyRemaining: ESCROW * 8n,
    lifetimeRemaining: ESCROW * 9n, escrow: ESCROW }).reason, "per_tx_limit");
  assert.equal(planTurns({ enabled: true, perTx: ESCROW, dailyRemaining: undefined,
    lifetimeRemaining: ESCROW * 9n, escrow: ESCROW }).reason, "budget_unknown");
  assert.equal(planTurns({ enabled: true, perTx: ESCROW, dailyRemaining: ESCROW,
    lifetimeRemaining: ESCROW, escrow: 0n }).reason, "no_escrow");
});

test("SDK turn support is read from the installed source, never assumed", () => {
  const sdk = "const open = { ...accepted, agentKey: key.publicKey, escrow: options.maxFlop, maxTurns: 1 };";
  assert.deepEqual(describeSdkSupport(sdk), {
    inChannelTurns: 1, evidence: "direct-session.js maxTurns:1",
  });
  assert.equal(describeSdkSupport("no turn count here").inChannelTurns, null);
  assert.equal(describeSdkSupport(undefined).inChannelTurns, null);
  assert.equal(describeSdkSupport("").evidence, "sdk_source_unavailable");
});
