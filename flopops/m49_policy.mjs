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
