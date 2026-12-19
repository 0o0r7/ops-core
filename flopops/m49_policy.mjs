export const M49 = Object.freeze({
  miner: "5DegktgyqcFjEwYZSe9QxSc8rHSz26w9xe3K94yQRoGUmXKG",
  endpoint: "https://m49.flopmesh.com",
  model: "qwen/qwen3-14b",
  backendModelName: "Qwen/Qwen3-14B",
  maxEscrow: 900_000_000_000_000_000n,
  modelHash: "4f8fcb1427199f8eaeaab751b6df123366a5792d021a695223c2c78e9e2634ce",
  enclaveKey: "e07786645789bf13a061d0b40461befea38d73e9cea9f72b63734de1f4c8c44a",
});
export function pinnedM49ProofIdentity(registryIdentity) {
  return { ...registryIdentity, backendModelName: M49.backendModelName };
}
export function eligibleM49(offer, block, nonce, escrow) {
  const hex = bytes => Buffer.from(bytes).toString("hex");
  return offer.nonce === nonce && offer.miner === M49.miner && !offer.forward
    && escrow > 0n && escrow <= M49.maxEscrow && offer.minEscrow <= escrow && offer.maxDuration >= 1200n
    && offer.expiry > block + 200n && offer.precision === 2
    && hex(offer.modelHash) === M49.modelHash && hex(offer.enclaveKey) === M49.enclaveKey;
}

// Only the single v7 workflow can request this exception. All other callers
// retain the ordinary 50x ceiling and signed minimum escrow.
export const V7_TOP_UP = 2_300_000_000_000_000_000n;
export const V7_START_FREE = 957_509_731_116_889_575n;
export const V7_FEE_CEILING = 100n * 10n ** 18n;
export function v7Escrow(minimum) {
  if (minimum <= 0n || minimum > M49.maxEscrow) throw new Error("invalid_v7_escrow");
  // 85% of 0.50 FLOP reaches 0.425 on a full cooperative payout.
  return minimum < 500_000_000_000_000_000n ? 500_000_000_000_000_000n : minimum;
}

// Independent-miner eligibility: same structural terms as m49, but the miner and
// enclave keys come from the miner's own signed offer and are bound to the live
// endpoint by the session-info proof; only the model identity stays pinned.
export function eligibleIndependentOffer(offer, block, nonce, escrow, miner) {
  const hex = bytes => Buffer.from(bytes).toString("hex");
  return offer.nonce === nonce && offer.miner === miner && !offer.forward
    && escrow > 0n && escrow <= M49.maxEscrow && offer.minEscrow <= escrow && offer.maxDuration >= 1200n
    && offer.expiry > block + 200n && offer.precision === 2
    && hex(offer.modelHash) === M49.modelHash;
}
