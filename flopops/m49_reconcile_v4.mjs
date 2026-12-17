// Finalized, read-only reconciliation of one m49 offer attempt.
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { readFile } from "node:fs/promises";
import { M49 } from "./m49_policy.mjs";
import { sdkDistDirectory } from "./sdk_dist.mjs";

const report = data => process.stdout.write(`${JSON.stringify(data)}\n`);
const intent = JSON.parse(await readFile("state/m49-attempt-v4.json", "utf8"));
if (intent.offer_nonce !== "16770912424735912333"
    || intent.escrow_planck !== "470000000000000000") {
  report({ status: "intent_mismatch" });
  process.exit(0);
}
const [{ ApiPromise, WsProvider }, { decodeAddress, cryptoWaitReady }] = await Promise.all([
  import("@polkadot/api"), import("@polkadot/util-crypto"),
]);
await cryptoWaitReady();
const directory = sdkDistDirectory(createRequire(import.meta.url).resolve);
const { channelIdV1 } = await import(pathToFileURL(resolve(directory, "compute-channel/transcript.js")).href);
const provider = new WsProvider("wss://testnet.flop.network/", false, {}, 30000);
const api = new ApiPromise({ provider, noInitWarn: true });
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
  if (api.genesisHash.toHex().toLowerCase()
      !== "0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800") {
    report({ status: "genesis_mismatch" });
    process.exitCode = 1;
  } else {
    const head = await api.rpc.chain.getFinalizedHead();
    const [at, header] = await Promise.all([api.at(head), api.rpc.chain.getHeader(head)]);
    const owner = "5CvpfskrK48MtfqmH1NQnXHfGWTRBM8Vwo4YzCkQwvKuEbfq";
    const channelId = channelIdV1(api.genesisHash.toU8a(), decodeAddress(owner),
      decodeAddress(M49.miner), BigInt(intent.offer_nonce));
    const delegate = "5Es3Efg7WcuH3hz6ifaACTd5dwqLztaQspbTL7p55HqyJ4r9";
    const [used, channel, ownerAccount, delegateAccount] = await Promise.all([
      at.query.computeChannel.usedOfferNonces(M49.miner, intent.offer_nonce),
      at.query.computeChannel.channels(channelId),
      at.query.system.account(owner),
      at.query.system.account(delegate),
    ]);
    const feeQuery = at.query.transactionPayment?.nextFeeMultiplier;
    const feeMultiplier = typeof feeQuery === "function" ? (await feeQuery()).toString() : null;
    let transferFeePlanck = null;
    try {
      const transfer = api.tx.balances?.transferKeepAlive?.(delegate, "2000000000000000000");
      if (transfer) transferFeePlanck = (await transfer.paymentInfo(owner)).partialFee.toString();
    } catch { /* A missing transfer quote is reported as null. */ }
    const channelValue = channel.isSome ? channel.unwrap() : null;
    report({ status: "finalized_read", finalized_block: header.number.toString(),
      nonce_used: used.isSome, channel_present: channel.isSome,
      fee_multiplier_raw: feeMultiplier,
      owner_free_planck: ownerAccount.data.free.toString(),
      delegate_free_planck: delegateAccount.data.free.toString(),
      delegate_funding_quote_amount_planck: "2000000000000000000",
      delegate_funding_fee_estimate_planck: transferFeePlanck,
      existential_deposit_planck: api.consts.balances?.existentialDeposit?.toString() ?? null,
      runtime_spec_version: api.runtimeVersion.specVersion.toString(),
      channel_phase: channelValue?.get?.("phase")?.toString()
        ?? channelValue?.phase?.toString() ?? null });
  }
} catch { report({ status: "chain_read_unavailable" }); process.exitCode = 1; }
finally { await api.disconnect().catch(() => {}); }
