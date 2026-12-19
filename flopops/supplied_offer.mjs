// Public input data is not trusted until the pinned SDK validates its signed fields.
export function suppliedOfferResponse(text) {
  if (typeof text !== "string" || Buffer.byteLength(text) > 65536) throw new Error("supplied_offer_invalid");
  const value = JSON.parse(text);
  if (!Array.isArray(value.data) || value.data.length > 100) throw new Error("supplied_offer_invalid");
  const rows = value.data;
  if (rows.length !== 1 || typeof rows[0]?.offer?.nonce !== "string"
      || !/^[0-9]+$/.test(rows[0].offer.nonce))
    throw new Error("supplied_offer_nonce_missing_or_duplicate");
  // Do not expose mailbox annotations to downstream consumers or evidence output.
  return JSON.stringify({ data: [{ offer: rows[0].offer, minerSignature: rows[0].minerSignature }] });
}

export function isOfferListing(input) {
  const url = new URL(typeof input === "string" || input instanceof URL ? input : input.url);
  return url.origin === "https://mailbox.testnet.flop.network" && url.pathname === "/api/session-offers";
}

export async function verifySuppliedOffline(text) {
  const { createRequire } = await import("node:module");
  const { resolve } = await import("node:path");
  const { pathToFileURL } = await import("node:url");
  const { sdkDistDirectory } = await import("./sdk_dist.mjs");
  const directory = sdkDistDirectory(createRequire(import.meta.url).resolve);
  const internal = path => import(pathToFileURL(resolve(directory, path)).href);
  const [{ offerFromRow }, { sessionOfferMessage }, crypto, { decodeAddress }] = await Promise.all([
    internal("compute-channel/offer-row.js"), internal("compute-channel/offers.js"),
    internal("compute-channel/crypto.js"), import("@polkadot/util-crypto"),
  ]);
  await crypto.ready();
  const row = JSON.parse(suppliedOfferResponse(text)).data[0];
  const signed = offerFromRow(row);
  const genesis = Buffer.from("918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800", "hex");
  // The signature must be produced by the offer's own claimed miner; m49 callers
  // additionally re-pin the miner via eligibleM49 at the finalized-chain check.
  if (!crypto.verify(decodeAddress(row.offer.miner), sessionOfferMessage(genesis, signed.offer), signed.minerSignature)) {
    throw new Error("supplied_offer_signature_invalid");
  }
  return signed;
}

/** Read the supplied signed row at one finalized chain head, without an indexer. */
export async function finalizedSuppliedOffer(api, signed, miner, budget, eligible) {
  const { eligibleM49 } = await import("./m49_policy.mjs");
  const accept = eligible ?? eligibleM49;
  const head = await api.rpc.chain.getFinalizedHead();
  const [at, header] = await Promise.all([api.at(head), api.rpc.chain.getHeader(head)]);
  const block = BigInt(header.number.toString());
  if (!accept(signed.offer, block, signed.offer.nonce, budget)) {
    throw new Error("supplied_offer_terms_or_expiry_invalid");
  }
  const { createRequire } = await import("node:module");
  const { resolve } = await import("node:path");
  const { pathToFileURL } = await import("node:url");
  const { sdkDistDirectory } = await import("./sdk_dist.mjs");
  const directory = sdkDistDirectory(createRequire(import.meta.url).resolve);
  const { newSessionOfferFeeProfile } = await import(pathToFileURL(resolve(directory, "compute-channel/offers.js")).href);
  const feeProfile = await newSessionOfferFeeProfile(at);
  const maxTurns = Number(at.consts.computeChannel.maxSettlementTurns.toString());
  if (signed.offer.feeProfile !== feeProfile || signed.offer.maxTurns < 1
      || signed.offer.maxTurns > maxTurns) throw new Error("supplied_offer_runtime_terms_invalid");
  const used = await at.query.computeChannel.usedOfferNonces(miner, signed.offer.nonce);
  if (used?.isSome === true) throw new Error("supplied_offer_nonce_used");
  if (used?.isSome !== false) throw new Error("supplied_offer_nonce_unknown");
  return { offers: [signed], finalizedBlock: block, finalizedHash: head.toString() };
}
