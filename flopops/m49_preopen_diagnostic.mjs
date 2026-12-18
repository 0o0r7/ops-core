// Reproduce m49 SDK preparation and stop at a transaction barrier.
import { spawnSync } from "node:child_process";
import { readFile } from "node:fs/promises";
import { randomBytes } from "node:crypto";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { M49, pinnedM49ProofIdentity, v7Escrow, V7_FEE_CEILING, V7_START_FREE, V7_TOP_UP } from "./m49_policy.mjs";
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
  if (["proof_transport_unavailable", "proof_invalid", "proof_rate_limited",
    "proof_http_failure", "miner_not_calibrated", "delegate_changed"].includes(message)) return message;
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
const topUp = process.argv.includes("--before-v7-funding");
const v7 = topUp || process.argv.includes("--funded-v7");
const feeCeiling = v7 ? V7_FEE_CEILING : 50_000_000_000_000_000_000n;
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
      const budget = v7 ? v7Escrow(signed.offer.minEscrow) : signed.offer.minEscrow;
      if (topUp && (BigInt(account.data.free.toString()) !== V7_START_FREE ||
          account.nonce.toString() !== "1" || !account.data.frozen.isZero())) {
        throw new Error("delegate_changed");
      }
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
        if (v7 && sdkResult === "sdk_preopen_passed") {
          const identity = await runtime.resolveIdentity();
          phase = "calibration";
          if (!await runtime.minerCalibrated()) throw new Error("miner_not_calibrated");
          phase = "endpoint_proof";
          const admission = await import(pathToFileURL(resolve(directory, "miner-admission.js")).href);
          const { decodeAddress } = await import("@polkadot/util-crypto");
          const challenge = randomBytes(32);
          const reply = spawnSync("python3", ["-m", "flopops.http_helper", "--stdio"], {
            input: JSON.stringify({ public_m49_proof: https, url: M49.endpoint + "/session/info-proof", method: "POST",
              headers: { "content-type": "application/json" },
              body_base64: Buffer.from(JSON.stringify({ challenge: challenge.toString("hex"), version: 2 })).toString("base64"),
              timeout_seconds: 15, max_response_bytes: 32768 }),
            encoding: "utf8", timeout: 20000, maxBuffer: 100000,
            env: { PATH: process.env.PATH, PYTHONPATH: process.cwd(),
              ...(https ? { HTTPS_PROXY: process.env.HTTPS_PROXY || process.env.https_proxy } : {}) },
          });
          if (reply.status !== 0 || !reply.stdout) throw new Error("proof_transport_unavailable");
          const response = JSON.parse(reply.stdout);
          if (response.status !== 200 || response.headers?.["retry-after"] !== undefined) {
            snapshot.proof_http_status = response.status;
            throw new Error(response.status === 429 || response.headers?.["retry-after"] !== undefined
              ? "proof_rate_limited" : "proof_http_failure");
          }
          const proof = JSON.parse(Buffer.from(response.body_base64, "base64").toString("utf8"));
          if (!admission.verifySessionInfoProof(proof, {
            challenge, genesisHash: api.genesisHash.toU8a(), account: decodeAddress(M49.miner),
            enclaveKey: signed.offer.enclaveKey,
            modelIdentityHash: admission.modelIdentityHash(pinnedM49ProofIdentity(identity)),
          })) throw new Error("proof_invalid");
          snapshot.proof_verified = true;
        }
        phase = "final_recheck";
        const fresh = await finalizedSuppliedOffer(api, signed, M49.miner, budget);
        const freshLimits = await limitsAtFinality();
        const capacityNow = await readMinerCapacity(api, M49.miner, fresh.finalizedHash);
        const reserveFits = wrappedOpenFeePlanck !== null && wrappedTimeoutFeePlanck !== null &&
          (BigInt(wrappedOpenFeePlanck) + BigInt(wrappedTimeoutFeePlanck)) * 11n <= (available + (topUp ? V7_TOP_UP : 0n)) * 10n;
        const ready = sdkResult === "sdk_preopen_passed" && sdkPhase === "transaction_barrier" &&
          capacityNow?.fits === true && snapshot.multiplier_ok && reserveFits &&
          (!v7 || snapshot.proof_verified === true) &&
          freshLimits.valid && policyBudget(freshLimits, policy) >= budget;
        report({ status: "preopen_inspected", ...snapshot, ready,
          reserve_includes_pending_top_up: topUp, recheck_capacity_fits: capacityNow?.fits === true,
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
