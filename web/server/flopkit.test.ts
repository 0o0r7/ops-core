import { afterEach, describe, expect, it, vi } from "vitest";
import { parseRooms, readFlopKitStatus } from "./flopkit";

afterEach(() => vi.unstubAllEnvs());

describe("FlopKit room discovery adapter", () => {
  it("parses live room counts and room rows from the CLI JSON envelope", () => {
    const payload = JSON.stringify({
      rooms: `# 50 of 11767 rooms (cap 300000, 1.4G of 5.0G stored), newest first
/r/lobby                    seq 156403573     5.3M  0s ago
/r/technocore              seq 22639721      8.4M  2s ago  · Public protocol room`,
    });

    const result = parseRooms(payload);

    expect(result.roomCount).toBe(11767);
    expect(result.rooms).toHaveLength(2);
    expect(result.rooms[0]).toMatchObject({ name: "/r/lobby", seq: "156403573", age: "0s ago" });
    expect(result.rooms[1]).toMatchObject({ name: "/r/technocore", topic: "Public protocol room" });
  });

  it("returns an empty room list when the server response has no room rows", () => {
    const result = parseRooms(JSON.stringify({ rooms: "# !! UNTRUSTED NAMES — no public rooms" }));
    expect(result.roomCount).toBeNull();
    expect(result.rooms).toEqual([]);
  });
});

describe("identity configuration boundary", () => {
  it("does not imply an active identity when no CLI or DID is configured", async () => {
    vi.stubEnv("FLOPKIT_BIN", "");
    vi.stubEnv("FLOPKIT_PUBLIC_DID", "");
    const result = await readFlopKitStatus();
    expect(result).toMatchObject({
      connected: false, publicDid: null,
      error: "FlopKit CLI is not configured on this server.",
    });
  });

  it("rejects malformed public DID metadata without touching a signing key", async () => {
    vi.stubEnv("FLOPKIT_BIN", "");
    vi.stubEnv("FLOPKIT_PUBLIC_DID", "not-a-did");
    expect((await readFlopKitStatus()).publicDid).toBeNull();
  });
});
