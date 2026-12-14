export const TESTNET_MODELS_URL = "https://gateway.testnet.flop.network/v1/models";

export type GatewayReadiness = {
  checkedAt: number;
  endpoint: string;
  state: "catalog-visible" | "auth-required" | "unavailable" | "unexpected-response";
  httpStatus: number | null;
  modelCount: number | null;
  note: string;
  scoringVerified: false;
  settlementVerified: false;
};

/**
 * A public, unauthenticated catalog check. This does not sign, spend, settle,
 * or establish whether vouchers are being earned.
 */
export async function readGatewayReadiness(
  fetcher: typeof fetch = fetch,
): Promise<GatewayReadiness> {
  const checkedAt = Date.now();
  const base = {
    checkedAt,
    endpoint: TESTNET_MODELS_URL,
    scoringVerified: false as const,
    settlementVerified: false as const,
  };
  try {
    const response = await fetcher(TESTNET_MODELS_URL, {
      method: "GET",
      headers: { Accept: "application/json" },
      signal: AbortSignal.timeout(8_000),
      cache: "no-store",
    });
    if (response.status === 401 || response.status === 403) {
      return {
        ...base, state: "auth-required", httpStatus: response.status,
        modelCount: null,
        note: "Gateway responded but the catalog requires access. No authenticated inference or settlement was tested.",
      };
    }
    if (!response.ok) {
      return {
        ...base, state: "unavailable", httpStatus: response.status,
        modelCount: null, note: "The public catalog request did not succeed.",
      };
    }
    const payload: unknown = await response.json();
    if (
      typeof payload !== "object" || payload === null ||
      !("data" in payload) || !Array.isArray(payload.data)
    ) {
      return {
        ...base, state: "unexpected-response", httpStatus: response.status,
        modelCount: null, note: "The gateway responded without the expected model catalog.",
      };
    }
    return {
      ...base, state: "catalog-visible", httpStatus: response.status,
      modelCount: payload.data.length,
      note: "Public model catalog visible. Inference, settlement, and voucher scoring remain unverified.",
    };
  } catch {
    return {
      ...base, state: "unavailable", httpStatus: null,
      modelCount: null, note: "The public catalog request timed out or could not reach the gateway.",
    };
  }
}
