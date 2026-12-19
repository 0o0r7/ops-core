import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { sdkDistDirectory } from "../flopops/sdk_dist.mjs";
import { sessionChallengeAvailable } from "../flopops/session_challenge.mjs";

test("require the miner authentication handshake before escrow", async () => {
  const challenge = "ab".repeat(32);
  for (const [status, value, retry, expected] of [
    [401, challenge, false, true], [401, "", false, false],
    [401, challenge, true, false], [401, "bad", false, false],
    [200, challenge, false, false], [429, challenge, false, false],
  ]) {
    let calls = 0;
    const result = await sessionChallengeAvailable("https://example.org/", async (url, init) => {
      calls++;
      assert.equal(url, "https://example.org/session/info");
      assert.equal(init.redirect, "error");
      assert.equal(init.headers, undefined);
      return new Response(null, {status, headers: {
        "x-flop-session-challenge": value, ...(retry ? {"retry-after": "5"} : {}),
      }});
    });
    assert.equal(result, expected);
    assert.equal(calls, 1);
  }
});

test("pinned runtime needs a fresh challenge to issue its signed info request", async (t) => {
  const dir = sdkDistDirectory(createRequire(new URL("../flopops/package.json", import.meta.url)).resolve);
  const { createDirectSessionRuntime } = await import(pathToFileURL(resolve(dir,
    "compute-channel/direct-session-chain.js")).href);
  const api = {
    registry: { createType: (_, value) => value },
    genesisHash: { toU8a: () => new Uint8Array(32) },
    rpc: { chain: { getFinalizedHead: async () => "head", getHeader: async () => ({ number: 1 }) } },
    at: async () => ({ consts: { babe: { expectedBlockTime: 1000 }, computeChannel: { basePerTurn: 1 } } }),
  };
  const runtime = await createDirectSessionRuntime({ api, endpoint: "https://example.org", signer: {} });
  const key = { sign: () => new Uint8Array(64) };
  const id = new Uint8Array(32);
  const fresh = "cd".repeat(32);
  let challenge;
  let sent;
  t.mock.method(globalThis, "fetch", async (url, init) => {
    assert.equal(url, "https://example.org/session/info");
    if (init.headers) {
      sent = init.headers;
      return new Response(null, {status: 418});
    }
    return new Response(null, {status: 401, headers: challenge ? {"x-flop-session-challenge": challenge} : {}});
  });
  await assert.rejects(runtime.info(id, key), /did not advertise a session authentication challenge/);
  assert.equal(sent, undefined);
  challenge = fresh;
  await assert.rejects(runtime.info(id, key), /418/);
  assert.equal(sent["x-flop-challenge"], fresh);
  assert.ok(sent["x-flop-signature"]);
});
