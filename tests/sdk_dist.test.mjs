import assert from "node:assert/strict";
import { join } from "node:path";
import test from "node:test";
import { sdkDistDirectory } from "../flopops/sdk_dist.mjs";

const dist = join("node_modules", "@flop-labs", "sdk", "dist");

test("resolves miner-admission beside dist modules when require resolves to the bundle", () => {
  const resolveModule = (specifier) => {
    assert.equal(specifier, "@flop-labs/sdk");
    return join(dist, "bundle", "index.umd.cjs");
  };
  assert.equal(join(sdkDistDirectory(resolveModule), "miner-admission.js"),
    join(dist, "miner-admission.js"));
});

test("keeps the dist directory for an unbundled entry", () => {
  assert.equal(sdkDistDirectory(() => join(dist, "index.js")), dist);
});
