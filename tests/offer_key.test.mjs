import test from "node:test";
import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import { adaptPinnedSource, deriveChannelSeed, offerRuntime, restoreChannelKey } from "../flopops/offer_key.mjs";
import { M49 } from "../flopops/m49_policy.mjs";
import { verify } from "../flopops/node_modules/@flop-labs/sdk/dist/compute-channel/crypto.js";
import { channelIdV1 } from "../flopops/node_modules/@flop-labs/sdk/dist/compute-channel/transcript.js";
import { decodeAddress } from "../flopops/node_modules/@polkadot/util-crypto/index.js";

test("reject SDK drift and invalid key context", () => {
  assert.throws(() => adaptPinnedSource("const seed = randomAsU8a(32);"), /unreviewed/);
  assert.throws(() => deriveChannelSeed(randomBytes(31), randomBytes(32), randomBytes(32)));
});

test("real offer acceptance key can be reconstructed before broadcast", async () => {
  const { runDirectSession } = await offerRuntime();
  const root = randomBytes(32), genesis = randomBytes(32);
  const owner = "5CvpfskrK48MtfqmH1NQnXHfGWTRBM8Vwo4YzCkQwvKuEbfq";
  const nonce = 9007199254740993n;
  const id = channelIdV1(genesis, decodeAddress(owner), decodeAddress(M49.miner), nonce);
  const identity = { modelHash: Buffer.from(M49.modelHash, "hex"), precision: 2,
    measuredRoot: randomBytes(32), decodePolicyHash: randomBytes(32) };
  const offer = { miner: M49.miner, modelHash: identity.modelHash, precision: 2,
    enclaveKey: randomBytes(32), minEscrow: 500000000000000000n, nonce,
    maxTurns: 1, maxDuration: 3600n, reattestEvery: 1, capacityHint: 1n, expiry: 9000000n };
  let pub;
  await assert.rejects(runDirectSession({
    via: "offer", miner: M49.miner, model: M49.model, prompt: "Hello",
    maxFlop: offer.minEscrow, maxFeeMultiplierRaw: 0n,
    channelSeed: () => deriveChannelSeed(root, genesis, id),
    beforeOpen: async (_, args) => { pub = args[4]; throw new Error("stop_before_broadcast"); },
  }, {
    agentAddress: owner, genesisHash: genesis, resolveIdentity: async () => identity,
    structuredChatOnly: async () => false,
    offers: async () => [{ offer, minerSignature: randomBytes(64) }],
  }), /stop_before_broadcast/);
  const recovered = await restoreChannelKey(root, genesis, id, pub);
  const message = randomBytes(32);
  assert.ok(verify(pub, message, recovered.sign(message)));
  await assert.rejects(restoreChannelKey(root, genesis, randomBytes(32), pub), /mismatch/);
  await assert.rejects(restoreChannelKey(randomBytes(32), genesis, id, pub), /mismatch/);
});

test("restart reads only the finalized owner channel and rejects expiry", async () => {
  const { recoverFinalizedKey } = await import("../flopops/offer_key.mjs");
  const { SessionKey } = await import("../flopops/node_modules/@flop-labs/sdk/dist/compute-channel/crypto.js");
  const genesis = randomBytes(32), root = randomBytes(32), id = randomBytes(32);
  const original = SessionKey.fromSeed(deriveChannelSeed(root, genesis, id));
  const registration = { network: "testnet", genesis: genesis.toString("hex"), owner: "owner" };
  const channel = { agent: "owner", state: { type: "Open" }, openedAt: 100, sla: { maxDuration: 20 },
    agentKey: { toU8a: () => original.publicKey } };
  let height = 119;
  const api = {
    genesisHash: { toHex: () => registration.genesis, toU8a: () => genesis },
    rpc: { chain: { getFinalizedHead: async () => "final", getHeader: async () => ({ number: height }) } },
    at: async head => {
      assert.equal(head, "final");
      return { query: { computeChannel: { channels: async () => ({ unwrap: () => channel }) } } };
    },
  };
  const restore = () => recoverFinalizedKey(api, registration, root, id);
  const recovered = await restore();
  assert.deepEqual(recovered.publicKey, original.publicKey);
  height = 120;
  await assert.rejects(restore(), /window_ended/);
  channel.agent = "another";
  await assert.rejects(restore(), /not_owned/);
});
