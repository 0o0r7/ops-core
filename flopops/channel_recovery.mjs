import { pathToFileURL } from "node:url";
import { readFile } from "node:fs/promises";

const genesis = "0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800";
// ChannelOpened at block 1267012, independently identified by the explorer prefix.
const legacy = "0xf480bd5bc93d6f77893cfc60e6361d14efd8d617c7f97d363db616794a29622d";

export async function assertUnusedChannel(api, id) {
  const at = await api.at(await api.rpc.chain.getFinalizedHead());
  const record = await at.query.computeChannel.channels(id);
  if (record?.isNone !== true) throw new Error("channel_reconciliation_required");
}

export async function audit(api, owner, ids) {
  if (api.genesisHash.toHex() !== genesis || new Set(ids).size !== 2 || ids.length !== 2)
    throw new Error("invalid_recovery_scope");
  const hash = await api.rpc.chain.getFinalizedHead();
  const at = await api.at(hash);
  const height = BigInt((await api.rpc.chain.getHeader(hash)).number.toString());
  const rows = [];
  const calls = [];
  let gross = 0n;
  for (const id of ids) {
    const channel = (await at.query.computeChannel.channels(id)).unwrap();
    if (channel.agent.toString() !== owner) throw new Error("owner_mismatch");
    const deadline = BigInt(channel.openedAt.toString()) + BigInt(channel.sla.maxDuration.toString());
    const row = { id, state: channel.state.type, deadline };
    rows.push(row);
    if (row.state !== "Open" || height <= deadline) continue;
    const call = api.tx.computeChannel.timeout(id);
    calls.push(call);
    row.escrow = BigInt(channel.escrow.toString());
    gross += row.escrow;
    row.fee = BigInt((await call.paymentInfo(owner)).partialFee.toString());
    row.net = row.escrow - row.fee;
  }
  const result = { height, hash: hash.toHex(), rows };
  if (calls.length === 2) {
    const fee = BigInt((await api.tx.utility.batchAll(calls).paymentInfo(owner)).partialFee.toString());
    result.batchEstimate = { gross, fee, net: gross - fee };
  }
  return result;
}

async function main() {
  const record = JSON.parse(await readFile(new URL("../state/m49-v7-reconciliation.json", import.meta.url)));
  const { ApiPromise, HttpProvider } = await import("@polkadot/api");
  const api = await ApiPromise.create({ provider: new HttpProvider("https://testnet.flop.network/", {}, 15000),
    noInitWarn: true, throwOnConnect: true });
  try {
    const report = await audit(api, record.agent_did, [record.channel_id, legacy]);
    process.stdout.write(JSON.stringify(report, (_, v) => typeof v === "bigint" ? String(v) : v) + "\n");
  } finally { await api.disconnect(); }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href)
  main().catch(() => { process.stderr.write("recovery_quote_unavailable\n"); process.exitCode = 1; });
