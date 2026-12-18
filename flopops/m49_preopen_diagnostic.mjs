// Reproduce m49 SDK preparation and stop at a transaction barrier.
import { readFile } from "node:fs/promises";
import { randomBytes } from "node:crypto";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { M49 } from "./m49_policy.mjs";
import { registeredPolicy, sessionMatchesPolicy, policyBudget } from "./session_policy.mjs";
import { sdkDistDirectory } from "./sdk_dist.mjs";
import { verifySuppliedOffline, finalizedSuppliedOffer } from "./supplied_offer.mjs";

const requireReady = process.argv.includes("--require-ready");
const report = data => {
  process.stdout.write(`${JSON.stringify(data)}\n`);
  if (requireReady && data.ready !== true) process.exitCode = 1;
};
const classify = message => {
  const suppliedOfferCodes = new Map([
    ["supplied_offer_terms_or_expiry_invalid", "offer_terms_or_expiry_invalid"],
    ["supplied_offer_runtime_terms_invalid", "offer_runtime_terms_invalid"],
    ["supplied_offer_nonce_used", "offer_nonce_used"],
    ["supplied_offer_nonce_unknown", "offer_nonce_unknown"],
    ["inference fee credits are not ready for new offers", "fee_credits_not_ready"],
  ]);
  if (suppliedOfferCodes.has(message)) return suppliedOfferCodes.get(message);
  if (message === "transaction_barrier") return "sdk_preopen_passed";
  if (message?.includes("no live signed offer matches")) return "sdk_offer_filter_failed";
  if (message?.includes("fee multiplier")) return "sdk_fee_guard_failed";
  if (message?.includes("model must resolve")) return "sdk_model_resolution_failed";
  if (message?.includes("maxDuration")) return "sdk_duration_failed";
  return "sdk_preopen_other";
};
const path = process.env.FLOP_SUPPLIED_OFFER_PATH;
const https = process.argv.includes("--https");
let signed;
try { if (path) signed = await verifySuppliedOffline(await readFile(path, "utf8")); }
catch { report({ status: "offer_signature_invalid" }); process.exit(requireReady ? 1 : 0); }
const registration = JSON.parse(await readFile("state/session-registration.json", "utf8"));
const [{ ApiPromise, WsProvider, HttpProvider }, { cryptoWaitReady }, sdk] = await Promise.all([
  import("@polkadot/api"), import("@polkadot/util-crypto"), import("@flop-labs/sdk"),
]);
await cryptoWaitReady();
const directory = sdkDistDirectory(createRequire(import.meta.url).resolve);
const [directChain, direct, chain, submitters] = await Promise.all([
  import(pathToFileURL(resolve(directory, "compute-channel/direct-session-chain.js")).href),
  import(pathToFileURL(resolve(directory, "compute-channel/direct-session.js")).href),
  import(pathToFileURL(resolve(directory, "compute-channel/chain.js")).href),
  import(pathToFileURL(resolve(directory, "compute-channel/flop-submitter.js")).href),
]);
const provider = https ? new HttpProvider("https://testnet.flop.network/") : new WsProvider("wss://testnet.flop.network/", false, {}, 30000);
const api = new ApiPromise({ provider, noInitWarn: true });
let phase = "connect";
const snapshot = {};
const feeCeiling = 50_000_000_000_000_000_000n;
async function limitsAtFinality() {
  const hash = await api.rpc.chain.getFinalizedHead();
  const [view, header] = await Promise.all([api.at(hash), api.rpc.chain.getHeader(hash)]);
  // HTTP lacks best-head subscriptions. Evaluate the SDK at the same finalized
  // height as its storage reads, including epoch and circuit-breaker resets.
  const reader = { query: view.query, consts: view.consts,
    derive: { chain: { bestNumber: async () => header.number } } };
  return sdk.checkSessionLimits(reader, registration.owner, registration.delegate);
}
try {
  let connectTimer;
  try {
    await Promise.race([
      (async () => { await provider.connect(); await api.isReadyOrError; })(),
      new Promise((_, reject) => {
        connectTimer = setTimeout(() => reject(new Error("connect_timeout")), 45000);
      }),
    ]);
  } finally { clearTimeout(connectTimer); }
  if (api.genesisHash.toHex().toLowerCase() !== registration.genesis.toLowerCase()) {
    report({ status: "genesis_mismatch" });
    process.exitCode = 1;
  } else {
    phase = "finalized_market";
    const hash = await api.rpc.chain.getFinalizedHead();
    const view = await api.at(hash);
    const { readMinerCapacity } = await import(pathToFileURL(resolve(directory,
      "compute-channel/capacity-reservation.js")).href);
    const [capacity, account, multiplier] = await Promise.all([
      readMinerCapacity(api, M49.miner, hash), view.query.system.account(registration.delegate),
      view.query.transactionPayment.nextFeeMultiplier(),
    ]);
    const available = BigInt(account.data.free.toString()) - BigInt(view.consts.balances.existentialDeposit.toString());
    Object.assign(snapshot, {
      market_block: capacity.block.toString(), market_hash: hash.toHex(),
      capacity_fits: capacity.fits, free_gn_s: capacity.free.toString(), required_gn_s: capacity.rate.toString(),
      multiplier_raw: multiplier.toString(), multiplier_ok: BigInt(multiplier.toString()) <= feeCeiling,
      delegate_available_planck: available.toString(),
    });
    if (!signed) {
      report({ status: "market_only", ...snapshot });
    } else {
      const budget = signed.offer.minEscrow;
      phase = "finalized_offer";
      const checked = await finalizedSuppliedOffer(api, signed, M49.miner, budget);
      phase = "session_read";
      const limits = await limitsAtFinality();
      const session = await sdk.getSession(api, registration.owner, registration.delegate);
      const policy = registeredPolicy(registration, null);
      if (!limits.valid || !sessionMatchesPolicy(session, policy) || budget > policyBudget(limits, policy)) {
        report({ status: "session_unavailable" });
      } else {
        phase = "runtime_create";
        const options = { api, signer: { address: registration.owner }, miner: M49.miner,
          model: M49.model, maxFlop: budget, maxTokens: 32, maxDurationSeconds: 1200,
          via: "offer", endpoint: M49.endpoint, maxFeeMultiplierRaw: feeCeiling };
        const runtime = await directChain.createDirectSessionRuntime(options);
        runtime.agentAddress = registration.owner;
        runtime.chain = new Proxy({}, { get: () => () => { throw new Error("transaction_forbidden"); } });
        for (const name of ["resolveIdentity", "structuredChatOnly", "nextFeeMultiplier"]) {
          const original = runtime[name];
          runtime[name] = async (...args) => { phase = name; return original(...args); };
        }
        runtime.offers = async () => { phase = "sdk_offer_selection"; return [signed]; };
        options.beforeOpen = async () => { phase = "transaction_barrier"; throw new Error("transaction_barrier"); };
        let sdkResult = "unexpected_return";
        try { await direct.runDirectSession({ ...options, prompt: "Say hello." }, runtime); }
        catch (error) { sdkResult = classify(error?.message); }
        const sdkPhase = phase;
        let openFeePlanck = null;
        let wrappedOpenFeePlanck = null;
        let wrappedTimeoutFeePlanck = null;
        try {
          phase = "fee_estimate";
          const identity = await runtime.resolveIdentity();
          const [method, args] = chain.offerOpenCall({ offer: signed.offer,
            minerSignature: signed.minerSignature, measuredRoot: identity.measuredRoot,
            decodePolicyHash: identity.decodePolicyHash, agentKey: randomBytes(32),
            escrow: budget, agentSignature: Buffer.alloc(64) });
          const info = await api.tx.computeChannel[method](...args).paymentInfo(registration.delegate, { nonce: account.nonce });
          openFeePlanck = info.partialFee.toString();
          const submitter = new submitters.SessionChainSubmitter(api,
            { address: registration.delegate }, registration.owner, true);
          const wrappedOpen = await submitter.wrap("computeChannel", method, args);
          wrappedOpenFeePlanck = (await wrappedOpen.paymentInfo(registration.delegate, { nonce: account.nonce })).partialFee.toString();
          const wrappedTimeout = await submitter.wrap("computeChannel", "timeout", [Buffer.alloc(32)]);
          wrappedTimeoutFeePlanck = (await wrappedTimeout.paymentInfo(registration.delegate, { nonce: account.nonce })).partialFee.toString();
        } catch { /* An estimate is optional; no transaction is submitted. */ }
        phase = "final_recheck";
        const fresh = await finalizedSuppliedOffer(api, signed, M49.miner, budget);
        const freshLimits = await limitsAtFinality();
        const reserveFits = wrappedOpenFeePlanck !== null && wrappedTimeoutFeePlanck !== null &&
          (BigInt(wrappedOpenFeePlanck) + BigInt(wrappedTimeoutFeePlanck)) * 11n <= available * 10n;
        const ready = sdkResult === "sdk_preopen_passed" && sdkPhase === "transaction_barrier" &&
          snapshot.capacity_fits === true && snapshot.multiplier_ok && reserveFits &&
          freshLimits.valid && policyBudget(freshLimits, policy) >= budget;
        report({ status: "preopen_inspected", ...snapshot, ready,
          reserve_fits: reserveFits, offer_nonce: signed.offer.nonce.toString(),
          finalized_block: checked.finalizedBlock.toString(),
          expiry_margin_blocks: (signed.offer.expiry - fresh.finalizedBlock).toString(),
          sdk_result: sdkResult, recheck_nonce_unused: fresh.offers.length === 1,
          recheck_session_valid: freshLimits.valid, sdk_phase: sdkPhase,
          open_fee_estimate_planck: openFeePlanck,
          wrapped_open_fee_estimate_planck: wrappedOpenFeePlanck,
          wrapped_timeout_fee_estimate_planck: wrappedTimeoutFeePlanck });
      }
    }
  }
} catch (error) {
  report({ status: "preopen_check_failed", ...snapshot, phase, code: classify(error?.message) });
  process.exitCode = 1;
} finally { await api.disconnect().catch(() => {}); }
