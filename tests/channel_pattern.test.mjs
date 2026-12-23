import assert from "node:assert/strict";
import test from "node:test";
import {
  buildPatternRecord,
  classifyChannelPath,
  MIN_SAMPLES,
  PATHS,
  readPatternRecords,
  recordChannelPattern,
  summarize,
} from "../flopops/channel_pattern.mjs";

test("channel paths are classified from the SDK open method", () => {
  assert.equal(classifyChannelPath("openChannelWithProfiledOffer"), PATHS.PROFILED);
  assert.equal(classifyChannelPath("openChannelWithOffer"), PATHS.OFFER);
  assert.equal(classifyChannelPath("forceOpen"), PATHS.FORCE);
  assert.equal(classifyChannelPath("somethingElse"), PATHS.UNKNOWN);
  assert.equal(classifyChannelPath(undefined), PATHS.UNKNOWN);
});

test("a record carries only sanitized session facts", () => {
  const record = buildPatternRecord({
    method: "openChannelWithProfiledOffer", outcome: "settled",
    offerNonce: 12952740890402636447n, miner: "5GCF2LAo9vMACkhgSCyvQfvJCwJhS4bdf1gzJnwehSv68GbR",
    escrowPlanck: 500000000000000000n, txHash: "0xabc", blockNumber: 1643671,
    now: "2026-12-23T12:00:00Z",
  });
  assert.equal(record.recorded_at_utc, "2026-12-23T12:00:00Z");
  assert.equal(record.path, PATHS.PROFILED);
  assert.equal(record.outcome, "settled");
  assert.equal(record.offer_nonce, "12952740890402636447");
  assert.equal(record.escrow_planck, "500000000000000000");
  assert.equal(record.block_number, 1643671);
  assert.deepEqual(Object.keys(record), [
    "recorded_at_utc", "path", "method", "outcome", "offer_nonce", "miner",
    "escrow_planck", "tx_hash", "block_number",
  ]);
});

test("an unknown outcome is recorded as unknown, not as a settlement", () => {
  const record = buildPatternRecord({ method: "forceOpen", outcome: undefined });
  assert.equal(record.outcome, "unknown");
  assert.equal(record.path, PATHS.FORCE);
  assert.equal(record.offer_nonce, null);
});

test("appending a record writes one JSON line and never throws", async () => {
  const writes = [];
  const ok = await recordChannelPattern({ outcome: "settled" }, {
    filePath: "state/base44/channel-pattern.jsonl",
    makeDir: async () => {},
    append: async (path, data) => writes.push({ path, data }),
  });
  assert.equal(ok.recorded, true);
  assert.equal(writes.length, 1);
  assert.equal(writes[0].path, "state/base44/channel-pattern.jsonl");
  assert.equal(writes[0].data.trim().split("\n").length, 1);
  assert.equal(JSON.parse(writes[0].data).outcome, "settled");

  const failed = await recordChannelPattern({ outcome: "settled" }, {
    makeDir: async () => {},
    append: async () => { throw Object.assign(new Error("read only"), { code: "EROFS" }); },
  });
  assert.deepEqual(failed, { recorded: false, reason: "EROFS" });
});

test("reading samples ignores blank and truncated lines", async () => {
  const text = [
    JSON.stringify({ path: "offer", outcome: "settled" }),
    "",
    '{"path": "force_open", "outcome": "refu',
  ].join("\n");
  const records = await readPatternRecords("ignored", { read: async () => text });
  assert.equal(records.length, 1);
  assert.equal(records[0].outcome, "settled");
});

test("a missing sample file is zero samples, not an error", async () => {
  const records = await readPatternRecords("ignored", {
    read: async () => { throw Object.assign(new Error("missing"), { code: "ENOENT" }); },
  });
  assert.deepEqual(records, []);
});

function samples(path, settled, refunded) {
  return [
    ...Array.from({ length: settled }, () => ({ path, outcome: "settled" })),
    ...Array.from({ length: refunded }, () => ({ path, outcome: "refunded" })),
  ];
}

test("fewer than the minimum samples leaves the hypothesis unevaluated", () => {
  const summary = summarize(samples(PATHS.PROFILED, MIN_SAMPLES - 1, 0));
  assert.equal(summary.evaluation, "insufficient_samples");
  assert.equal(summary.resolved_samples, MIN_SAMPLES - 1);
  assert.equal(summary.min_samples, MIN_SAMPLES);
});

test("with enough of our own samples the hypothesis is evaluated", () => {
  const supported = summarize([
    ...samples(PATHS.PROFILED, 8, 0),
    ...samples(PATHS.FORCE, 1, 3),
  ]);
  assert.equal(supported.resolved_samples, 12);
  assert.equal(supported.proposal_settle_rate, 1);
  assert.equal(supported.force_settle_rate, 0.25);
  assert.equal(supported.evaluation, "supported_by_own_samples");

  const notSupported = summarize([
    ...samples(PATHS.PROFILED, 2, 4),
    ...samples(PATHS.FORCE, 6, 0),
  ]);
  assert.equal(notSupported.evaluation, "not_supported_by_own_samples");
});

test("a single path with samples is reported as such, never as support", () => {
  const summary = summarize(samples(PATHS.PROFILED, 12, 0));
  assert.equal(summary.evaluation, "single_path_samples_only");
  assert.equal(summary.force_settle_rate, null);
});
