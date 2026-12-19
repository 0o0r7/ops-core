// The pinned SDK only exposes onPrepared for force opens. For signed offers,
// supply a recoverable channel key without persisting any private material.
import { createHash, hkdfSync, randomUUID } from "node:crypto";
import { readFile, writeFile, unlink } from "node:fs/promises";
import { createRequire } from "node:module";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { sdkDistDirectory } from "./sdk_dist.mjs";

const dir = join(sdkDistDirectory(createRequire(import.meta.url).resolve), "compute-channel");
const original = "2d8bf26d506b8840a04ed30f48c638b13ae4d3d977d2a14fcf27931428471995";
const line = "const seed = randomAsU8a(32);";

export function adaptPinnedSource(source) {
  if (createHash("sha256").update(source).digest("hex") !== original || source.split(line).length !== 2)
    throw new Error("unreviewed_direct_session");
  // Only the channel key source changes. Keep offer verification, signatures,
  // settlement, force-mode restrictions and SDK recovery logic intact.
  return source.replace(line, `if (via !== "offer") throw new Error("offer_required");
    const seed = options.channelSeed();`);
}

export async function offerRuntime() {
  const source = adaptPinnedSource(await readFile(join(dir, "direct-session.js"), "utf8"));
  // Preserve relative imports and module identity. Never embed runtime data
  // or touch the installed entry point. The sibling contains public code only.
  const path = join(dir, "ops-offer-" + randomUUID() + ".mjs");
  await writeFile(path, source, { flag: "wx", mode: 0o600 });
  try { return await import(pathToFileURL(path).href); }
  finally { await unlink(path); }
}

export function deriveChannelSeed(root, genesis, channelId) {
  if (![root, genesis, channelId].every(v => v instanceof Uint8Array && v.length === 32))
    throw new Error("invalid_key_context");
  const info = Buffer.concat([Buffer.from("ops-core/offer-channel/sr25519/v1\0"), channelId]);
  return new Uint8Array(hkdfSync("sha256", root, genesis, info, 32));
}

// Recovery uses the finalized channel ID, even if the worker lost its offer
// file. Refuse legacy random keys, a changed delegate seed or another channel.
export async function restoreChannelKey(root, genesis, channelId, expectedPublicKey) {
  const { SessionKey, ready } = await import(pathToFileURL(join(dir, "crypto.js")).href);
  await ready();
  const seed = deriveChannelSeed(root, genesis, channelId);
  try {
    const key = SessionKey.fromSeed(seed);
    if (!Buffer.from(key.publicKey).equals(expectedPublicKey)) throw new Error("channel_key_mismatch");
    return key;
  } finally { seed.fill(0); }
}

// Read-only recovery on a replacement runner. The caller must separately
// reconcile turns, payment and settlement before any authorized continuation.
export async function recoverFinalizedKey(api, registration, root, id) {
  if (registration.network !== "testnet" || registration.genesis !== api.genesisHash.toHex()
      || !(id instanceof Uint8Array) || id.length !== 32) throw new Error("invalid_recovery_context");
  const head = await api.rpc.chain.getFinalizedHead();
  const at = await api.at(head);
  const channel = (await at.query.computeChannel.channels(id)).unwrap();
  if (channel.agent.toString() !== registration.owner || channel.state.type !== "Open")
    throw new Error("channel_not_owned_or_open");
  const height = BigInt((await api.rpc.chain.getHeader(head)).number.toString());
  if (height >= BigInt(channel.openedAt.toString()) + BigInt(channel.sla.maxDuration.toString()))
    throw new Error("channel_window_ended");
  return restoreChannelKey(root, api.genesisHash.toU8a(), id, channel.agentKey.toU8a(true));
}
