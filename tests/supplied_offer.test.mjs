import assert from "node:assert/strict";
import test from "node:test";
import { M49 } from "../flopops/m49_policy.mjs";
import { suppliedOfferResponse, isOfferListing } from "../flopops/supplied_offer.mjs";
test("supplied source selects only authorized nonce and strips unsigned annotations", () => {
  const row = { offer: { nonce: M49.nonce.toString() }, minerSignature: "untrusted", venue: "ignored" };
  const value = JSON.parse(suppliedOfferResponse(JSON.stringify({ data: [row, {offer:{nonce:"other"}}] })));
  assert.equal(value.data.length, 1);
  assert.deepEqual(Object.keys(value.data[0]), ["offer", "minerSignature"]);
  assert.throws(() => suppliedOfferResponse(JSON.stringify({ data:[row,row] })));
  assert.throws(() => suppliedOfferResponse('{"data":[]}'));
  assert.throws(() => suppliedOfferResponse('x'.repeat(65537)));
});
test("adapter intercepts only the official offer-list URL", () => {
  assert.equal(isOfferListing("https://mailbox.testnet.flop.network/api/session-offers?miner=x"), true);
  assert.equal(isOfferListing("https://m49.flopmesh.com/session/info-proof"), false);
  assert.equal(isOfferListing("https://other.test/api/session-offers"), false);
});
