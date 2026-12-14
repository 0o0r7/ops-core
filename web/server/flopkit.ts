import { execFile } from "node:child_process";
import { promisify } from "node:util";

const execFileAsync = promisify(execFile);

// Identity is configured through the deployment environment; this module never loads a key.

export type FlopKitRoom = {
  name: string;
  seq?: string;
  size?: string;
  age?: string;
  topic?: string;
};

export type FlopKitStatus = {
  connected: boolean;
  mode: "read-only";
  endpoint: string;
  sdkPath: string;
  publicDid: string | null;
  checkedAt: number;
  roomCount: number | null;
  rooms: FlopKitRoom[];
  evidence: string[];
  error: string | null;
};

export function parseRooms(payload: string): { roomCount: number | null; rooms: FlopKitRoom[] } {
  const parsed = JSON.parse(payload) as { rooms?: string };
  const text = parsed.rooms ?? "";
  const countMatch = text.match(/#\s+\d+\s+of\s+([\d,]+)\s+rooms/);
  const roomCount = countMatch ? Number(countMatch[1].replaceAll(",", "")) : null;
  const rooms = text
    .split("\n")
    .filter((line) => line.trim().startsWith("/r/"))
    .slice(0, 12)
    .map((line) => {
      const match = line.match(/^(\/r\/\S+)\s+seq\s+(\d+)\s+(\S+)\s+(\S+\s+\S+)(?:\s+·\s+(.*))?$/);
      return match
        ? { name: match[1], seq: match[2], size: match[3], age: match[4], topic: match[5] }
        : { name: line.trim() };
    });
  return { roomCount, rooms };
}

export async function readFlopKitStatus(): Promise<FlopKitStatus> {
  const checkedAt = Date.now();
  const sdkPath = process.env.FLOPKIT_BIN?.trim() ?? "";
  const endpoint = process.env.FLOPKIT_BASE_URL ?? "https://technocore.chat";
  const didCandidate = process.env.FLOPKIT_PUBLIC_DID?.trim() ?? "";
  const publicDid = /^did:key:z[1-9A-HJ-NP-Za-km-z]{40,80}$/.test(didCandidate) ? didCandidate : null;

  if (!sdkPath) {
    return {
      connected: false, mode: "read-only", endpoint, sdkPath, publicDid,
      checkedAt, roomCount: null, rooms: [],
      evidence: ["FlopKit CLI not configured", "no signed write executed"],
      error: "FlopKit CLI is not configured on this server.",
    };
  }

  try {
    const { stdout } = await execFileAsync(sdkPath, ["rooms"], {
      cwd: process.env.FLOPKIT_WORKDIR || undefined,
      env: { ...process.env, FLOPKIT_BASE_URL: endpoint, FLOPKIT_TIMEOUT: "10", FLOPKIT_RETRIES: "1" },
      timeout: 15_000,
      maxBuffer: 2 * 1024 * 1024,
    });
    const { roomCount, rooms } = parseRooms(stdout);
    return {
      connected: true,
      mode: "read-only",
      endpoint,
      sdkPath,
      publicDid,
      checkedAt,
      roomCount,
      rooms,
      evidence: ["flopkit rooms completed", "public room discovery response parsed", "no signed write executed"],
      error: null,
    };
  } catch {
    // CLI errors can include local paths or credentials. Keep raw errors out of the API and ledger.
    const message = "Public room probe failed; check the server logs and CLI configuration.";
    return {
      connected: false,
      mode: "read-only",
      endpoint,
      sdkPath,
      publicDid,
      checkedAt,
      roomCount: null,
      rooms: [],
      evidence: ["read-only probe attempted", "no signed write executed"],
      error: message,
    };
  }
}
