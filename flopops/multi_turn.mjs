/*
 * Multi-turn compute plan (T2), behind the documented flag FLOP_MULTI_TURN=1.
 *
 * SDK 0.17.1 `runDirectSession` opens a signed-offer channel with `maxTurns: 1`
 * and settles after a single chat turn, so an in-channel second turn needs an
 * SDK change we do not vendor. What this module can do today, and does, is:
 *   - plan how many sequential settled single-turn sessions the registered
 *     spend policy allows inside one claim cycle (bounded by per-tx, daily and
 *     lifetime budgets), and
 *   - describe the installed SDK's turn support from its own source text, so a
 *     caller never claims multi-turn compute it cannot deliver.
 *
 * The plan is reported only; the live sequential loop stays operator-gated and
 * is not enabled by this module.
 */
export const MULTI_TURN_FLAG = "FLOP_MULTI_TURN";
export const MAX_TURNS_PER_CYCLE = 3;

function big(value) {
  if (typeof value === "bigint") return value;
  if (typeof value === "number" && Number.isSafeInteger(value)) return BigInt(value);
  if (typeof value === "string" && /^-?\d+$/.test(value)) return BigInt(value);
  return null;
}

/** The flag is opt-in: absent, empty or any other value keeps single-turn behavior. */
export function multiTurnEnabled(env = process.env) {
  return env?.[MULTI_TURN_FLAG] === "1";
}

/** How many settled single-turn sessions the remaining policy budget allows. */
export function planTurns({
  enabled, perTx, dailyRemaining, lifetimeRemaining, escrow,
  maxTurns = MAX_TURNS_PER_CYCLE,
}) {
  if (!enabled) return { enabled: false, planned: 1, reason: "flag_off" };
  const escrowValue = big(escrow);
  const daily = big(dailyRemaining);
  const lifetime = big(lifetimeRemaining);
  const perTxValue = big(perTx);
  if (escrowValue === null || escrowValue <= 0n) {
    return { enabled: true, planned: 0, reason: "no_escrow" };
  }
  if (perTxValue !== null && perTxValue < escrowValue) {
    return { enabled: true, planned: 0, reason: "per_tx_limit" };
  }
  if (daily === null || lifetime === null) {
    return { enabled: true, planned: 0, reason: "budget_unknown" };
  }
  const affordable = daily / escrowValue < lifetime / escrowValue
    ? daily / escrowValue : lifetime / escrowValue;
  const ceiling = BigInt(maxTurns > 0 ? maxTurns : 0);
  const planned = Number(affordable < ceiling ? affordable : ceiling);
  if (planned <= 0) return { enabled: true, planned: 0, reason: "budget_exhausted" };
  return {
    enabled: true,
    planned,
    reason: planned < Number(ceiling) ? "budget_limited" : "max_turns",
  };
}

/** Describe the installed SDK's per-channel turn support from its source text. */
export function describeSdkSupport(source) {
  if (typeof source !== "string" || source.length === 0) {
    return { inChannelTurns: null, evidence: "sdk_source_unavailable" };
  }
  const match = source.match(/maxTurns:\s*(\d+)/);
  if (!match) return { inChannelTurns: null, evidence: "sdk_max_turns_not_found" };
  return { inChannelTurns: Number(match[1]), evidence: `direct-session.js maxTurns:${match[1]}` };
}
