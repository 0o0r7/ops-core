import { describe, expect, it, vi } from "vitest";
import {
  BROWSER_UA,
  FAUCET_LIMITS_URL,
  FLOPSCAN_CHANNELS_URL,
  readVoucherEligibility,
} from "./voucher";

const LIMITS = {
  faucet: {
    pendingGrants: 281,
    agent: {
      minimumRefillSpendFlop: "0.425",
      refillFlop: 10,
      rolling24HourCapFlop: 100,
      queue: { waiting: 27, capacity: 2800, accepting: true },
    },
  },
  signingHeld: false,
};

function channels(...paid: string[]) {
  return {
    data: [
      ...paid.map((minerPaid, index) => ({ channelId: `0x0${index}`, status: "settled", minerPaid })),
      { channelId: "0xopen", status: "open", paymentStatus: "LOCKED" },
    ],
  };
}

function routedFetcher(limits: unknown, channelRows: unknown) {
  return vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.startsWith(FAUCET_LIMITS_URL)) {
      return limits === null
        ? new Response(null, { status: 503 })
        : new Response(JSON.stringify(limits), { status: 200 });
    }
    if (url.startsWith(FLOPSCAN_CHANNELS_URL)) {
      return channelRows === null
        ? new Response(null, { status: 500 })
        : new Response(JSON.stringify(channelRows), { status: 200 });
    }
    throw new Error("unexpected url");
  }) as unknown as typeof fetch;
}

describe("voucher eligibility snapshot", () => {
  it("sums our own settled miner payments and compares them with the refill minimum", async () => {
    const fetcher = routedFetcher(LIMITS, channels("365500000000000000", "399500000000000000"));
    const result = await readVoucherEligibility(fetcher);
    expect(result.settledSpendFlop).toBe("0.765000000000000000");
    expect(result.settledChannels).toBe(2);
    expect(result.openChannels).toBe(1);
    expect(result.minimumRefillSpendFlop).toBe("0.425");
    expect(result.refillEligible).toBe(true);
    expect(result.refillFlop).toBe(10);
    expect(result.queue).toEqual({ waiting: 27, capacity: 2800, accepting: true });
    expect(result.sources).toEqual(["faucet /limits", "flopscan compute-channels"]);
  });

  it("uses a browser user agent for the explorer index", async () => {
    const fetcher = routedFetcher(LIMITS, channels("1"));
    await readVoucherEligibility(fetcher);
    const call = (fetcher as unknown as ReturnType<typeof vi.fn>).mock.calls
      .find(([url]) => String(url).startsWith(FLOPSCAN_CHANNELS_URL));
    expect(call?.[1]).toMatchObject({ headers: expect.objectContaining({ "User-Agent": BROWSER_UA }) });
  });

  it("reports below-minimum spend as not yet eligible", async () => {
    const result = await readVoucherEligibility(
      routedFetcher(LIMITS, channels("400000000000000000")),
    );
    expect(result.settledSpendFlop).toBe("0.400000000000000000");
    expect(result.refillEligible).toBe(false);
  });

  it("keeps unknown values unknown when a public source is unavailable", async () => {
    const result = await readVoucherEligibility(routedFetcher(null, channels("1")));
    expect(result.settledSpendFlop).toBe("0.000000000000000001");
    expect(result.minimumRefillSpendFlop).toBeNull();
    expect(result.refillEligible).toBeNull();
    expect(result.queue).toEqual({ waiting: null, capacity: null, accepting: null });
    expect(result.sources).toEqual(["flopscan compute-channels"]);
    expect(result.notes.join(" ")).toContain("Faucet limits were unavailable");
  });

  it("never reports a spend total it could not measure", async () => {
    const result = await readVoucherEligibility(routedFetcher(LIMITS, null));
    expect(result.settledSpendFlop).toBeNull();
    expect(result.settledChannels).toBeNull();
    expect(result.refillEligible).toBeNull();
    expect(result.notes.join(" ")).toContain("Explorer channel index was unavailable");
  });

  it("does not surface upstream error text", async () => {
    const fetcher = vi.fn(async () => {
      throw new Error("secret credential in upstream error");
    }) as unknown as typeof fetch;
    const result = await readVoucherEligibility(fetcher);
    expect(result.settledSpendFlop).toBeNull();
    expect(JSON.stringify(result)).not.toContain("secret credential");
  });
});
