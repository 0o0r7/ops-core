import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { sdkDistDirectory } from "../flopops/sdk_dist.mjs";

test("pinned SDK rejects the observed fully reserved m49 capacity", async () => {
  const directory = sdkDistDirectory(createRequire(new URL("../flopops/package.json", import.meta.url)).resolve);
  const { minerCapacity } = await import(pathToFileURL(resolve(directory,
    "compute-channel/capacity-reservation.js")).href);
  const state = {
    block: 1_563_046n,
    cap: { capGflopsPerSec: 76_974n, acceptedAt: 1_268_104n },
    leaseBlocks: 604_800n,
    rate: 4_276n,
    reservations: Array.from({ length: 18 }, () => ({
      rateGnPerSec: 4_276n, lapsesAt: 1_563_100n,
    })),
    maxReservations: 64,
  };
  const full = minerCapacity(state);
  assert.equal(full.fits, false);
  assert.equal(full.reason, "fully_reserved");
  assert.equal(full.free, 6n);
  assert.equal(minerCapacity({ ...state, reservations: state.reservations.slice(1) }).fits, true);
});
