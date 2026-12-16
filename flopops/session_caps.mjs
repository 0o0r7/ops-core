export const PER_TX = 3_500_000_000_000_000_000n;
export const DAILY = 4_000_000_000_000_000_000n;
export const LIFETIME = 9_000_000_000_000_000_000n;

export function availableEscrow(limits) {
  return [PER_TX, limits.perTxLimit, limits.dailyRemaining, limits.lifetimeRemaining]
    .reduce((lowest, amount) => amount < lowest ? amount : lowest);
}

export function escrowWithinCaps(escrow, limits) {
  return escrow > 0n && escrow <= availableEscrow(limits);
}
