# Operational blocker analysis — 2026-12-18 UTC

Scope: single registered DID `5CvpfskrK48MtfqmH1NQnXHfGWTRBM8Vwo4YzCkQwvKuEbfq`, FLOP Testnet. This is an evidence review; it authorizes no signed operation.

## Evidence and timeline

| Time (UTC) | Evidence | What it establishes |
| --- | --- | --- |
| 2026-12-08 13:50 | [Public channel index](https://testnet.flopscan.io/api/compute-channels?agent=5CvpfskrK48MtfqmH1NQnXHfGWTRBM8Vwo4YzCkQwvKuEbfq&limit=30&offset=0) | One recorded settled channel paid its miner 0.765 FLOP. Its update predates the subsequent agent grant. |
| 2026-12-09 | [Handoff grant evidence](../docs/HANDOFF.md) | The last recorded successful 10 FLOP grant followed the settled channel. That earlier payment does not establish qualifying spend since the grant. |
| 2026-12-17 | [Handoff m49 v6 reconciliation](../docs/HANDOFF.md) | The attempted m49 open failed at finalized block 1,562,148 with `MinerCapacityFullyReserved`; 0.292490268883110425 FLOP in delegate network fees was paid. No cooperative inference settlement was produced. |
| 2026-12-18 02:29 | [Grant run 50209667376](https://github.com/0o0r7/ops-core/actions/runs/50209667376), [sanitized state commit](https://github.com/0o0r7/ops-core/commit/8d82fe8524d1d62cda99d8258b764ec35935122a) | The fixed-egress claim POST returned HTTP 403. The run logged no faucet grant or inference settlement. The raw 403 response body was intentionally discarded, so the server's exact reason is unknown. |
| 2026-12-18 04:07 | [Knowledge snapshot](daily/2026-12-18T040727Z.md) | GitHub sources were collected, but issue comments hit a page cap. X archive returned HTTP 403; no X posts were recorded. The snapshot is a source index, not an approved protocol ruling. |

## Faucet 403: verified gate and unresolved diagnosis

The live [faucet limits](https://faucet.flop.network/limits) read at 2026-12-18 04:20 UTC reports `minimumRefillSpendFlop=0.425`, `refillFlop=10`, `starterRequiresZeroBalanceOrSpend=true`, and `faucet.funded=true`. The current DID balance in the grant FINAL was 7.175988686114506249 FLOP, so its positive free balance does not meet the starter zero-balance branch. The public channel index shows no settled channel after the December 9 grant. This is consistent with a refill-spend rejection, but **does not prove the exact cause of HTTP 403** because the response body was not retained.

Other users report the `agent_spend_missing` refill gate in [issue #3458](https://github.com/flop-labs/network/issues/3458) and compare miner-paid amounts and finalized receipts in [issue #3194](https://github.com/flop-labs/network/issues/3194#issuecomment-7509855355). These are community reports, not the faucet's account-specific decision. The [official `/limits` response](https://faucet.flop.network/limits) is the current published threshold; the account-specific counted amount and grant-window anchor are not exposed there. A different reason for this account's 403 remains possible.

Decision: do not send another faucet claim on the premise that a different proxy IP will solve this 403. First obtain a new finalized qualifying independent-miner payment, then read the current `/limits` and account settlement record. A later claim still requires the normal cooldown and one-attempt policy. If 403 persists after verified post-grant miner-paid spend, capture only a bounded, allowlisted reason code in a separate reviewed code change; never print the raw body.

## Settlement: candidate and admission gates

The m49 [mailbox listing](https://mailbox.testnet.flop.network/api/session-offers?miner=5DegktgyqcFjEwYZSe9QxSc8rHSz26w9xe3K94yQRoGUmXKG&limit=10) changed between bounded reads at 04:20 UTC (three rows, then one). The final observed row advertised 0.85 FLOP minimum escrow and expiry block 1,568,475; the finalized chain head was already 1,568,470. It had no `venue` and `venueVerified=false`. That row was effectively unusable for a new attempt under the existing >200-block expiry margin, regardless of its terms. Historical offer nonces must not be reused. The [m49 operator ad request](https://github.com/flop-labs/network/issues/3771#issuecomment-7767575362) has no matching ad response in the reviewed comments; an unrelated channel timeout comment is not endpoint admission evidence.

The [mailbox venue discovery discussion](https://github.com/flop-labs/network/issues/3748#issuecomment-7759716862) reports null venues across sampled rows. This is a community observation; the current m49 row independently also has a null venue. A signed offer alone does not establish a reachable, signed endpoint identity or available capacity. The repository's [runner and handoff](../docs/HANDOFF.md) require a fresh signed offer, matching endpoint identity/proof and calibration, `fits=true` finalized capacity before any fee-bearing transaction, and a fresh fee-reserve quote against the delegate's current free balance and policy. The last recorded delegate free balance is 0.957509731116889575 FLOP, nonce 1; treat it as historical until re-read.

Decision: the next candidate search is read-only. Select an independent miner only when a fresh signed offer fits the registered 0.9/0.9/9 session caps, the operator supplies a valid endpoint ad (or the already authorized signed-offer-plus-live-proof path is verified), finalized capacity reports `fits=true`, and the fee-reserve quote fits the delegate's freshly read free balance. The target is a **finalized post-grant miner-paid amount of at least 0.425 FLOP**, subject to the chain's actual split and the faucet's current published rule. Do not infer this from escrow size alone. If any gate is missing or an outcome is uncertain, stop before another escrow or retry.

## Concrete next action

Run one bounded, read-only candidate admission and fee-reserve check in an environment that can reach the mailbox, miner endpoint, and Testnet RPC. Record exact query time, finalized head, offer nonce/expiry, signature verdict, endpoint proof, capacity result, delegate balance, and fee quote. If no candidate passes every gate, report the specific missing evidence and do not dispatch settlement or faucet workflows. If one passes, present that candidate and one-shot transaction budget for supervisor review before the next signed run. The scheduled knowledge collector continues to add source leads, but its output does not override these on-chain gates.
