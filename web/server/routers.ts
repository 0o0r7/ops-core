import { COOKIE_NAME } from "@shared/const";
import { getSessionCookieOptions } from "./_core/cookies";
import { systemRouter } from "./_core/systemRouter";
import { protectedProcedure, publicProcedure, router } from "./_core/trpc";
import { getRecentActivityEvidence, recordActivityEvidence } from "./db";
import { readFlopKitStatus } from "./flopkit";
import { readGatewayReadiness } from "./testnet";

export const appRouter = router({
  system: systemRouter,
  auth: router({
    me: publicProcedure.query(opts => opts.ctx.user),
    logout: publicProcedure.mutation(({ ctx }) => {
      const cookieOptions = getSessionCookieOptions(ctx.req);
      ctx.res.clearCookie(COOKIE_NAME, { ...cookieOptions, maxAge: -1 });
      return { success: true } as const;
    }),
  }),
  testnet: router({
    readiness: protectedProcedure.query(() => readGatewayReadiness()),
  }),
  flopkit: router({
    probe: protectedProcedure.mutation(async ({ ctx }) => {
      const result = await readFlopKitStatus();
      const persisted = await recordActivityEvidence({
        userId: ctx.user.id,
        operation: "public-room-discovery",
        status: result.connected ? "success" : "error",
        mode: result.mode,
        endpoint: result.endpoint,
        publicDid: result.publicDid,
        roomCount: result.roomCount,
        summary: result.connected ? "Public room discovery completed" : "Public room discovery failed",
        details: JSON.stringify({ evidence: result.evidence, error: result.error }),
      });
      return { ...result, evidencePersisted: persisted };
    }),
    evidence: protectedProcedure.query(({ ctx }) => getRecentActivityEvidence(ctx.user.id)),
  }),
});

export type AppRouter = typeof appRouter;
