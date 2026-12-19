import test from "node:test";
import assert from "node:assert/strict";
import { audit, assertUnusedChannel } from "../flopops/channel_recovery.mjs";

function chain(record) {
  const quote = fee => ({ paymentInfo: async () => ({ partialFee: fee }) });
  return {
    genesisHash: { toHex: () => "0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800" },
    rpc: { chain: { getFinalizedHead: async () => ({ toHex: () => "head" }),
      getHeader: async () => ({ number: 10 }) } },
    at: async () => ({ query: { computeChannel: { channels: async () => record } } }),
    tx: { computeChannel: { timeout: () => quote(7n) }, utility: { batchAll: () => quote(13n) } },
  };
}

test("only explicit finalized absence permits opening", async () => {
  for (const record of [null, {}, { isNone: false }])
    await assert.rejects(assertUnusedChannel(chain(record), "id"));
  await assertUnusedChannel(chain({ isNone: true }), "id");
});

test("strict deadline, owner and atomic batch economics", async () => {
  const channel = { agent: "owner", state: { type: "Open" }, openedAt: 1, sla: { maxDuration: 9 }, escrow: 5n };
  const api = chain({ unwrap: () => channel });
  const ids = ["a", "b"];
  await assert.rejects(audit(api, "other", ids), /owner_mismatch/);
  assert.equal((await audit(api, "owner", ids)).batchEstimate, undefined);
  channel.sla.maxDuration = 8;
  const report = await audit(api, "owner", ids);
  assert.equal(report.rows[0].net, -2n);
  assert.equal(report.batchEstimate.net, -3n);
});
