/*
 * Channel-pattern instrumentation (state/base44/channel-pattern.jsonl).
 *
 * Hypothesis (AUTONOMOUS_EXECUTION_STATE §J): channels opened from a profiled
 * `openChannelWithProfiledOffer` / `openChannelWithOffer` proposal settle more
 * often than a `forceOpen` path. We only ever classify OUR OWN sessions; no
 * cross-wallet comparison is made and no outcome is inferred from a missing
 * record. The hypothesis is evaluated after MIN_SAMPLES resolved samples.
 *
 * Appending is best-effort by design: a logging failure must never change the
 * outcome of a settlement attempt.
 */
import { appendFile, mkdir, readFile } from "node:fs/promises";
import { dirname } from "node:path";

export const PATTERN_PATH = "state/base44/channel-pattern.jsonl";
export const MIN_SAMPLES = 10;
export const HYPOTHESIS =
  "profiled_or_offer_proposals_settle_more_often_than_force_open";
export const PATHS = Object.freeze({
  PROFILED: "profiled_offer",
  OFFER: "offer",
  FORCE: "force_open",
  UNKNOWN: "unknown",
});
export const RESOLVED_OUTCOMES = Object.freeze(["settled", "refunded"]);

const METHOD_TO_PATH = {
  openChannelWithProfiledOffer: PATHS.PROFILED,
  openChannelWithOffer: PATHS.OFFER,
  forceOpen: PATHS.FORCE,
};

/** Map the SDK open method to a stable path label. */
export function classifyChannelPath(method) {
  return METHOD_TO_PATH[method] ?? PATHS.UNKNOWN;
}

/** One JSONL row: only sanitized, already-public session facts. */
export function buildPatternRecord({
  method, outcome, offerNonce, miner, escrowPlanck, txHash, blockNumber, now,
}) {
  return {
    recorded_at_utc: now ?? new Date().toISOString().replace(/\.\d{3}Z$/, "Z"),
    path: classifyChannelPath(method),
    method: method ?? null,
    outcome: outcome ?? "unknown",
    offer_nonce: offerNonce === undefined || offerNonce === null ? null : String(offerNonce),
    miner: miner ?? null,
    escrow_planck: escrowPlanck === undefined || escrowPlanck === null ? null : String(escrowPlanck),
    tx_hash: txHash ?? null,
    block_number: blockNumber ?? null,
  };
}

/** Append one record; never throws and never blocks the caller's outcome. */
export async function recordChannelPattern(record, {
  filePath = PATTERN_PATH, append = appendFile, makeDir = mkdir,
} = {}) {
  try {
    await makeDir(dirname(filePath), { recursive: true });
    await append(filePath, `${JSON.stringify(record)}\n`, "utf8");
    return { recorded: true };
  } catch (error) {
    return { recorded: false, reason: error?.code ?? "append_failed" };
  }
}

/** Read every recorded sample; a missing file is zero samples, not an error. */
export async function readPatternRecords(filePath = PATTERN_PATH, { read = readFile } = {}) {
  let text;
  try {
    text = await read(filePath, "utf8");
  } catch (error) {
    if (error?.code === "ENOENT") return [];
    throw error;
  }
  const records = [];
  for (const line of text.split("\n")) {
    if (!line.trim()) continue;
    try {
      const parsed = JSON.parse(line);
      if (parsed && typeof parsed === "object") records.push(parsed);
    } catch {
      /* a truncated last line is ignored, never repaired or invented */
    }
  }
  return records;
}

function tally(records) {
  const byPath = {};
  for (const record of records) {
    const path = typeof record.path === "string" ? record.path : PATHS.UNKNOWN;
    const bucket = byPath[path] ?? { total: 0, resolved: 0, settled: 0, refunded: 0, failed: 0, unknown: 0 };
    bucket.total += 1;
    if (RESOLVED_OUTCOMES.includes(record.outcome)) {
      bucket.resolved += 1;
      bucket[record.outcome] += 1;
    } else if (record.outcome === "failed") {
      bucket.failed += 1;
    } else {
      bucket.unknown += 1;
    }
    byPath[path] = bucket;
  }
  return byPath;
}

function settledRate(bucket) {
  return bucket && bucket.resolved > 0 ? bucket.settled / bucket.resolved : null;
}

/** Summarize our own samples and evaluate the registered hypothesis. */
export function summarize(records) {
  const byPath = tally(records);
  const resolved = Object.values(byPath).reduce((sum, bucket) => sum + bucket.resolved, 0);
  const proposalPaths = [PATHS.PROFILED, PATHS.OFFER];
  const proposalResolved = proposalPaths.reduce(
    (sum, path) => sum + (byPath[path]?.resolved ?? 0), 0);
  const proposalSettled = proposalPaths.reduce(
    (sum, path) => sum + (byPath[path]?.settled ?? 0), 0);
  const force = byPath[PATHS.FORCE] ?? null;
  let evaluation = "insufficient_samples";
  if (resolved >= MIN_SAMPLES) {
    const proposalRate = proposalResolved ? proposalSettled / proposalResolved : null;
    const forceRate = settledRate(force);
    if (proposalRate === null || forceRate === null) evaluation = "single_path_samples_only";
    else evaluation = proposalRate > forceRate ? "supported_by_own_samples" : "not_supported_by_own_samples";
  }
  return {
    hypothesis: HYPOTHESIS,
    samples: records.length,
    resolved_samples: resolved,
    min_samples: MIN_SAMPLES,
    by_path: byPath,
    proposal_settle_rate: proposalResolved ? proposalSettled / proposalResolved : null,
    force_settle_rate: settledRate(force),
    evaluation,
  };
}
