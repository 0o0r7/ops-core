import type { Express } from "express";

export const FAUCET_LIMITS_URL = "https://faucet.flop.network/limits";
export const FLOPSCAN_CHANNELS_URL = "https://testnet.flopscan.io/api/compute-channels";
export const AGENT_ADDRESS = "5CvpfskrK48MtfqmH1NQnXHfGWTRBM8Vwo4YzCkQwvKuEbfq";
export const BROWSER_UA =
  "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36";
export const MAX_CHANNEL_ROWS = 100;
const DECIMALS = 18;

export type QueueSnapshot = {
  waiting: number | null;
  capacity: number | null;
  accepting: boolean | null;
};

export type VoucherEligibility = {
  checkedAt: number;
  agent: string;
  settledSpendPlanck: string | null;
  settledSpendFlop: string | null;
  settledChannels: number | null;
  openChannels: number | null;
  minimumRefillSpendFlop: string | null;
  refillEligible: boolean | null;
  refillFlop: number | null;
  rolling24HourCapFlop: number | null;
  rolling24HourUsage: "not_published";
  queue: QueueSnapshot;
  pendingGrants: number | null;
  signingHeld: boolean | null;
  sources: string[];
  notes: string[];
};

type Json = Record<string, unknown>;

function asObject(value: unknown): Json | null {
  return typeof value === "object" && value !== null ? (value as Json) : null;
}

function asNumber(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string" && /^-?\d+(\.\d+)?$/.test(value)) return Number(value);
  return null;
}

function asBoolean(value: unknown): boolean | null {
  return typeof value === "boolean" ? value : null;
}

/* Planck amounts are 18-decimal integers that exceed Number.MAX_SAFE_INTEGER,
 * so they are summed and compared as decimal strings. */
function stripZeros(value: string): string {
  return value.replace(/^0+(?=\d)/, "");
}

function asPlanck(value: unknown): string | null {
  if (typeof value === "string" && /^\d+$/.test(value)) return stripZeros(value);
  if (typeof value === "number" && Number.isSafeInteger(value) && value >= 0) {
    return stripZeros(String(value));
  }
  return null;
}

export function addPlanck(left: string, right: string): string {
  let i = left.length - 1;
  let j = right.length - 1;
  let carry = 0;
  let out = "";
  while (i >= 0 || j >= 0 || carry > 0) {
    const digit = (i >= 0 ? left.charCodeAt(i) - 48 : 0)
      + (j >= 0 ? right.charCodeAt(j) - 48 : 0) + carry;
    out = String(digit % 10) + out;
    carry = digit >= 10 ? 1 : 0;
    i -= 1;
    j -= 1;
  }
  return stripZeros(out);
}

export function comparePlanck(left: string, right: string): number {
  const a = stripZeros(left);
  const b = stripZeros(right);
  if (a.length !== b.length) return a.length < b.length ? -1 : 1;
  if (a === b) return 0;
  return a < b ? -1 : 1;
}

export function formatPlanck(value: string): string {
  const padded = stripZeros(value).padStart(DECIMALS + 1, "0");
  return `${padded.slice(0, -DECIMALS)}.${padded.slice(-DECIMALS)}`;
}

/** "0.425" -> "425000000000000000", without floating point. */
export function flopToPlanck(value: string | null): string | null {
  if (value === null) return null;
  const match = /^(\d+)(?:\.(\d{1,18}))?$/.exec(value.trim());
  if (!match) return null;
  return stripZeros(match[1] + (match[2] ?? "").padEnd(DECIMALS, "0"));
}

/** One bounded public GET; a failure is an absent source, never a thrown error. */
async function readJson(
  fetcher: typeof fetch,
  url: string,
  headers: Record<string, string>,
): Promise<unknown | null> {
  try {
    const response = await fetcher(url, {
      method: "GET",
      headers,
      signal: AbortSignal.timeout(8_000),
      cache: "no-store",
    });
    if (!response.ok) return null;
    return await response.json();
  } catch {
    return null;
  }
}

export function parseFaucetLimits(payload: unknown) {
  const root = asObject(payload);
  const faucet = asObject(root?.faucet);
  const agent = asObject(faucet?.agent);
  const queue = asObject(agent?.queue);
  return {
    minimumRefillSpendFlop: agent?.minimumRefillSpendFlop === undefined
      ? null : String(agent.minimumRefillSpendFlop),
    refillFlop: asNumber(agent?.refillFlop),
    rolling24HourCapFlop: asNumber(agent?.rolling24HourCapFlop),
    queue: {
      waiting: asNumber(queue?.waiting),
      capacity: asNumber(queue?.capacity),
      accepting: asBoolean(queue?.accepting),
    } satisfies QueueSnapshot,
    pendingGrants: asNumber(faucet?.pendingGrants),
    signingHeld: asBoolean(root?.signingHeld),
  };
}

export function sumSettledChannels(payload: unknown) {
  const rows = asObject(payload)?.data;
  if (!Array.isArray(rows)) {
    return { settledPlanck: null, settledChannels: null, openChannels: null };
  }
  let settledPlanck = "0";
  let settledChannels = 0;
  let openChannels = 0;
  let unmeasured = 0;
  for (const row of rows) {
    const entry = asObject(row);
    if (!entry) continue;
    if (entry.status === "settled") {
      settledChannels += 1;
      const paid = asPlanck(entry.minerPaid);
      if (paid === null) unmeasured += 1;
      else settledPlanck = addPlanck(settledPlanck, paid);
    } else if (entry.status === "open") {
      openChannels += 1;
    }
  }
  return {
    settledPlanck: settledChannels > 0 && unmeasured === 0 ? settledPlanck : null,
    settledChannels,
    openChannels,
  };
}

/**
 * Read-only voucher-eligibility snapshot from two public endpoints. Nothing is
 * signed, spent or inferred: a missing value stays null and the note says so.
 */
export async function readVoucherEligibility(
  fetcher: typeof fetch = fetch,
): Promise<VoucherEligibility> {
  const checkedAt = Date.now();
  const sources: string[] = [];
  const notes: string[] = [];
  const [limitsPayload, channelsPayload] = await Promise.all([
    readJson(fetcher, FAUCET_LIMITS_URL, { Accept: "application/json" }),
    readJson(
      fetcher,
      `${FLOPSCAN_CHANNELS_URL}?agent=${AGENT_ADDRESS}&limit=${MAX_CHANNEL_ROWS}&offset=0`,
      { Accept: "application/json", "User-Agent": BROWSER_UA },
    ),
  ]);

  const limits = parseFaucetLimits(limitsPayload);
  const channels = sumSettledChannels(channelsPayload);
  if (limitsPayload) sources.push("faucet /limits");
  else notes.push("Faucet limits were unavailable for this reading.");
  if (channelsPayload) sources.push("flopscan compute-channels");
  else notes.push("Explorer channel index was unavailable for this reading.");
  if (channels.settledChannels !== null && channels.settledChannels >= MAX_CHANNEL_ROWS) {
    notes.push("Channel index returned the page limit; settled spend may be partial.");
  }

  const minimum = flopToPlanck(limits.minimumRefillSpendFlop);
  const settled = channels.settledPlanck;
  let refillEligible: boolean | null = null;
  if (settled !== null && minimum !== null && comparePlanck(minimum, "0") > 0) {
    refillEligible = comparePlanck(settled, minimum) >= 0;
  } else if (settled !== null) {
    notes.push("The refill minimum was not published, so eligibility is unknown.");
  }

  notes.push(
    "Rolling-24h cap usage is not published by the faucet; only the cap itself is shown.",
  );

  return {
    checkedAt,
    agent: AGENT_ADDRESS,
    settledSpendPlanck: settled,
    settledSpendFlop: settled === null ? null : formatPlanck(settled),
    settledChannels: channels.settledChannels,
    openChannels: channels.openChannels,
    minimumRefillSpendFlop: limits.minimumRefillSpendFlop,
    refillEligible,
    refillFlop: limits.refillFlop,
    rolling24HourCapFlop: limits.rolling24HourCapFlop,
    rolling24HourUsage: "not_published",
    queue: limits.queue,
    pendingGrants: limits.pendingGrants,
    signingHeld: limits.signingHeld,
    sources,
    notes,
  };
}

/** Public read-only route; no key, no client credential, no write path. */
export function registerVoucherStatus(app: Express): void {
  app.get("/api/voucher-status", async (_req, res) => {
    res.set("cache-control", "no-store");
    try {
      res.json(await readVoucherEligibility());
    } catch {
      res.status(503).json({ error: "voucher_status_unavailable" });
    }
  });
}
