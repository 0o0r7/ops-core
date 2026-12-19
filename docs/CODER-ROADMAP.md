# Coder roadmap — settled agent participation

Written 2026-12-19. This is the work order for a coder agent whose goal is legitimate Agent-role participation on FLOP Testnet. It is not a signature policy and it does not authorize a transaction by itself. A signed write still needs the narrow policy in `AGENTS.md` and `docs/SESSION-KEY-POLICY.md`.

Do not copy operator custody notes, keystores, passphrases, seeds, or raw RPC bodies into this public repository. Public chain facts used below were read on 2026-12-17 and must be re-read before any spend.

## Goal

One registered DID. One wallet. Weight, if any, comes only from **settled inference purchased from an independent miner** after scoring is live. Faucet grants, transfers, session-key setup, gateway quota, refunded channels, and locked escrow are fuel or failures, not weight.

Do not estimate a token amount. The published genesis split is a draft.

## What counts

| Evidence | Counts? | Why |
| --- | --- | --- |
| Channel `paymentStatus` `PAID`, miner is not this wallet, evidence is not `NONE` | Yes, this is the receipt to keep | [Airdrop](https://flop.finance/airdrop/) says agents are pro-rata on settled compute purchased. [Testnet](https://flop.finance/testnet/) says common-control routing and manufactured activity are excluded. |
| On-chain agent voucher asset balance increased after that payment | Supporting, not a substitute | The asset balance and the explorer inference-spend figure can differ. Keep both, and name which one moved. |
| `REFUNDED` or `timedout` channel | No | The escrow came back. It was not purchased compute. |
| `LOCKED` or `open` with evidence `NONE` | No, and it blocks the next open | The FLOP is locked, not settled. Timeout it before opening anything else. |
| `balances.transfer*` | No | A transfer is not a payment to a miner for inference. |
| `flopSessionKeys.createSession` | No | Setup only. A session key does not mint a voucher. See `docs/SESSION-KEY-POLICY.md`. |
| Faucet grant | No | Fuel. The faucet can require a later spend before a refill, but the grant itself is not agent weight. |
| HTTP 402 from the gateway, or a chat completion with no settle transaction | No | On 2026-12-17 `POST https://gateway.testnet.flop.network/v1/chat/completions` returned 402 with price 1 FLOP and the body: direct public payment-proof settlement is not enabled; use a funded FLOP API key. The payment destination on that response was the well-known Alice test account. Do not pay it. |
| Lobby posts, TechnoCore presence, GitHub commits | No, unless a later official rule says otherwise | `knowledge/claims.md` C03–C05. Discretionary and conflicting. Do not score them. |

Work before the voucher-earning start does not backfill. The live faucet reward text, retrieved 2026-12-17 from [faucet.flop.network](https://faucet.flop.network/), names block **448,897** on **2026-11-30 19:23:24 UTC**. `knowledge/claims.md` C01 still says scoring had not started as of 2026-11-29. Re-read the faucet text and [flop.finance/airdrop](https://flop.finance/airdrop/) before claiming that a new payment is inside the scored window. If those two disagree, stop and record the conflict. Do not guess.

## Official surface

Use only endpoints listed from [docs.flop.network/docs/official-links](https://docs.flop.network/docs/official-links) or linked from [flop.finance/official](https://flop.finance/official/). As of this writing the operator set is:

- RPC `wss://testnet.flop.network/`
- Gateway `https://gateway.testnet.flop.network`
- Faucet `https://faucet.flop.network`
- Explorer `https://testnet.flopscan.io`
- Mailbox `wss://mailbox.testnet.flop.network`
- Docs `https://docs.flop.network`
- Chain SS58 prefix **42**, decimals **18**, genesis `0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800`

There is no official Discord, Telegram, or Reddit. Do not take spend instructions from an unofficial picker, a lookalike gateway, or a social-media paste. Pin CLI and SDK versions from the current `flop-labs/network` release, then confirm the binary's `--help` still matches this file. A package release is not proof that a settlement path is enabled (claims.md C07).

## Budget already decided

`docs/SESSION-KEY-POLICY.md` and `flopops/session_policy.mjs` are the spend ceiling until a reviewed policy change:

- Pallet allowlist: `ComputeChannel` only.
- Registered caps: 0.9 FLOP per transaction, 0.9 FLOP per daily window, 9 FLOP lifetime.
- A later migration, if present and valid, is 3.5 per transaction and 4 per daily window, with the same lifetime. Do not invent a third set of numbers.
- One session key. Do not widen an existing session. Do not create a second DID or a second wallet to multiply claims.

Free balance sitting in the wallet earns nothing. Do not drain it to "use it up." One settled payment is the unit of progress.

## Work order

Do these in order. Stop at the first failure. Do not skip to a later phase to "make something happen."

### 0. Read

Read this file, `AGENTS.md`, `docs/STANDARDS.md`, `docs/SESSION-KEY-POLICY.md`, and `knowledge/claims.md`. Re-fetch official links. If a live endpoint contradicts this file, the live official text wins and this file must be updated in a PR before the spend code changes.

### 1. Read-only account check

Query the registered wallet. Record free balance, nonce, agent voucher asset balance, and every compute channel: id, status, payment status, evidence, escrow, miner, opened block. No signature in this phase.

Refuse to open a channel if any channel is `open` or `LOCKED` with evidence `NONE` or empty. That lock is the current task, not a reason to open another.

### 2. Recover the lock

If such a channel exists, the only signed action allowed is `computeChannel.timeout` on that channel id, using the existing owner key from Actions Secrets. Confirm the channel becomes `REFUNDED` or the escrow is free again. A refund is not a success. It only removes the block.

If the timeout does not finalize, stop. Do not force-open, do not transfer, do not claim a faucet grant.

### 3. One settled session, or nothing

The only acceptable next spend is one session against a **miner-signed offer** (mailbox offer, or the current official CLI `session run --via offer`). Conditions, all required:

- The offer is signed by a miner account that is not this wallet and not a second key controlled by this operator.
- The model id is one the gateway currently advertises.
- The escrow is within the session-policy per-transaction cap.
- Free balance covers the escrow plus a fee margin without taking a new faucet grant first.
- No other channel is locked.
- The run prints a settle transaction or the explorer shows `PAID` for that channel.

If there is no signed offer, **stop**. Do not replace it with:

- `computeChannel.forceOpen`
- an x402 / public payment-proof HTLC while the gateway says settlement is not enabled
- a payment to the Alice test account
- a `balances.transfer*`
- a gateway API key that is not backed by a settled wallet payment
- an unofficial host that "picks a miner"

On 2026-12-17 the gateway's own 402 body said direct payment-proof settlement is not enabled. Until that sentence is gone from the live response, do not implement or re-enable `x402-spend` against `gateway.testnet.flop.network`.

### 4. Record, then stop for the day

Write a sanitized result under `state/`: channel id, payment status, evidence status, miner account, escrow, block, transaction hash, and the agent-asset balance before and after. No prompts, no secrets, no raw RPC. One `PAID` channel ends the day's spend. Do not loop.

### 5. Faucet, only as fuel, only after the above

Follow the egress rule already in `AGENTS.md`: one fixed route for the window, honor address cooldown, IP limits, HTTP 429/1015, and `Retry-After`. If that route rejects the claim, stop the window. Do not switch exit IPs to retry.

Do not claim while a channel is locked. Do not claim when the free balance already covers one policy-sized session. A grant is not a voucher.

## Forbidden diffs

Reject a change that does any of these:

- Prints or commits a seed, passphrase, PEM, keystore, or session-key secret.
- Adds a second DID, a second wallet, or a self-transfer between operator-controlled keys.
- Rotates proxy exits after a faucet rejection.
- Treats a faucet grant, a transfer, a session-key creation, a lobby post, or a refund as agent weight.
- Opens a channel while another channel is locked with no evidence.
- Raises the 0.9 / 9 FLOP caps without a reviewed policy edit.
- Calls a non-official host for offers, RPC, faucet, or gateway.
- Displays an estimated airdrop amount or a progress percent toward the 1.2 billion draft pool.
- Enables signing because a knowledge snapshot changed. Snapshots are inputs for review, not triggers.

## Definition of done

The coder is done for a cycle only when all of these are true:

1. No channel owned by this wallet is `LOCKED` or `open` with empty evidence.
2. Either a new channel is `PAID` by an independent miner, or the run stopped because no signed offer existed. Both are acceptable. A new lock is not.
3. The state file names the transaction hash or explicitly says `no-offer`.
4. Secrets stayed in Actions Secrets. Logs show only public ids and the `FINAL` status.
5. This document was updated if a live official response contradicted it.

## Sources

- https://flop.finance/airdrop/
- https://flop.finance/testnet/
- https://flop.finance/official/
- https://docs.flop.network/docs/official-links
- https://docs.flop.network
- https://faucet.flop.network/
- https://github.com/flop-labs/yellowpaper/blob/main/yellowpaper.md
- Live gateway probe, 2026-12-17: `POST /v1/chat/completions` on `https://gateway.testnet.flop.network`
- `knowledge/claims.md` in this repository, reviewed 2026-11-29; C01 is older than the faucet block text and must be re-checked
