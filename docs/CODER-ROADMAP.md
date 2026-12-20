# Coder roadmap — settled agent participation

Work order for a coder agent. Not a signature policy. A signed write still needs `AGENTS.md` and `docs/SESSION-KEY-POLICY.md`. Do not commit secrets, keystores, seeds, or raw RPC bodies.

## Checkpoint — read 2026-12-19, finalized head 1,664,109

Re-read the chain before acting. This is what was true at that head on genesis `0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800`:

| Account | Free test FLOP | Reserved | Nonce | Agent voucher asset |
| --- | --- | --- | --- | --- |
| Owner `5CvpfskrK48MtfqmH1NQnXHfGWTRBM8Vwo4YzCkQwvKuEbfq` | 4.155356240369506 | 0 | 13 | 0.9 |
| Delegate `5Es3Efg7WcuH3hz6ifaACTd5dwqLztaQspbTL7p55HqyJ4r9` | 1.8925667833668895 | 0 | 2 | 0 |

The owner free balance is exactly the 2026-12-17 free balance, minus the finalized 2.3 FLOP delegate funding, minus that transfer's 0.220632445745 FLOP fee, minus the 0.5 FLOP v7 escrow. Nothing else has left the owner. The voucher asset is still 0.9. No new settlement.

Two channel records are still present:

- Legacy `0xf480bd5bc93d6f77893cfc60e6361d14efd8d617c7f97d363db616794a29622d`, opened 2026-12-11, storage still holds 0.9 FLOP.
- v7 `0x80059828fe973d3a805068f62ba2f0f037f136758cb909db53b4658fc5f12069`, opened at finalized block 1,643,671 to miner `5GCF2LAo9vMACkhgSCyvQfvJCwJhS4bdf1gzJnwehSv68GbR`. Storage still holds 0.5 FLOP. Offer nonce `3571539856496211129` must not be replayed. Record: `state/m49-v7-reconciliation.json`.

The v7 open succeeded (`ChannelOpened`, `OfferAccepted`, `ExtrinsicSuccess`). The runner was then killed at 600s. The channel key for that process was ephemeral. `flopops/offer_key.mjs` can restore a later offer key only while the channel is still `Open` and the finalized head is **before** `openedAt + maxDuration`. That window has already ended, so the v7 session cannot be finished. Expiry does not refund. Only an explicit `ComputeChannel.timeout` does, and the last quote in that state file put the owner-signed fee near 1.36 FLOP against a 0.5 FLOP escrow (net loss). Quote again with `flopops/channel_recovery.mjs` before anyone signs a timeout. Do not open a third channel to "replace" these two.

The delegate paid 1.36494294775 FLOP for the v7 open. Its remaining free balance does not fund another open plus a recovery at that fee size. Do not top it up to retry.

## Goal

One DID. One owner wallet. One delegate. Weight, if any, is a **settled** inference payment to an independent miner. The published 1.2 billion agent pool is a draft. Do not print an estimated payout.

## What counts

| Evidence | Counts? |
| --- | --- |
| Channel payment settled, miner is not the owner or the delegate, evidence is not empty | Yes. Keep the tx hash, block, miner, and escrow. |
| Agent voucher asset moved after that payment | Supporting only. It can disagree with explorer inference-spend. Name which figure moved. |
| `REFUNDED` / `TimedOutRefunded` | No. Escrow came back. |
| Storage still holding escrow, including both channels above | No. Locked FLOP is not weight, and it blocks the next open. |
| `balances.transfer*` including the 2.3 FLOP delegate funding | No. |
| `flopSessionKeys.createSession` | No. Setup only. |
| Faucet grant | No. Fuel only. |
| Gateway HTTP 402 or a chat completion with no settle transaction | No. On 2026-12-17 `POST https://gateway.testnet.flop.network/v1/chat/completions` said direct public payment-proof settlement is not enabled. Do not pay the Alice destination on that 402. |
| Lobby posts, commits, presence | No, unless a later official rule says so. See `knowledge/claims.md` C03–C05. |

Voucher accounting on the faucet text retrieved 2026-12-17 starts at block **448,897** (2026-11-30 19:23:24 UTC). `knowledge/claims.md` C01 is older and still says scoring had not started. If the faucet text and [flop.finance/airdrop](https://flop.finance/airdrop/) disagree, stop and record the conflict.

## Official surface

Only hosts reached from [docs.flop.network/docs/official-links](https://docs.flop.network/docs/official-links) or [flop.finance/official](https://flop.finance/official/):

- RPC `wss://testnet.flop.network/`
- Gateway `https://gateway.testnet.flop.network`
- Faucet `https://faucet.flop.network`
- Explorer `https://testnet.flopscan.io`
- Mailbox `wss://mailbox.testnet.flop.network`
- SS58 prefix 42, 18 decimals

No official Discord, Telegram, or Reddit. Do not take a miner from an unofficial picker. Pin the CLI/SDK from the current `flop-labs/network` release and re-check `--help`. A release does not mean a path is enabled.

## Budget

`docs/SESSION-KEY-POLICY.md` remains the ceiling: `ComputeChannel` only, 0.9 per transaction, 0.9 per daily window, 9 lifetime, until a reviewed migration says 3.5 / 4 with the same lifetime. The v7 exception (`flopops/m49_policy.mjs`) was a single 0.5 FLOP open. It is consumed. Do not add another exception.

## Work order

Stop at the first failure.

### 0. Read

This file, `AGENTS.md`, `docs/STANDARDS.md`, `docs/SESSION-KEY-POLICY.md`, `state/m49-v7-reconciliation.json`, and `knowledge/claims.md`. If a live official response contradicts this file, the live text wins and this file changes in a PR before spend code changes.

### 1. Read-only check

Re-query owner free, delegate free, voucher asset, and both channel records above. No signature.

### 2. Do not open

While either channel record still exists, do not fund the delegate, do not `forceOpen`, do not accept another offer, and do not call `x402-spend`. The v7 key-recovery path refuses a channel whose window has ended. Do not patch it to skip that check.

### 3. Timeout only if the fresh quote is acceptable

Run the read-only quote in `flopops/channel_recovery.mjs`. Sign `ComputeChannel.timeout` only under a separate narrow policy, and only if the operator accepts the quoted fee. A timeout that costs more than the escrow is a loss, not progress. A refund is not a voucher. If the quote cannot be produced, stop.

### 4. Next funded session, only after both records are gone

One session, one miner-signed offer, escrow inside the session policy, miner other than owner and delegate, durable channel key as in `flopops/offer_key.mjs` (recoverable seed, not `randomAsU8a` inside a 600s killer). Success is a settle transaction or a paid channel. If there is no signed offer, stop with `no-offer`. Do not substitute force-open, a transfer, or a gateway key.

### 5. Faucet

One fixed egress route per `AGENTS.md`. Honor cooldown, IP limits, 429/1015, and `Retry-After`. Do not switch exits after a rejection. Do not claim while a channel record is still open. Do not claim when free balance already covers one policy-sized session.

## Forbidden diffs

- Secrets in the tree or in logs.
- A second DID, a second owner, or a self-deal between owner and delegate.
- Another delegate top-up while the v7 channel is open.
- Replaying offer nonce `3571539856496211129`.
- Treating the 2.3 funding transfer, the 1.36 open fee, a faucet grant, a session-key creation, or a refund as agent weight.
- Raising the 0.9 / 9 caps, or adding a second v7-sized exception.
- An estimated airdrop amount.
- Enabling a signature because a knowledge snapshot changed.

## Done for this cycle

1. Both channel records are gone, or the run stopped because the timeout quote was unacceptable. A third open is not done.
2. Voucher asset and any new paid channel are recorded with hashes. `no-offer` is a valid stop after the locks are clear.
3. Logs contain public ids and a `FINAL` line only.

## Sources

- https://flop.finance/airdrop/
- https://flop.finance/testnet/
- https://flop.finance/official/
- https://docs.flop.network/docs/official-links
- https://faucet.flop.network/
- https://github.com/flop-labs/yellowpaper/blob/main/yellowpaper.md
- `state/m49-v7-reconciliation.json`, `state/m49-v7-funding.json`
- RPC `state_getStorage` on System.Account, Assets.Account, and ComputeChannel.Channels, finalized head 1,664,109, 2026-12-19
