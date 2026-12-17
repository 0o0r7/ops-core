import assert from "node:assert/strict";
import test from "node:test";
import { M49 } from "../flopops/m49_policy.mjs";
import { suppliedOfferResponse, isOfferListing } from "../flopops/supplied_offer.mjs";
test("supplied source requires one decimal-string nonce and strips unsigned annotations", () => {
  const row = { offer: { nonce: "16478076379769810960" }, minerSignature: "untrusted", venue: "ignored" };
  const value = JSON.parse(suppliedOfferResponse(JSON.stringify({ data: [row] })));
  assert.equal(value.data.length, 1);
  assert.deepEqual(Object.keys(value.data[0]), ["offer", "minerSignature"]);
  assert.throws(() => suppliedOfferResponse(JSON.stringify({ data:[row,row] })));
  assert.throws(() => suppliedOfferResponse('{"data":[]}'));
  assert.throws(() => suppliedOfferResponse(JSON.stringify({ data:[{offer:{nonce:16478076379769810960}}] })));
  assert.throws(() => suppliedOfferResponse('x'.repeat(65537)));
});
test("adapter intercepts only the official offer-list URL", () => {
  assert.equal(isOfferListing("https://mailbox.testnet.flop.network/api/session-offers?miner=x"), true);
  assert.equal(isOfferListing("https://m49.flopmesh.com/session/info-proof"), false);
  assert.equal(isOfferListing("https://other.test/api/session-offers"), false);
});

test("finalized chain check rejects stale signed terms before offering them", async () => {
  const { finalizedSuppliedOffer } = await import("../flopops/supplied_offer.mjs");
  const signed = { offer: { nonce: 16478076379769810960n, miner: M49.miner, forward: false,
    minEscrow: 470_000_000_000_000_000n, maxDuration: 3600n, expiry: 1200n, precision: 2,
    modelHash: Buffer.from(M49.modelHash, "hex"), enclaveKey: Buffer.from(M49.enclaveKey, "hex") } };
  const api = { rpc: { chain: {
    getFinalizedHead: async () => ({ toString: () => "finalized" }),
    getHeader: async () => ({ number: { toString: () => "1000" } }),
  } }, at: async () => ({}) };
  await assert.rejects(finalizedSuppliedOffer(api, signed, M49.miner, 470_000_000_000_000_000n),
    /supplied_offer_terms_or_expiry_invalid/);
});
