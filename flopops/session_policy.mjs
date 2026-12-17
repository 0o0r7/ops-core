import { LIFETIME, PER_TX, DAILY, availableEscrow } from "./session_caps.mjs";

const LEGACY = 900_000_000_000_000_000n;
const GENESIS = "0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800";

export function registeredPolicy(original, migration, migrationStarted = false) {
  if (original.genesis !== GENESIS || original.status !== "registered"
      || original.scope !== "ComputeChannel" || original.lifetime_flop !== "9"
      || original.per_tx_flop !== "0.9" || original.daily_flop !== "0.9"
      || !original.owner || !original.delegate) throw new Error("session_policy_mismatch");
  if (!migration) {
    if (migrationStarted) throw new Error("migration_reconciliation_required");
    return { registration: original, perTx: LEGACY, daily: LEGACY,
      sessionCap: LIFETIME, carried: 0n, maxFlop: "0.9" };
  }
  if (migration.owner !== original.owner || migration.delegate !== original.delegate
      || migration.genesis !== GENESIS || migration.status !== "registered"
      || migration.scope !== "ComputeChannel" || migration.per_tx_flop !== "3.5"
      || migration.daily_flop !== "4" || migration.lifetime_ceiling_planck !== LIFETIME.toString()
      || !/^\d+$/.test(migration.carried_spent_planck)
      || !/^\d+$/.test(migration.session_cap_planck)) throw new Error("session_policy_mismatch");
  const carried = BigInt(migration.carried_spent_planck);
  const sessionCap = BigInt(migration.session_cap_planck);
  if (sessionCap <= 0n || carried + sessionCap !== LIFETIME) throw new Error("session_policy_mismatch");
  return { registration: migration, perTx: PER_TX, daily: DAILY,
    sessionCap, carried, maxFlop: "3.5" };
}

export function sessionMatchesPolicy(session, policy) {
  return session?.active === true && session.perTxLimit === policy.perTx
    && session.dailyCap === policy.daily && session.spendingCap === policy.sessionCap;
}

export function policyBudget(limits, policy) {
  const available = availableEscrow(limits);
  return available < policy.perTx ? available : policy.perTx;
}
