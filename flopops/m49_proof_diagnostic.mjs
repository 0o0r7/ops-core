// One bounded, non-transactional challenge to isolate the m49 proof gate.
import { spawnSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { M49 } from "./m49_policy.mjs";
import { sdkDistDirectory } from "./sdk_dist.mjs";

const report = fields => process.stdout.write(`${JSON.stringify(fields)}\n`);
const hex = value => typeof value === "string" && /^(?:0x)?[0-9a-f]+$/i.test(value)
  ? value.replace(/^0x/i, "").toLowerCase() : "";
const bytes = value => Buffer.from(hex(value), "hex");
const same = (a, b) => Buffer.from(a).equals(Buffer.from(b));
const publicModelName = value => typeof value === "string" && /^[A-Za-z0-9._/-]{1,128}$/.test(value)
  ? value : "invalid_format";
const challenge = randomBytes(32);
const body = Buffer.from(JSON.stringify({ challenge: challenge.toString("hex"), version: 2 }));
const transport = spawnSync("python3", ["-m", "flopops.http_helper", "--stdio"], {
  input: JSON.stringify({ url: `${M49.endpoint}/session/info-proof`, method: "POST",
    headers: { "content-type": "application/json" }, body_base64: body.toString("base64"),
    timeout_seconds: 25, max_response_bytes: 32768 }),
  encoding: "utf8", timeout: 30000, maxBuffer: 100000,
});
if (transport.error || !transport.stdout) {
  report({ status: "transport_unavailable" });
  process.exit(0);
}
let response;
try { response = JSON.parse(transport.stdout); }
catch { report({ status: "transport_invalid" }); process.exit(0); }
if (response.status !== 200) {
  report({ status: "proof_http_failure", http_status: response.status ?? null,
    retry_after_present: Boolean(response.headers?.["retry-after"]) });
  process.exit(0);
}
let proof;
try { proof = JSON.parse(Buffer.from(response.body_base64, "base64").toString("utf8")); }
catch { report({ status: "proof_json_invalid" }); process.exit(0); }
const wire = proof.model_identity;
if (!wire || !["model_hash", "decode_policy_hash", "measured_root"].every(k => hex(wire[k]).length === 64)) {
  report({ status: "proof_identity_invalid" });
  process.exit(0);
}
const identity = {
  requestedSlug: wire.requested_slug, registryModel: wire.registry_model,
  registryVersion: wire.registry_version, modelHash: bytes(wire.model_hash),
  precision: wire.precision, decodePolicyHash: bytes(wire.decode_policy_hash),
  measuredRoot: bytes(wire.measured_root), backendModelName: wire.backend_model_name,
};
const directory = sdkDistDirectory(createRequire(import.meta.url).resolve);
const admission = await import(pathToFileURL(resolve(directory, "miner-admission.js")).href);
const directChain = await import(pathToFileURL(resolve(directory, "compute-channel/direct-session-chain.js")).href);
const [{ ApiPromise, WsProvider }, { decodeAddress, cryptoWaitReady }] = await Promise.all([
  import("@polkadot/api"), import("@polkadot/util-crypto"),
]);
await cryptoWaitReady();
const expected = {
  challenge,
  genesisHash: Buffer.from("918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800", "hex"),
  account: decodeAddress(M49.miner), enclaveKey: Buffer.from(M49.enclaveKey, "hex"),
  modelIdentityHash: admission.modelIdentityHash(identity),
};
const result = {
  status: "proof_inspected", ready: proof.ready === true,
  genesis_match: hex(proof.genesis_hash) === expected.genesisHash.toString("hex"),
  account_match: hex(proof.account_id) === Buffer.from(expected.account).toString("hex"),
  enclave_match: hex(proof.enclave_key) === expected.enclaveKey.toString("hex"),
  self_signature_valid: Boolean(admission.verifySessionInfoProof(proof, expected)),
  authenticated_unready: admission.isAuthenticatedUnreadySessionInfoProof(proof, expected),
  model_hash_match: hex(wire.model_hash) === M49.modelHash,
  precision_match: wire.precision === 2,
};
const provider = new WsProvider("wss://testnet.flop.network/", false, {}, 30000);
const api = new ApiPromise({ provider, noInitWarn: true });
try {
  await provider.connect();
  await api.isReadyOrError;
  const runtime = await directChain.createDirectSessionRuntime({ api, signer: { address: M49.miner },
    miner: M49.miner, model: M49.model, maxFlop: 470000000000000000n,
    maxDurationSeconds: 1200, endpoint: M49.endpoint });
  const registry = await runtime.resolveIdentity();
  result.registry_identity_match = same(admission.modelIdentityHash(identity), admission.modelIdentityHash(registry));
  result.backend_model_names = {
    endpoint: publicModelName(identity.backendModelName),
    registry: publicModelName(registry.backendModelName),
  };
  result.registry_fields = Object.fromEntries([
    ["requested_slug", identity.requestedSlug === registry.requestedSlug],
    ["registry_model", identity.registryModel === registry.registryModel],
    ["registry_version", identity.registryVersion === registry.registryVersion],
    ["model_hash", same(identity.modelHash, registry.modelHash)],
    ["precision", identity.precision === registry.precision],
    ["decode_policy_hash", same(identity.decodePolicyHash, registry.decodePolicyHash)],
    ["measured_root", same(identity.measuredRoot, registry.measuredRoot)],
    ["backend_model_name", identity.backendModelName === registry.backendModelName],
  ]);
} catch { result.registry_read = "unavailable"; }
finally { await api.disconnect().catch(() => {}); }
report(result);
