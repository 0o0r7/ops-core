/*
 * One direct Testnet inference turn through the T6 session key. HTTP is bridged
 * through http_helper.py; Substrate RPC remains the pinned SDK's WebSocket API.
 */
import { spawn } from "node:child_process";
import { createRequire } from "node:module";
import { randomBytes } from "node:crypto";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { registeredPolicy, sessionMatchesPolicy, policyBudget } from "./session_policy.mjs";
import { suppliedOfferResponse, isOfferListing, verifySuppliedOfflineAll, finalizedSuppliedOffers, finalizedSuppliedOffer } from "./supplied_offer.mjs";
import { M49, v7Escrow, V7_FEE_CEILING, eligibleM49, eligibleIndependentOffer, pinnedM49ProofIdentity } from "./m49_policy.mjs";
import { sdkDistDirectory } from "./sdk_dist.mjs";
import { offerRuntime, deriveChannelSeed, restoreChannelKey } from "./offer_key.mjs";
import { assertUnusedChannel } from "./channel_recovery.mjs";
import { sessionChallengeAvailable } from "./session_challenge.mjs";
import { buildPatternRecord, recordChannelPattern } from "./channel_pattern.mjs";
import { describeSdkSupport, multiTurnEnabled, planTurns } from "./multi_turn.mjs";

const FINAL = (status, reason, extra = {}) => {
  process.stdout.write(`${JSON.stringify({ ...(process.env.FLOP_M49_OFFER_PROOF === "true" ? { admission: "signed_offer_plus_live_endpoint_proof", ...(process.env.FLOP_SUPPLIED_OFFER_PATH ? { offer_source: process.env.FLOP_INDEPENDENT === "1" ? "independent_miner_registry_verified_offline" : "supervisor_supplied_verified_offline" } : {}) } : {}), status, ...(reason ? { reason } : {}), ...extra })}\n`);
};

// Third-party libraries must never print raw responses, signer data or stack traces.
console.log = () => {};
console.info = () => {};
console.warn = () => {};
console.error = () => {};

let rateStopped = false;
async function safeFetch(input, init = {}) {
  if (process.env.FLOP_SUPPLIED_OFFER_PATH && isOfferListing(input)) {
    if (rateStopped) return new Response(null, { status: 599 });
    const fs = await import("node:fs/promises");
    const body = suppliedOfferResponse(await fs.readFile(process.env.FLOP_SUPPLIED_OFFER_PATH, "utf8"));
    // An explicitly labelled local source adapter, not a network mailbox response.
    // SDK 0.17.1 still validates signature/genesis/terms and queries nonce at finality.
    return new Response(body, { status: 200, headers: { "content-type": "application/json" } });
  }
  if (rateStopped) return Promise.resolve(new Response(null, { status: 599 }));
  return new Promise(async (resolveFetch) => {
    let child;
    let settled = false;
    let timer;
    const finish = (response) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      init.signal?.removeEventListener("abort", abort);
      resolveFetch(response);
    };
    const abort = () => {
      child?.kill("SIGKILL");
      finish(new Response(null, { status: 599 }));
    };
    if (init.signal?.aborted) return abort();
    timer = setTimeout(abort, 60_000);
    init.signal?.addEventListener("abort", abort, { once: true });
    try {
      const request = new Request(input, init);
      const body = Buffer.from(await request.arrayBuffer());
      if (settled) return;
      const spec = {
        url: request.url,
        method: request.method,
        headers: Object.fromEntries(request.headers.entries()),
        ...(body.length ? { body_base64: body.toString("base64") } : {}),
        timeout_seconds: 30,
        max_response_bytes: 1_048_576,
      };
      child = spawn(process.env.PYTHON ?? "python3", ["-m", "flopops.http_helper", "--stdio"], {
        cwd: process.cwd(), stdio: ["pipe", "pipe", "ignore"],
        env: { PATH: process.env.PATH ?? "/usr/bin:/bin", PYTHONPATH: process.cwd() },
      });
      const chunks = [];
      let total = 0;
      child.stdout.on("data", (chunk) => {
        total += chunk.length;
        if (total > 1_500_000) child.kill("SIGKILL");
        else chunks.push(chunk);
      });
      child.on("error", () => finish(new Response(null, { status: 599 })));
      child.on("close", () => {
        if (settled) return;
        try {
          const result = JSON.parse(Buffer.concat(chunks).toString("utf8"));
      if (!Number.isInteger(result.status) || typeof result.body_base64 !== "string") {
            finish(new Response(null, { status: 599 }));
            return;
          }
          if ([429, 403].includes(result.status) || result.headers?.["retry-after"]) rateStopped = true;
          const headers = new Headers(result.headers ?? {});
          const responseBody = Buffer.from(result.body_base64, "base64");
          finish(new Response(result.status === 204 ? null : responseBody,
            { status: result.status, headers }));
        } catch {
          finish(new Response(null, { status: 599 }));
        }
      });
      child.stdin.end(JSON.stringify(spec));
    } catch {
      finish(new Response(null, { status: 599 }));
    }
  });
}

globalThis.fetch = safeFetch;

const HEX_32 = /^0x[0-9a-f]{64}$/i;
const TESTNET_RPC = "wss://testnet.flop.network/";
const TESTNET_GENESIS = "0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800";
const OFFICIAL_INDEXER = "https://mailbox.testnet.flop.network";
const MAX_AD_AGE_MS = 5 * 60_000;
const CLOCK_SKEW_MS = 30_000;
const BLOCK_SCAN_LIMIT = 16;

let api;
let provider;
let stage = "configuration";
let gateFailure;
// Set only once every pre-escrow gate has passed and the open is being submitted;
// it is what the channel-pattern record classifies.
let openedWith = null;

function sameBytes(a, b) {
  return Buffer.from(a).equals(Buffer.from(b));
}

function errorReason() {
  if (stage === "configuration") return "session_configuration_invalid";
  if (stage === "chain") return "chain_identity_mismatch";
  if (stage === "session") return "session_policy_mismatch";
  if (stage === "offer") return "offer_unavailable";
  if (stage === "endpoint_ad") return "endpoint_ad_invalid";
  if (stage === "endpoint_proof") return "endpoint_proof_invalid";
  if (stage === "calibration") return "miner_not_calibrated";
  if (stage === "capacity") return "miner_capacity_unavailable";
  if (stage === "settlement") return "session_reconciliation_required";
  return "session_failed";
}

async function main() {
  const seedHex = process.env.SESSION_KEY_SEED_HEX ?? "";
  const owner = process.env.DID_WALLET_ADDRESS ?? "";
  const miner = process.env.FLOP_MINER_ACCOUNT ?? "";
  const model = process.env.FLOP_MODEL_ID ?? "";
  const adText = process.env.FLOP_ENDPOINT_AD_JSON ?? "";
  const substitute = process.env.FLOP_M49_OFFER_PROOF === "true";
  // Independent-miner extension: the miner address must equal the workflow-selected
  // candidate and the endpoint must be the operator-registry HTTPS endpoint. The
  // signed offer, endpoint proof, capacity, nonce and reserve gates below still bind
  // everything cryptographically; only the m49 miner/enclave pins are relaxed.
  const independentMiner = process.env.FLOP_INDEPENDENT_MINER ?? "";
  const independentEndpoint = process.env.FLOP_INDEPENDENT_ENDPOINT ?? "";
  const independent = substitute && process.env.FLOP_INDEPENDENT === "1";
  if (substitute && process.env.FLOP_INDEPENDENT === "1"
      && (!/^5[1-9A-HJ-NP-Za-km-z]{46,47}$/.test(independentMiner)
        || !/^https:\/\/[a-z0-9.-]+\/?$/.test(independentEndpoint)
        || independentMiner === M49.miner)) return FINAL("skipped", "independent_miner_configuration_invalid");
  const eligibleOffer = independent
    ? (offer, block, nonce, escrow) => eligibleIndependentOffer(offer, block, nonce, escrow, miner)
    : eligibleM49;
  if (!/^[0-9a-fA-F]{64}$/.test(seedHex) || !owner || !miner || !model || (!adText && !substitute)
      || adText.length > 16_384) return FINAL("skipped", "endpoint_ad_missing");

  const fs = await import("node:fs/promises");
  const original = JSON.parse(await fs.readFile("state/session-registration.json", "utf8"));
  let migration = null;
  let migrationStarted = false;
  try {
    const entries = await fs.readdir("state/session-migration");
    migrationStarted = entries.length > 0;
    if (entries.includes("registered.json")) {
      migration = JSON.parse(await fs.readFile("state/session-migration/registered.json", "utf8"));
    }
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
  }
  const policy = registeredPolicy(original, migration, migrationStarted);
  const registration = policy.registration;
  if (registration.owner !== owner) return FINAL("skipped", "session_policy_mismatch");

  const exception = substitute && process.env.FLOP_V7_FUNDED === "true";
  let suppliedSigned;
  let selectedNonce;
  let selectedEscrow;
  let suppliedCandidates = [];
  if (substitute && process.env.FLOP_SUPPLIED_OFFER_PATH) {
    stage = "offer";
    suppliedCandidates = await verifySuppliedOfflineAll(await fs.readFile(process.env.FLOP_SUPPLIED_OFFER_PATH, "utf8"));
    suppliedSigned = suppliedCandidates[0];
    selectedNonce = suppliedSigned.offer.nonce;
    selectedEscrow = exception ? v7Escrow(suppliedSigned.offer.minEscrow) : suppliedSigned.offer.minEscrow;
    if (exception) {
      const funding = JSON.parse(await fs.readFile("state/m49-v7-funding.json", "utf8"));
      const intent = JSON.parse(await fs.readFile("state/m49-attempt-v7.json", "utf8"));
      if (!process.env.GITHUB_RUN_ID || intent.run_id !== process.env.GITHUB_RUN_ID ||
          process.env.GITHUB_RUN_ATTEMPT !== "1" || intent.offer_nonce !== selectedNonce.toString() ||
          intent.escrow_planck !== selectedEscrow.toString() || funding.status !== "funded" ||
          funding.funding_run_id !== intent.run_id ||
          funding.amount_planck !== "2300000000000000000" || funding.delegate !== registration.delegate ||
          funding.owner !== owner || !HEX_32.test(funding.tx_hash)) return FINAL("skipped", "m49_policy_mismatch");
    }
    await fs.writeFile("state/m49-offline-verification-v7.json", JSON.stringify({
      offer_source: independent ? "independent_miner_registry_verified_offline" : "supervisor_supplied_verified_offline", signature_valid: true,
      sdk: "0.17.1", nonce: selectedNonce.toString(),
      chain_checks_complete: false,
    }) + "\n");
  }

  const require = createRequire(import.meta.url);
  const sdkDist = sdkDistDirectory(require.resolve);
  const internal = (path) => import(pathToFileURL(resolve(sdkDist, path)).href);
  const [apiModule, keyringModule, cryptoModule, sdk, admission, direct, directChain,
    submitters, chainModule, capacityReservation] = await Promise.all([
    import("@polkadot/api"), import("@polkadot/keyring"), import("@polkadot/util-crypto"),
    import("@flop-labs/sdk"), internal("miner-admission.js"),
    offerRuntime(), internal("compute-channel/direct-session-chain.js"),
    internal("compute-channel/flop-submitter.js"), internal("compute-channel/chain.js"),
    internal("compute-channel/capacity-reservation.js"),
  ]);
  await cryptoModule.cryptoWaitReady();
  const delegate = new keyringModule.Keyring({ type: "ed25519", ss58Format: 42 })
    .addFromSeed(Buffer.from(seedHex, "hex"));
  process.env.SESSION_KEY_SEED_HEX = "";
  if (delegate.address !== registration.delegate) return FINAL("skipped", "delegate_identity_mismatch");

  stage = "chain";
  // The RPC load balancer intermittently hands out a node whose genesisHash differs
  // from the pinned one; verify identity per connection and retry with a fresh
  // connection a bounded number of times before falling back to the HTTPS pool.
  let genesisVerified = false;
  for (let chainAttempt = 0; chainAttempt < 5 && !genesisVerified; chainAttempt++) {
    if (chainAttempt > 0) await new Promise((resolveTimer) => setTimeout(resolveTimer, 3_000));
    provider = new apiModule.WsProvider(TESTNET_RPC, false, {}, 30_000);
    api = new apiModule.ApiPromise({ provider, noInitWarn: true });
    let connectTimer;
    try {
      await Promise.race([
        (async () => {
          await provider.connect();
          await api.isReadyOrError;
        })(),
        new Promise((_, reject) => {
          connectTimer = setTimeout(() => reject(new Error("chain_connect_timeout")), 45_000);
        }),
      ]);
    } catch (error) {
      if (chainAttempt === 4) break;
      continue;
    } finally { clearTimeout(connectTimer); }
    genesisVerified = api.genesisHash.toHex().toLowerCase() === TESTNET_GENESIS;
    if (!genesisVerified && chainAttempt < 4) { try { await api.disconnect(); } catch { /* already down */ } }
  }
  if (!genesisVerified) {
    // Last resort: the HTTPS endpoint serves the same genesis from a different node
    // pool. The pre-session flow is query-only and HttpProvider emulates the
    // subscription surface the runtime needs; if even this genesis disagrees with
    // the pinned hash the attempt must stop.
    provider = new apiModule.HttpProvider("https://testnet.flop.network/");
    api = await apiModule.ApiPromise.create({ provider, noInitWarn: true });
    if (api.genesisHash.toHex().toLowerCase() !== TESTNET_GENESIS) return FINAL("skipped", "chain_identity_mismatch");
  }

  stage = "session";
  const session = await sdk.getSession(api, owner, delegate.address);
  const limits = await sdk.checkSessionLimits(api, owner, delegate.address);
  const palletName = (value) => {
    if (typeof value === "string") return value.startsWith("0x")
      ? Buffer.from(value.slice(2), "hex").toString("utf8") : value;
    if (Array.isArray(value)) return Buffer.from(value).toString("utf8");
    if (value instanceof Uint8Array) return Buffer.from(value).toString("utf8");
    return String(value);
  };
  const scope = session?.allowedPallets?.map(palletName) ?? [];
  if (!limits.valid || !sessionMatchesPolicy(session, policy) || scope.length !== 1 || scope[0] !== "ComputeChannel"
      || policyBudget(limits, policy) <= 0n || limits.circuitBreaker?.tripped) {
    return FINAL("skipped", "spend_cap_reached_or_policy_mismatch");
  }
  const spendBudget = substitute ? selectedEscrow : policyBudget(limits, policy);
  if (substitute && (miner !== (independent ? independentMiner : M49.miner) || model !== M49.model || policy.maxFlop !== "0.9"
      || spendBudget <= 0n || spendBudget > M49.maxEscrow
      || spendBudget > policyBudget(limits, policy))) return FINAL("skipped", "m49_policy_mismatch");

  // T2: the multi-turn plan is computed and reported, never silently assumed.
  // SDK 0.17.1 exposes exactly one in-channel turn, so the plan describes the
  // budget-bounded sequential sessions a claim cycle could fund; the live loop
  // itself stays operator-gated.
  let turnPlan = { enabled: false, planned: 1, reason: "flag_off", inChannelTurns: null };
  if (multiTurnEnabled()) {
    turnPlan = {
      ...planTurns({
        enabled: true, perTx: policy.perTx, dailyRemaining: limits.dailyRemaining,
        lifetimeRemaining: limits.lifetimeRemaining, escrow: spendBudget,
      }),
      inChannelTurns: null,
    };
    try {
      const source = await fs.readFile(resolve(sdkDist, "compute-channel/direct-session.js"), "utf8");
      turnPlan.inChannelTurns = describeSdkSupport(source).inChannelTurns;
    } catch { /* SDK layout changed: the evidence stays unknown */ }
  }

  let endpointAd;
  let adFields;
  const genesisBytes = api.genesisHash.toU8a();
  const minerKey = cryptoModule.decodeAddress(miner);
  if (!substitute) {
    try { endpointAd = JSON.parse(adText); }
    catch { stage = "endpoint_ad"; return FINAL("skipped", "endpoint_ad_invalid"); }
    delete process.env.FLOP_ENDPOINT_AD_JSON;
    stage = "endpoint_ad";
    adFields = admission.verifyMinerEndpointAd(endpointAd, genesisBytes);
    if (!adFields || !admission.isCanonicalEndpoint(endpointAd.endpoint)
        || Date.now() - adFields.issuedAtMs > MAX_AD_AGE_MS
        || adFields.issuedAtMs - Date.now() > CLOCK_SKEW_MS) return FINAL("skipped", "endpoint_ad_stale_or_invalid");
    if (!sameBytes(adFields.account, minerKey)) return FINAL("skipped", "miner_identity_mismatch");
  }

  stage = "offer";
  const options = {
    api, signer: delegate, miner, model, maxFlop: spendBudget, maxTokens: substitute ? 32 : 16,
    maxDurationSeconds: 1200, via: "offer", endpoint: substitute ? (independent ? independentEndpoint : M49.endpoint) : adFields.endpoint,
    indexerUrl: OFFICIAL_INDEXER, maxFeeMultiplierRaw: exception ? V7_FEE_CEILING : substitute ? BigInt(process.env.FLOP_FEE_CEILING_RAW ?? "50000000000000000000") : 5_000_000_000_000_000_000n,
  };
  const runtime = await directChain.createDirectSessionRuntime(options);
  const identity = await runtime.resolveIdentity();
  const query = { api, indexerUrl: OFFICIAL_INDEXER, miner,
    modelHash: identity.modelHash, precision: identity.precision, maxFlop: spendBudget };
  const verifiedOffers = substitute ? await finalizedSuppliedOffers(api, suppliedCandidates, miner, spendBudget, eligibleOffer,
      exception ? (minimum) => v7Escrow(minimum) : null) : null;
  if (substitute) {
    suppliedSigned = verifiedOffers.signed;
    selectedNonce = suppliedSigned.offer.nonce;
    selectedEscrow = verifiedOffers.escrowPlanck;
    if (exception) {
      const intentPath = "state/m49-attempt-v7.json";
      const intent = JSON.parse(await fs.readFile(intentPath, "utf8"));
      if (intent.offer_nonce !== selectedNonce.toString() || intent.escrow_planck !== selectedEscrow.toString()) {
        const rewritten = { ...intent,
          offer_nonce: selectedNonce.toString(), escrow_planck: selectedEscrow.toString(),
          original_offer_nonce: intent.offer_nonce, original_escrow_planck: intent.escrow_planck,
          nonce_reselected: "runner selected the first on-chain-unused candidate before any transaction" };
        await fs.writeFile(intentPath, JSON.stringify(rewritten) + "\n");
      }
    }
  }
  const offers = substitute ? verifiedOffers.offers : await runtime.offers(identity);
  const offerEntry = offers.find(({ offer }) => !offer.forward
      && direct.sameSessionAccount(offer.miner, miner)
      && (substitute ? eligibleOffer(offer, verifiedOffers.finalizedBlock, selectedNonce, selectedEscrow)
        : sameBytes(offer.enclaveKey, adFields.enclaveKey))
      && sameBytes(offer.modelHash, identity.modelHash)
      && offer.precision === identity.precision
      && offer.minEscrow <= spendBudget
      && offer.maxDuration >= runtime.maxDuration);
  if (!offerEntry) return FINAL("skipped", "no_matching_signed_offer");
  if (substitute) {
    await fs.writeFile("state/m49-chain-verification-v7.json", JSON.stringify({
      offer_source: independent ? "independent_miner_registry_verified_offline" : "supervisor_supplied_verified_offline", signature_valid: true,
      chain_checks_complete: true, finalized_block: verifiedOffers.finalizedBlock.toString(),
      finalized_hash: verifiedOffers.finalizedHash, nonce_unspent: true,
      expiry_margin_blocks: (offerEntry.offer.expiry - verifiedOffers.finalizedBlock).toString(),
      nonce: selectedNonce.toString(), sdk: "0.17.1",
    }) + "\n");
  }
  if (substitute) {
    adFields = { endpoint: independent ? independentEndpoint : M49.endpoint, account: minerKey, enclaveKey: offerEntry.offer.enclaveKey,
      modelIdentityHash: admission.modelIdentityHash(pinnedM49ProofIdentity(identity)), issuedAtMs: Date.now() };
  }

  stage = "endpoint_proof";
  const challenge = randomBytes(32);
  let proof;
  try {
    proof = await admission.fetchSessionInfoProof(adFields.endpoint, challenge, safeFetch, 2);
  } catch (error) {
    return FINAL("skipped", rateStopped ? "rate_limited" : "endpoint_unreachable",
      /^info proof refused: HTTP [0-9]{3}$/.test(error?.message ?? "") ? { sdk_error: error.message } : {});
  }
  const verified = admission.verifySessionInfoProof(proof, {
    challenge, genesisHash: genesisBytes, account: adFields.account,
    enclaveKey: adFields.enclaveKey, modelIdentityHash: adFields.modelIdentityHash,
  });
  if (!verified) return FINAL("skipped", "endpoint_proof_invalid");
  const proofVerifiedAtMs = Date.now();
  const served = verified.modelIdentity;
  if (!sameBytes(served.modelHash, identity.modelHash)
      || !sameBytes(served.measuredRoot, identity.measuredRoot)
      || !sameBytes(served.decodePolicyHash, identity.decodePolicyHash)
      || served.precision !== identity.precision
      || served.registryModel !== identity.registryModel
      || served.registryVersion !== identity.registryVersion
      || served.requestedSlug !== identity.requestedSlug
      || (substitute && served.backendModelName !== M49.backendModelName)
      || !sameBytes(admission.modelIdentityHash(served), adFields.modelIdentityHash)) {
    return FINAL("skipped", "model_identity_mismatch");
  }

  // Exercise the same bridge as runtime.info before paying the open fee.
  // Discard this challenge. The SDK obtains its own after finalization.
  if (!await sessionChallengeAvailable(adFields.endpoint, safeFetch)) {
    return FINAL("skipped", rateStopped ? "rate_limited" : "session_challenge_unavailable");
  }
  stage = "calibration";
  if (!await runtime.minerCalibrated()) return FINAL("skipped", "miner_not_calibrated");
  if (substitute) {
    stage = "capacity";
    const capacity = await capacityReservation.readMinerCapacity(api, miner);
    if (!capacity?.fits) return FINAL("skipped", "miner_capacity_unavailable");
  }

  stage = "settlement";
  const baseRuntime = runtime;
  const { ComputeChannelChainClient } = chainModule;
  const { SessionChainSubmitter } = submitters;
  baseRuntime.agentAddress = owner;
  baseRuntime.chain = new ComputeChannelChainClient(
    new SessionChainSubmitter(api, delegate, owner, true),
  );
  baseRuntime.offers = async () => [offerEntry];
  const { channelIdV1 } = await internal("compute-channel/transcript.js");
  const channelId = channelIdV1(genesisBytes, cryptoModule.decodeAddress(owner), minerKey, offerEntry.offer.nonce);
  const channelSeed = () => {
    const root = Buffer.from(seedHex, "hex");
    try { return deriveChannelSeed(root, genesisBytes, channelId); }
    finally { root.fill(0); }
  };
  options.beforeOpen = async (method, args) => {
    if (Date.now() - adFields.issuedAtMs > MAX_AD_AGE_MS
        || Date.now() - proofVerifiedAtMs > 60_000) {
      gateFailure = "admission_evidence_expired";
      throw new Error(gateFailure);
    }
    if (!["openChannelWithOffer", "openChannelWithProfiledOffer"].includes(method)) {
      gateFailure = "signed_offer_required";
      throw new Error("signed_offer_required");
    }
    const escrow = BigInt(String(args[5]));
    if (rateStopped) { gateFailure = "rate_limited"; throw new Error(gateFailure); }
    if (substitute) {
      const fresh = await finalizedSuppliedOffers(api, [suppliedSigned], miner, selectedEscrow, eligibleOffer,
        exception ? (minimum) => v7Escrow(minimum) : null);
      if (exception) {
        const at = await api.at(fresh.finalizedHash);
        const account = await at.query.system.account(owner);
        const ownerFloor = BigInt(process.env.FLOP_OWNER_RESERVE_FLOOR_PLANCK ?? "3725000000000000000");
        if (BigInt(account.data.free.toString()) < ownerFloor + escrow ||
            !account.data.frozen.isZero()) {
          gateFailure = "owner_reserve_insufficient";
          throw new Error(gateFailure);
        }
      }
      const same = fresh.offers.find(entry => eligibleOffer(entry.offer, fresh.finalizedBlock, selectedNonce, selectedEscrow)
        && sameBytes(entry.minerSignature, offerEntry.minerSignature));
      if (!same || escrow !== selectedEscrow) {
        gateFailure = "offer_changed_or_unavailable"; throw new Error(gateFailure);
      }
      const capacity = await capacityReservation.readMinerCapacity(api, miner);
      if (!capacity?.fits) {
        gateFailure = "miner_capacity_unavailable";
        throw new Error(gateFailure);
      }
      // The delegate pays both the open fee and a possible timeout recovery.
      // Quote the exact session-wrapped calls before any escrow transaction.
      const feeSubmitter = new SessionChainSubmitter(api, delegate, owner, true);
      const wrappedOpen = await feeSubmitter.wrap("computeChannel", method, args);
      const wrappedTimeout = await feeSubmitter.wrap("computeChannel", "timeout", [Buffer.alloc(32)]);
      const [openInfo, timeoutInfo, accountInfo] = await Promise.all([
        wrappedOpen.paymentInfo(delegate.address), wrappedTimeout.paymentInfo(delegate.address),
        api.query.system.account(delegate.address),
      ]);
      const reserve = BigInt(openInfo.partialFee.toString()) + BigInt(timeoutInfo.partialFee.toString());
      const free = BigInt(accountInfo.data.free.toString());
      const existential = BigInt(api.consts.balances.existentialDeposit.toString());
      console.log("GATE|reserve=" + reserve.toString() + "|free=" + free.toString()
        + "|existential=" + existential.toString()
        + "|open_partial=" + openInfo.partialFee.toString()
        + "|timeout_partial=" + timeoutInfo.partialFee.toString());
      if (free <= existential || reserve * 11n > (free - existential) * 10n) {
        gateFailure = "network_fee_recovery_reserve_insufficient";
        throw new Error(gateFailure);
      }
    }
    // Reconstruct the SDK channel ID even after a worker restart. Never
    // submit another open for an existing channel, including closed ones.
    try {
      await assertUnusedChannel(api, channelId);
      const root = Buffer.from(seedHex, "hex");
      try { await restoreChannelKey(root, genesisBytes, channelId, args[4]); }
      finally { root.fill(0); }
    } catch {
      gateFailure = "channel_reconciliation_required";
      throw new Error(gateFailure);
    }
    const freshSession = await sdk.getSession(api, owner, delegate.address);
    const freshLimits = await sdk.checkSessionLimits(api, owner, delegate.address);
    if (!freshLimits.valid || !sessionMatchesPolicy(freshSession, policy) || (escrow <= 0n || escrow > policyBudget(freshLimits, policy))
        || freshLimits.circuitBreaker?.tripped) {
      gateFailure = "session_budget_unavailable";
      throw new Error(gateFailure);
    }
    if (substitute) {
      const fs = await import("node:fs/promises");
      await fs.writeFile("state/m49-pre-escrow-v7.json", JSON.stringify({
        admission: "signed_offer_plus_live_endpoint_proof",
        ...(process.env.FLOP_SUPPLIED_OFFER_PATH ? { offer_source: independent ? "independent_miner_registry_verified_offline" : "supervisor_supplied_verified_offline" } : {}), miner, model,
        offer_nonce: selectedNonce.toString(), escrow_planck: escrow.toString(),
        policy_per_tx: policy.perTx.toString(), policy_daily: policy.daily.toString(),
        policy_lifetime: policy.sessionCap.toString(), gates_verified: true,
      }) + "\n");
    }
    openedWith = method;
  };
  // T5: classify this attempt's channel path and outcome into our own sample set.
  // Best-effort only; the record never changes the settlement result.
  const patternOutcome = (outcome, extra = {}) => recordChannelPattern(buildPatternRecord({
    method: openedWith, outcome, offerNonce: selectedNonce, miner,
    escrowPlanck: selectedEscrow, ...extra,
  }));
  let result;
  try {
    result = await direct.runDirectSession({
      ...options, channelSeed,
      prompt: substitute ? "Say hello." : "Reply with exactly: FLOP Testnet session check.",
    }, baseRuntime);
  } catch (error) {
    // The open may already be on-chain: an unknown outcome is not a failure.
    if (HEX_32.test(error?.txHash ?? "")) await patternOutcome("unknown", { txHash: error.txHash });
    else await patternOutcome("failed");
    throw error;
  }
  if (!result.settlement?.cooperative || !HEX_32.test(result.settleTx)) {
    await patternOutcome("unknown",
      HEX_32.test(result.settleTx ?? "") ? { txHash: result.settleTx } : {});
    return FINAL("unknown", "settlement_evidence_unknown",
      HEX_32.test(result.settleTx ?? "") ? { tx_hash: result.settleTx } : {});
  }
  const block = await findFinalizedBlock(api, result.settleTx);
  if (block === null) {
    await patternOutcome("unknown", { txHash: result.settleTx });
    return FINAL("unknown", "settlement_block_not_found", { tx_hash: result.settleTx });
  }
  await patternOutcome("settled", { txHash: result.settleTx, blockNumber: block });
  return FINAL("settled", null, {
    tx_hash: result.settleTx,
    block_number: block,
    miner,
    max_flop: policy.maxFlop,
    ...(substitute ? { admission: "signed_offer_plus_live_endpoint_proof", offer_nonce: selectedNonce.toString(), escrow_planck: selectedEscrow.toString() } : {}),
    miner_paid_planck: result.settlement.minerPaid.toString(),
    burned_planck: result.settlement.burned.toString(),
    ...(turnPlan.enabled ? {
      turns_planned: turnPlan.planned, turns_reason: turnPlan.reason,
      turns_in_channel: turnPlan.inChannelTurns,
    } : {}),
  });
}

async function findFinalizedBlock(chainApi, txHash) {
  const head = await chainApi.rpc.chain.getFinalizedHead();
  const height = BigInt((await chainApi.rpc.chain.getHeader(head)).number.toString());
  const start = height > BigInt(BLOCK_SCAN_LIMIT) ? height - BigInt(BLOCK_SCAN_LIMIT) : 0n;
  for (let first = height; first >= start; first -= 1n) {
    const hash = await chainApi.rpc.chain.getBlockHash(first.toString());
    const block = await chainApi.rpc.chain.getBlock(hash);
    if (block.block.extrinsics.some((extrinsic) => extrinsic.hash.toHex() === txHash)) return Number(first);
  }
  return null;
}

main().catch((error) => FINAL(gateFailure ? "skipped" : stage === "settlement" ? "unknown" : "skipped",
  rateStopped ? "rate_limited" : gateFailure ?? errorReason(), {
    ...(typeof error?.message === "string" && /^(info proof refused: HTTP [0-9]{3}|session offer discovery HTTP [0-9]{3}; check that this indexer serves GET \/api\/session-offers|chain_connect_timeout|supplied_offer_terms_or_expiry_invalid|supplied_offer_runtime_terms_invalid|supplied_offer_nonce_used|supplied_offer_nonce_unknown|supplied_offer_signature_invalid|supplied_offer_nonce_missing_or_duplicate)$/.test(error.message)
      ? { sdk_error: error.message } : {}),
    ...(HEX_32.test(error?.txHash ?? "") ? { tx_hash: error.txHash } : {}),
  })).finally(async () => {
  process.env.SESSION_KEY_SEED_HEX = "";
  try { if (api) await api.disconnect(); else await provider?.disconnect(); } catch { /* Sanitized final output is already emitted. */ }
});
