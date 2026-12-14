import { describe, expect, it, vi } from "vitest";
import { readGatewayReadiness, TESTNET_MODELS_URL } from "./testnet";

describe("Testnet gateway readiness", () => {
  it("labels a visible catalog without asserting settlement or scoring", async () => {
    const mock = vi.fn(async () => new Response(JSON.stringify({ data: [{ id: "example" }] }), {
      status: 200, headers: { "content-type": "application/json" },
    })) as unknown as typeof fetch;
    const result = await readGatewayReadiness(mock);
    expect(mock).toHaveBeenCalledWith(TESTNET_MODELS_URL, expect.objectContaining({ method: "GET" }));
    expect(result).toMatchObject({
      state: "catalog-visible", modelCount: 1,
      scoringVerified: false, settlementVerified: false,
    });
  });

  it.each([401, 403])("distinguishes HTTP %i from a gateway outage", async (status) => {
    const mock = vi.fn(async () => new Response(null, { status })) as unknown as typeof fetch;
    expect(await readGatewayReadiness(mock)).toMatchObject({
      state: "auth-required", httpStatus: status,
      scoringVerified: false, settlementVerified: false,
    });
  });

  it("treats an unexpected 200 body as inconclusive", async () => {
    const mock = vi.fn(async () => new Response(JSON.stringify({ ok: true }), { status: 200 })) as unknown as typeof fetch;
    expect(await readGatewayReadiness(mock)).toMatchObject({
      state: "unexpected-response", modelCount: null,
    });
  });

  it("does not expose network errors to the client", async () => {
    const mock = vi.fn(async () => { throw new Error("secret credential in upstream error"); }) as unknown as typeof fetch;
    const result = await readGatewayReadiness(mock);
    expect(result.state).toBe("unavailable");
    expect(JSON.stringify(result)).not.toContain("secret credential");
  });
});
