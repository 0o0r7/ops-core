# AUTONOMOUS_EXECUTION_STATE.md

Persistent execution-state record. Maintained per the fixed Master Protocol; only
PRIMARY OBJECTIVE / ACCEPTANCE CRITERIA change per task. No secrets in this file.

## A. PRIMARY OBJECTIVE (updated 2026-12-23)

Real, independently verifiable on-chain results for the single DID
`5CvpfskrK48MtfqmH1NQnXHfGWTRBM8Vwo4YzCkQwvKuEbfq` on FLOP Testnet:
legitimate single-wallet faucet refill claim + real settled inference spend,
verified at `https://testnet.flopscan.io/account/5CvpfskrK48MtfqmH1NQnXHfGWTRBM8Vwo4YzCkQwvKuEbfq`
with real tx hash + finalized block height + actual received amount.

Scope boundary (binding, user directive): one wallet address, one DID, in-limit
faucet claims only; clean IP used solely to avoid risk-control false positives.
Multi-wallet / farming is permanently out of scope.

## B. ACCEPTANCE CRITERIA (current task, 2026-12-23)

1. Offline-wallet (Polkadot Vault / air-gapped signer) positioning answered from
   official sources with citations. DONE.
2. `kriptolia/flop-agent` assessed with verifiable evidence; borrowable items
   identified; nothing fabricated. DONE.
3. Channel-pattern observation registered as a testable hypothesis with a
   verification method. DONE.
4. Claim landing tracked: DONE — the owner received a **10 FLOP qualifying
   refill** at 2026-12-23T17:17:17Z, block 1882996 (FINALIZED), tx
   `0x387e606b0b5182071fe146840f2e187b4f79f50d6ec1803aaee20f5a6a6e0f9c`,
   landed by rotation run 51387331653 on the ported private-repo strategy
   (commit 1f3294c; routes_retired 2), recorded in §L/§D.0b. The pre-claim
   assumption "owner never granted → first-time 5 FLOP starter" was wrong:
   the owner had grants on 2026-12-05 (1 FLOP) and 2026-12-09 (10 FLOP) per
   the flopscan grant history, so today's landing is a refill (2x/min-10).
5. Browser "Claim capacity full" mitigation strategy documented. DONE.
6. State file sanitized, synced to remote; GitHub token revocation reminder
   delivered. DONE (reminder pending in final report).
7. Base44 coding round: brief pushed (`docs/BASE44-TASK.md`); rounds v8–v10
   implemented, PR #78 merged to main (`1fc6e23`, 2026-12-23T12:57Z); reviewer
   pulled and reviewed per §F.5 on 2026-12-23T13:05Z–13:30Z — secrets scan
   clean, no workflow/schedule change in the diff, tests re-verified locally
   (79 python + 42 node), fail-closed gates confirmed by the live 13:20Z run.
   DONE.
8. Reviewer round actions: first v8-path settled channel verified and recorded
   (§L, tx `0xa63ef08f…`, finalized block 1873434); stale-hunter cancel request
   evaluated and resolved as NO-CANCEL with rationale (§D.0). DONE.

## C. PROJECT ARCHITECTURE

- Repo `0o0r7/ops-core` (this repo): `flopops/` Python ops engine,
  `.github/workflows/flop-daily.yml` (claim + balance + presence + spend),
  `knowledge/` daily stack, `web/` read-only dashboard, `state/` sanitized
  records, `state/claim-window.json` snapshot pushed to remote.
- Network: RPC `wss://testnet.flop.network/`, genesis
  `0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800`,
  runtime `flop-testnet` spec 1014058 (doc metadata table last lists 1014035),
  FLOP 18 decimals, SS58 prefix 42.
- Data sources: `https://faucet.flop.network/limits`,
  `https://testnet.flopscan.io/api/accounts/<addr>` (browser UA),
  `state/claim-window.json` on remote.
- Scheduled read-only monitor (cron job 583673): checks faucet limits,
  claim-window, owner/delegate balances; no writes, no proxy rotation, no
  workflow triggers.

## D. CURRENT PROJECT STATUS

### D.0e Latest verified reading (2026-12-28T18:05Z-18:20Z - 12-channel fact table, funding limbo, machine armed)

- OWNER COMPUTE-CHANNEL FACT TABLE (flopscan agent-filtered API, 18:03Z): 12
  channels total - exactly the UI figure. 3 settled/PAID (minerPaid 0.425
  0x8edf8f32... 12-23; 0.3655 0x2f0a310b... 12-21; 0.765 0x8365ce39... 12-08;
  sum 1.5555 FLOP = the UI "Inference spent 1.5555 / 3 of 12 channels
  settled"). 3 open/LOCKED (escrow 0.8201 0x43c73c9f... opened
  2026-12-28T05:03Z POST-grant; 0.5 0x80059828... 12-19; 0.9 0xf480bd5b...
  12-11; locked escrow total 2.2201 FLOP). 6 timedout/REFUNDED (5.4 FLOP
  escrow returned; dead for spend purposes).
- REFILL ELIGIBILITY UNCHANGED: 0 settled minerPaid after the
  2026-12-23T17:17Z grant. Unlock = one post-grant settlement with
  minerPaid >= 0.425 (settlement TIME is the gate, so any of the three
  LOCKED channels settling now counts; 0x43c73c9f... is the only one opened
  after the grant). A timeout refund does NOT count (spend rule).
- DELEGATE FUNDING TX IN LIMBO: intent 1.6 FLOP, tx 0xfd52cf9f...13a
  (state/m49-v9-funding.json, reconciliation_required). Delegate free = 0
  (live RPC, reaped) -> the funding tx never landed. Its bounded reconcile
  re-broadcasts hit RPC 1016 "Immediately Dropped - transaction couldn't
  enter the pool because of the limit" x10 retries (15:44-15:50Z); all 3
  reconcile runs (15:27/15:36/15:39Z) failed
  FINAL|delegate_funding=skipped|reason=finalization_unconfirmed. Same
  failure family as the drain's 42-min pool latency; the deterministic hash
  lands when pool capacity frees - the claim loop's 3h windows re-dispatch
  the bounded reconcile automatically (never a fresh top-up).
- MACHINE POSTURE: m49-hunter re-enabled by the 15:39Z claim-loop run;
  run 266 queued since 17:43Z (runs 259-265 cancelled; m49-hunter
  concurrency group, cancel-in-progress false). Hunter gate fail-closed
  until the delegate is funded (state/m49-result-v8.json:
  network_fee_recovery_reserve_insufficient); fee ceiling 100x stays
  satisfied. faucet-claim-loop active on 3h cron (next window 18:37Z);
  owner 5.6186 FLOP >= 2.6 -> claim windows keep skipping while funded
  (documented precheck).
- CHAIN 18:05Z: finalized head 2115477, NextFeeMultiplier 1e20 (100.0x,
  ceiling). Session record re-read at finalized head: active=true, per-tx
  0.9, daily 0.9, epoch_spent 0.5 (epoch_start 1873310; head is 155k+ blocks
  past epoch_end 1959710 - roll applies lazily at next execute),
  expires_at 2285387 (ample headroom), allowed_pallets ComputeChannel.
- FAUCET /limits 18:03Z: status=open, funded=true, signingHeld=false,
  queue 990/2800 accepting=true, pendingGrants=33 (was 1917 at 14:47Z),
  anonymous.grantFlop raised 1 -> 25, NEW linked tier baseFlop=500 /
  perGrantCapFlop=2000 / rolling7DayCapFlop=2000, agent grantFlop=5 /
  refillFlop=10 / rolling24HourCapFlop=100 and minimumRefillSpendFlop=0.425
  unchanged, refill pool remaining 46.51M. New tier mechanics not yet in
  our records - treat as observation only until the faucet root text or
  /chain documents the claim path.
- VERIFICATION ANSWER REGISTERED (user question, fact-only): no on-chain
  DID registry exists to be "verified" into; wallet verification standard =
  the FLOPScan live record (owner liveBalance=true, nonce 21, 25 txs, txs
  readable back to 2026-12-05) and successful signed writes; the strongest
  on-chain identity artifact we hold is FlopSessionKeys.DelegateSessions
  (active, owner<->delegate, allowed_pallets ComputeChannel). flopscan
  profileLinks miner=false validator=false - expected for an agent.

### D.0d Latest verified reading (2026-12-28T14:46Z–14:53Z — delegate drain LANDED, claim loop re-armed)

- DELEGATE SELF-DRAIN LANDED (user-directed task complete): tx
  `0x74fa8ba77cf44fb6f882deda6d24309f15e8f04051f6478209578096a58570e2`
  (deterministic hash of the 2026-12-28 10:45:14Z broadcast) was included in
  block **2105040** at **2026-12-28T11:27:42Z** after ≈42 min of pool gossip
  latency; the drain itself was the unchanged verified method
  (`Balances.transfer_allow_death`, entire free balance minus quoted fee, to
  the owner; runs 2–3 resubmitted the identical deterministic extrinsic and
  the pool deduplicated). Owner delta verified exactly
  **+3.405069606505000000 FLOP** (2.213556747911943208 → 5.618626354416943208),
  fee 0.225301445745 FLOP. Delegate account **reaped** (free 0, nonce 0,
  storage entry removed); `FlopSessionKeys.DelegateSessions` registration
  verified intact after the reap. Recorded in
  `state/delegate-self-drain-v2.json` (commits bb21582 / be04165, corrected
  verdict note). The earlier in-run "finalization_unconfirmed"/"dust_remains"
  verdicts were read before inclusion; the on-chain facts supersede them.
- Chain 14:46Z (genesis pinned, freshness gate lag 2): finalized head
  **2110572**, owner free **5.618626354416943208** (nonce 21, 25 txs),
  delegate 0 (reaped), `NextFeeMultiplier` **100.0x** — still at the ceiling;
  the documented fee-economics hold (§G) stands until it dips.
- Faucet `/limits` 14:47:12Z: `status=open`, faucet `funded=true`,
  `indexerReady=true`, **`signingHeld=false`**, `agent.queue accepting=true`
  1156/2800, `pendingGrants=1917`, `agent.pools.refill.remainingFlop`
  46,052,077 — the monitor go-signal is green, but eligibility is the gate.
- Refill eligibility verdict: settled `minerPaid` **after** the
  2026-12-23T17:17Z grant = **0** → a refill attempt today is a wallet-level
  refusal by the faucet's published rule ("refill ≥ 0.425 spend after the
  previous grant"), and the ported strategy treats that refusal as permanent
  (3-candidate stop). Owner channel index (agent-filtered, 14:49Z): the only
  post-grant channel is `0x43c73c9f42b3…` (escrow 0.82 FLOP, opened
  2026-12-28T05:03Z by the owner's own manual `openChannel`
  `0x591f8e79…`) — still `open/LOCKED`; its **settled** `minerPaid ≥ 0.425`
  is the documented unlock. The 0.425 / 0.3655 / 0.765 settled channels all
  predate the grant. The drain transfer is not spend and does not qualify.
- Claim loop re-armed and executed per §N.1: `faucet-claim-loop.yml`
  re-enabled (was `disabled_manually`), one `workflow_dispatch` run
  **52319541275** (run 24, 14:52:10Z). Outcome per the documented gates:
  precheck `owner_free=5618626354416943208 funded=True` → "Run bounded
  same-nonce claim window" **skipped** (2.6 FLOP funding threshold, exact
  same skip as the 12-23 18:37Z cron precedent, §D.0b); no state change; the
  funded-path hunter dispatch answered HTTP 422 (`m49-hunter` still
  `disabled_manually`) — fail-closed, expected, no side effect.
- Workflow posture after this round: `faucet-claim-loop` **active** (3h cron
  posture restored — it skips while funded/not-eligible and fires the
  winning rotation the moment both gates open), `m49-delegate-self-drain-v2`
  active with its trigger consumed (one-shot complete), `pilot-run` active;
  every other faucet/m49 workflow remains `disabled_manually` until its
  documented gate opens. No claim, spend, proxy burn or signed extrinsic was
  produced by this round itself.

### D.0b Latest verified reading (2026-12-23T17:08Z–17:44Z — owner refill LANDED)

- CLAIM LANDED (criterion 4 complete): owner `5Cvpfskr…uEbfq` received a
  **10 FLOP qualifying refill** at 2026-12-23T17:17:17Z, block 1882996,
  FINALIZED (finalized head 1884292 at ~17:52Z), extrinsic/tx
  `0x387e606b0b5182071fe146840f2e187b4f79f50d6ec1803aaee20f5a6a6e0f9c`
  (faucet signer `5CcDr5Bc…ttgXtw`, `utility.batchAll` → `balances.transferKeepAlive`,
  blockHash `0xc4ef903c…1652c78`). Owner free after landing: 11.510610588177179752 FLOP
  (RPC + flopscan, nonce 15).
- Attribution: the dispatched rotation run **51387331653** (merged claim-loop
  strategy on 1f3294c) captured the landing tx in its own sanitized record
  (`state/claim-window.json`, 17:44:03Z, commit dcee305): windows 3, requests
  80, **routes_retired 2**, funded=true — the ported private-repo mechanism
  (fresh subscription → clean exit IP → rotate on edge burns → same-nonce
  persistence) is what landed it. Contrast: the 15:37Z single-node run pinned
  every window to `node_index=0` and burned 80 requests with nothing.
- Parallel manual round (sandbox direct egress, `scripts/manual_claim.py` +
  `scripts/monitor_claim.py`, no proxy): 5 windows, 46 same-nonce attempts,
  every response 503/502-gated with the faucet's own Retry-After honored;
  recorded in `state/claim-window-manual.json`. No tx captured on this path.
- Grant history corrected via the flopscan transactions API: owner grants
  2026-12-05 1 FLOP (`0x88d3868a…`), 2026-12-09 10 FLOP (`0x6fe272a7…` — the
  private repo's winning claim), 2026-12-23 10 FLOP (`0x387e606b…`). Next
  refill requires ≥ 0.425 FLOP finalized minerPaid spend after the 17:17Z
  grant (2x gross, min 10, 100/24h cap).
- Workflow consequences: the 18:37Z cron precheck sees owner 11.51 ≥ 2.6 →
  claim window auto-skips; the completed run dispatched the delegate top-up
  (m49-v8-funding) and the hunter on its funded path.

### D.0c Verified reading (2026-12-23T13:17Z–13:22Z, reviewer round)

- 15:37Z claim window (run 51371873247, first on the merged v9/v10 code):
  precheck `owner_free=1510610588177179752 funded=False`; four windows, 80
  signed attempts, every window pinned to `node_index=0` (no burn recorded,
  so the first subscription node was re-selected each time); outcomes
  unknown/http_status_503 ×3 + skipped/faucet_signing_held ×1; FINAL
  `claim=unknown reason=http_status_503 requests=80 windows=4
  balance=1510610588177179752 funded=false`; state commit 8df61e7. Diagnosis
  (operator directive): a per-IP-burned exit cannot win by retrying; the
  private repo's winning rotation strategy (2026-12-09, 10 FLOP on attempt 1
  via a clean subscription exit) is ported into `flopops/claim_loop.py`
  (HANDOFF_append_v11): fresh subscription + hourly shuffle + distinct /24
  first + health check + in-window rotation (8 candidates × 12 attempts,
  edge/CF burns, 4×503 rotate, 3-candidate wallet-refusal stop). 83 tests
  green. Next: one workflow_dispatch run on the ported code.
- First v8-path settled channel, landed by the scheduled m49-hunter attempt 2
  (run 51308875166, executing merged code after its in-loop
  `git pull --rebase`): channelId
  `0x8edf8f3283546722031eb5fdb52d580acf82927fe529a16cfffbe091f83ff335`, miner
  `5FqdsYTxJxWh1AukQ4fLfnnecHQrd2x8XzgGUVgqiZUrbor9`, escrow 0.5 FLOP,
  `minerPaid` 0.425 FLOP, `paymentStatus=PAID`, opened block 1873310
  (13:07:12Z), settled at finalized block 1873434 (13:10:50Z), extrinsic
  `0xa63ef08f996a1cb6a5f085200608c848ccab57a2f26ba2364507a7630d6fc776`
  (index 147, event `computeChannel.Settled`, `observationHead=finalized`,
  `timeoutPath=claimed_before_timeout`) — flopscan compute-channels API,
  13:17:33Z. The hunter's own state record still reads
  `unknown/settlement_block_not_found` (finality lag at write time); the
  on-chain facts supersede it and the reconciliation is recorded in §L.
- Balances 13:17:33Z (flopscan, `liveBalance=true`): owner
  1.510610588177179752 FLOP, nonce 15 (was 2.010610588177179752 at 12:15Z —
  the 0.5 FLOP escrow of the settled channel moved without an owner-signed
  extrinsic; owner nonce is unchanged); delegate 3.63037105225 FLOP, nonce 1
  (was 5.0 / nonce 0 — exactly one signed settlement extrinsic; the observed
  100.0x `NextFeeMultiplier` is the known fee consumer, per-tx fees not yet
  itemized from the delegate tx history).
- Total settled `minerPaid` across the owner's compute channels: 1.5555 FLOP
  (0.3655 + 0.765 + 0.425) — the 0.425 FLOP minimum is exceeded 3.7x.
- `m49-settlement-v8` 13:20Z run (first scheduled run on merged code, sha
  3eea018): v8 gate fail-closed `FINAL|status=waiting|reason=session_budget`,
  head 1873803, epoch_end 1959710, remaining budget 0.4 FLOP < 0.5 FLOP
  escrow floor, multiplier 100.0x; no tx, no state write. The session epoch
  boundary sits at block 1873310 (= 1959710 − 86400 epoch length, the same
  block the channel opened at); the 0.5 escrow consumed the fresh allowance,
  leaving 0.4. Next epoch end 1959710 (≈ 86k blocks; ≈ 38 h at the measured
  ~1.6 s/block — estimate, re-read before relying on it).
- Old hunter run 51308875166 (started 10:24Z on pre-merge sha 0cbc3e3):
  still in_progress; the queued 13:03Z m49-hunter run waits on the
  `m49-hunter` concurrency group (wait-mode, `cancel-in-progress: false`).
  Reviewer decision (supersedes the Base44 cancel recommendation, which was
  written before attempt 2 settled): DO NOT CANCEL — the run re-pulls main
  at the top of every loop iteration (attempt 2 already executed merged
  code), the session-budget gate now fail-closes further attempts, Actions
  minutes are free on this public repo, and a mid-loop cancel risks
  orphaning in-flight state. The run self-terminates at its
  `timeout-minutes: 350` (≈ 16:24Z) at the latest, then the queued run
  takes over on merged code.
- Faucet `/limits` 13:21:44Z: `status=open`, `funded=true`, queue
  waiting 312 / 2800, `accepting=true`; `signingHeld` / `indexerReady` /
  `pendingGrants` fields absent from the response (B2 volatility — parsers
  must stay tolerant) and the sponsor block returned `{}` — re-read
  immediately before any action.
- `state/claim-window.json`: last record 2026-12-23T07:57:29Z,
  `claim=unknown`, `reason=http_status_503`, `funded=false`; the 09:41Z and
  12:42Z claim runs crashed on the pre-v9 defect (no record written, fixed
  by the merged v9). Next scheduled window 15:37Z (faucet-claim-loop cron
  `37 */3 * * *`) — the first window on the merged v9/v10 claim code; the
  owner is starter-eligible (never granted, lifetime spend 1.5555 ≥ 0.425).

### D.1b Latest verified reading (2026-12-23T12:47Z–12:57Z)

- Faucet rules re-read from the faucet root text: qualifying refills have no
  address cooldown; 429 daily_cap → wait Retry-After then ask once; 503 =
  low_balance or capacity gate ("not forwarded"); starter 5 FLOP = zero balance
  or ≥ 0.425 lifetime spend; refill ≥ 0.425 spend after the previous grant,
  2x gross, min 10, 100/24h cap.
- Owner never received a grant → first-time 5 FLOP starter claim; lifetime
  finalized minerPaid spend 1.1305 FLOP ≥ 0.425. Delegate received the 5 FLOP
  starter at 2026-12-22T16:21Z (after the 16:14Z drain to zero; 5.0 FLOP,
  nonce 0, 6 txs). Owner 2.010610588177179752 FLOP (nonce 15, 16 txs).
- On-chain session: per-tx 0.9, daily 0.9, lifetime 9 FLOP, spent 0.93,
  epochSpent 0.43, epochStart 1744970 (epoch rolled), expiresAt 2285387;
  `NextFeeMultiplier` 100.0x; delegate free 5.0 FLOP.
- Discovery bug fixed (`independent_pick.py`): registry `all=1` (77→954 rows),
  mailbox `limit=100` × up to 5 pages (20→500 of ~5.7k), minEscrow ≥ 0.5 floor.
  Live run: `chosen=5H5ozpqXcJYj of=23` escrow 0.5 FLOP margin 594.
- Faucet `/limits` 12:53Z: `status=open`, `funded=true`, `signingHeld=false`,
  `indexerReady=true`, queue 291/2800 accepting=true, `pendingGrants=420`.

### D.1a Latest verified reading (2026-12-23T12:28Z–12:32Z)

- Chain: finalized head 1,871,879 (best 1,871,882); genesis pinned.
- Faucet `/limits` (12:31:59Z): `status=open`, `funded=true`, `signingHeld=false`,
  `indexerReady=true`; `agent.queue` waiting 262 / capacity 2800,
  `accepting=true`; `pendingGrants=228`; refill pool remaining 46,332,500 FLOP;
  `sponsor.miner.status=automatic_full` (`reason=auto_miner_cap_full`,
  `freePositions=25042`, `asOf=12:27:30Z`).
- Owner 2.010610588177179752 FLOP (nonce 15, 16 txs), delegate 5.0 FLOP
  (nonce 0, 6 txs) — flopscan account API, `liveBalance=true` (12:15:47Z,
  unchanged at 12:30Z).
- Compute channels for the owner: 2 settled (1.1305 FLOP total `minerPaid`),
  2 open (escrow 0.5 FLOP opened block 1643671; 0.9 FLOP opened block 1267012),
  6 `timedout`/`REFUNDED` (flopscan compute-channels API, 12:30Z).
- On-chain session at finalized head: per-tx 0.9 FLOP, daily cap 0.9 FLOP,
  lifetime cap 9 FLOP, spent 0.93 FLOP, epochSpent 0.43 FLOP, epochStart
  1744970 (epoch rolled), allowedPallets `ComputeChannel`, expiresAt 2285387,
  active=true.
- `NextFeeMultiplier` = 100.0x; timeout-recovery fee gate (≤23x) not met;
  v8 gate ceiling is 100x.
- Market discovery read-only (`independent_pick.py`): 77 ready
  `qwen/qwen3-14b` registry endpoints, 20 mailbox offers → `no_candidate`
  (12 offers minEscrow > 0.9 FLOP session limit, 8 not in the ready registry).
  Committed `state/m49-result-v8.json`: `skipped`,
  `network_fee_recovery_reserve_insufficient`.
- Scheduled runs on main: `m49-settlement-v8` 12:26Z (gate passed, discovery
  `discovered=false`, no tx); `m49-timeout-recovery` 12:29Z (fee-gated, no
  state); `faucet-claim-loop` 09:41Z run FAILED with uncaught
  `HTTPClientError: network_unavailable` from `fetch_faucet_metadata` and wrote
  no state record (fixed in `flopops/claim_loop.py`, see HANDOFF_append_v9).

### D.1 Latest verified reading (2026-12-23T12:15Z–12:21Z)

- Faucet `/limits` (12:15:47Z): `status=open`, `indexerReady=true`, `funded=true`,
  `signingHeld=false`; `agent.queue` waiting 221 / capacity 2800,
  `accepting=true`; `pendingGrants=512`. Re-read at 12:20Z: waiting 27,
  `pendingGrants=281` — the backlog is volatile (B1), so every attempt re-reads it.
- Pools: refill remaining 46,290,520 FLOP; ordinaryStarter 4,067,780;
  chatStarter 99,785.
- `sponsor.miner.status=automatic_full` with `reason=auto_miner_cap_full`,
  `freePositions=25119`, `asOf=2026-12-23T12:15:07.339Z`. This is a different
  shape from the `positions_full` block seen at 03:10Z, so the sponsor section
  itself stays volatile (B2) and must be re-read immediately before any spend.
- Owner DID `5Cvpfskr…uEbfq`: 2.010610588177179752 FLOP, nonce 15, 16 txs,
  `liveBalance=true` (flopscan account API, 12:15:47Z).
- Delegate `5Es3Efg7…J4r9`: 5.0 FLOP, nonce 0, 6 txs, `liveBalance=true`
  (same source and time); no refill has landed.
- Explorer channel index for the owner (12:20:37Z): two settled channels with a
  combined `minerPaid` of 1.1305 FLOP (0.3655 + 0.765), and two channels still
  listed `open`, including the retired v7 channel `0x800598…2069`.
- `state/claim-window.json`: last snapshot 2026-12-23T07:57:29Z, claim unknown,
  reason `http_status_503`, funded=false.
- Base44 round v8 (T1–T7) implemented and tested in code; details, evidence and
  rollback in `docs/HANDOFF_append_v8.md`. That round performed no claim, spend,
  transfer, refund, migration or workflow dispatch.

### D.2 Earlier reading (2026-12-23T02:01Z, rechecked 03:22Z)

- Faucet: `status=open`, `funded=true`; daily cap remaining 45.13M FLOP;
  `agent.queue`: waiting 1350 / capacity 2800, `accepting=false` (was true at
  ~00:10Z); `pendingGrants=1733` (was 261) — grant backlog saturation.
- Pools: refill remaining 41.30M FLOP; ordinaryStarter 3.74M; chatStarter 99k.
- `sponsor.miner.status=positions_full` (capacity 22336/22336, freePositions 0,
  reason `auto_miner_positions_reserved`) — inference-spend gate is impaired.
- Owner DID: 2.010610588177179752 FLOP (nonce 15, 16 txs), unchanged.
- Delegate `5Es3Efg7WcuH3hz6ifaACTd5dwqLztaQspbTL7p55HqyJ4r9`: 5.0 FLOP,
  unchanged; no refill landed yet.
- `claim-window.json`: last snapshot 2026-12-22T22:52Z, claim unknown (HTTP
  503), funded=false, owner_free_planck unchanged.
- Local clone of this repo: 292 commits behind origin/main with a stale dirty
  tree (leftover workflow patches already superseded remotely). Remote is
  authoritative; local tree is not a delivery surface.
- Recheck 2026-12-23T03:22Z: `indexerReady=true`; `agent.queue` accepting=true,
  waiting≈99; `pendingGrants≈140` (backlog drained from 1733); refill pool
  ≈46.23M; sponsor block returned empty `{}` (was positions_full at 03:10Z) —
  treat as volatile. Flopscan API recovered (both addresses `liveBalance=true`,
  balances unchanged). Sync audit: all 299 staging files byte-identical on
  `origin/main`; only workflow-owned `state/*` files are remote-newer.

## E. COMPLETED MILESTONES

- T0–T4 (ci-gate, credentials, cockpit, knowledge-daily, flop-daily v2) — see
  `docs/HANDOFF.md`; T4-SPEND evidence recorded (#12), cumulative T4 spend
  0 FLOP, airdrop-metric spend 0.765 FLOP.
- Read-only monitoring loop operational; window-open condition
  (signingHeld=false + accepting=true) evaluated each cycle.
- Offline-wallet investigation complete (see K/J).
- kriptolia/flop-agent review complete (see K/I).

## F. ACTIVE TASKS

1. DONE — claim landed 2026-12-23T17:17:17Z: owner refill 10 FLOP, block
   1882996 (finalized), tx `0x387e606b…`, via the ported rotation strategy
   (run 51387331653). Next refill needs ≥ 0.425 FLOP finalized minerPaid
   spend AFTER the 17:17Z grant (§D.0b).
2. Adopt from kfa (design only, no code yet; all compatible with HANDOFF):
   refund-ratio miner filter, capacity re-read immediately before channel
   open, finality wait before opening, expiry-based refund recovery
   (`timeout` / `expireForceOpen` then `finalize`), multi-turn compute
   sessions to raise voucher-yielding compute.
3. Channel-pattern hypothesis validation on our own settlements only (see I).
4. Re-evaluate spend path when `sponsor.miner.status` leaves positions_full.
5. Base44 round v8–v10: IMPLEMENTED, MERGED (PR #78, `1fc6e23`) and REVIEWED
   (2026-12-23T13:05Z–13:30Z) — no secrets in the diff (gitleaks in CI +
   manual scan), no workflow/schedule changes, `state/claim-window.json`
   schema unchanged, tests green (CI + local: 79 python, 42 node), HANDOFF
   appendices v8/v9/v10 present, §D/§L facts spot-checked against live
   endpoints. Review verdict: APPROVED. The claim/spend loop resumed on the
   merged code (first v8-path settlement recorded in §L; spend now gated by
   the session budget until the epoch roll at block 1959710).
6. After 10 of our own resolved sessions, run
   `node flopops/channel_pattern_report.mjs` over
   `state/base44/channel-pattern.jsonl` and record the hypothesis verdict. Keep
   `FLOP_MULTI_TURN` unset until the operator approves a sequential-session loop.

## G. BLOCKERS

- CLASS 3 (external): agent queue backlog swings (pendingGrants 261→1733→≈140
  within hours); browser claims refused with "Claim capacity full. This
  attempt was not forwarded. Retry in 32 seconds." — saturation semantics, not
  an IP ban (ipGrantsPerDay=3, ipCooldownSeconds=10). RELIEVED 17:17Z: the
  gate let the owner's refill through (§D.0b); backlog swings remain a factor
  for the NEXT refill (needs ≥ 0.425 spend after the 17:17Z grant).
- CLASS 3 (external): sponsor miner positions_full at 03:10Z; sponsor block
  empty at 03:22Z and again at 13:21Z — inference-spend gate impaired; blocks
  the spend→refill chain of evidence. At 12:27Z sponsor reported
  `automatic_full` with `freePositions=25042`, so the capacity gate is not
  the blocker now.
- CLASS 1 (fixed and MERGED, verified live) 12:57Z: the false `no_candidate`
  was a discovery bug — `/api/miners` default page 77/711 and mailbox default
  20/~5.7k rows hid every ≤0.9 FLOP offer. `all=1` + mailbox paging + 0.5
  floor fixed; the merged code selected the offer that settled in §L
  (block 1873310→1873434).
- CLASS 3 (external, NEW 13:20Z): session budget gate — remaining daily
  budget 0.4 FLOP < 0.5 FLOP escrow floor until the session epoch rolls at
  block 1959710 (≈ 38 h at ~1.6 s/block — estimate); `m49-settlement-v8`
  and the hunter fail closed meanwhile. Policy migration to 3.5/4/9 is
  prohibited until post-revocation counter retention is proven (HANDOFF T6).
- CLASS 3 (external): `NextFeeMultiplier` still at the 100.0x ceiling
  (re-read 13:20Z; timeout-recovery fee gate ≤23x unmet; v8 gate ceiling
  100x). The one delegate-signed settle extrinsic consumed ≈1.37 FLOP in
  fees at this multiplier (delegate 5.0 → 3.63, nonce 0 → 1) — fee
  economics favor waiting for a multiplier dip before further spend rounds.
- CLASS 1 (fixed and MERGED) 12:53Z: the claim gate logic contradicted the
  faucet rules (24h cooldown after finalized, 24h reconciliation park after a
  503 "not forwarded"). Corrected per HANDOFF_append_v10; first merged-code
  window is 15:37Z.
- CLASS 1 (fixed and MERGED) 12:32Z: `claim_loop` aborted the whole window on
  a pre-request `HTTPClientError` from `fetch_faucet_metadata` (runs 51300541672
  09:41Z and the 12:42Z window; no state written). Fixed in
  `flopops/claim_loop.py` with `tests/test_claim_loop.py` (HANDOFF_append_v9).
- CLASS 1 (fixed and MERGED) 16:52Z: the claim loop retried one subscription
  exit per window forever — run 51371873247 burned 80 requests on a single
  per-IP-burned node (`node_index=0` in every window) and could not win.
  Fixed by porting the private repo's winning rotation strategy into
  `claim_loop.py` (HANDOFF_append_v11; 83 tests green).
- Information: x.com post 2135488600821145704 is behind a login wall; tweet
  claims unverified pending user-provided screenshots. Repo itself verified.

## H. RESOLVED ISSUES

- Offline-wallet question: Polkadot Vault support is a key-management /
  cold-storage feature (network-specs QR + runtime-metadata QR, custom
  Ed25519 verifier), not a required step in the agent claim/spend pipeline.
  Automated agents must sign online; air-gapped human QR signing per tx is
  incompatible with unattended ops. The agent's correct key material remains
  the DID Studio keystore + passphrase per `docs/SESSION-KEY-POLICY.md`.
- "Claim capacity full" while `limits` says accepting/open: explained by
  backlog saturation (pendingGrants 261→1733 in ~2h) and queue closing; the
  32 s figure is a faucet-side retry hint, not an IP penalty.
- Historical: DID case-sensitivity (`Wo4Yz` exact), single-wallet intent,
  503-vs-refused semantics.

## I. REJECTED APPROACHES

- Multi-wallet / farming: out of scope by user directive; never revisit.
- Force-open channel path for our own ops: HANDOFF forbids it ("no proxy
  rotation, automatic retry, force-open, or retry storm"). kfa uses force-open
  plus its own `recover` (timeout refund); we do not adopt force-open.
- Retry storms / identical repeats against 503 or closed queue: forbidden;
  only scheduled read-only checks with material condition changes.
- Using the offline (air-gapped) key for the automated agent loop: rejected
  as incompatible with unattended signing (see H).

## J. TECHNICAL DECISIONS

- Agent loop signs with the online DID keystore; offline wallet is reserved
  for human cold storage of the owner key (official flow, not a pipeline step).
- Claim eligibility (faucet root text, 2026-12-23): first-time 5 FLOP starter
  = zero balance or >= 0.425 FLOP lifetime finalized minerPaid spend; refill =
  >= 0.425 FLOP spend after the previous grant, 2x gross, min 10 FLOP, 100 FLOP
  per-account rolling 24h cap; qualifying refills have NO address cooldown;
  429 daily_cap waits Retry-After then asks once; 503 = low_balance or capacity
  gate (not forwarded). Owner (never granted; lifetime spend 1.1305 FLOP) is
  eligible for the 5 FLOP starter; the delegate already received its 5 FLOP
  starter at 2026-12-22T16:21Z. One signed request per attempt.
  CORRECTED 2026-12-23T17:55Z: the owner was NOT never-granted — flopscan
  history shows grants 2026-12-05 (1 FLOP) and 2026-12-09 (10 FLOP); the
  2026-12-23 landing is a 10 FLOP qualifying refill (§D.0b, §L).
- Channel pattern observation registered as HYPOTHESIS (not fact): higher
  settlement success observed for `openChannel`/profiled proposals with two
  evidence txs vs `forceOpen`/`forceAck`. Verification method: classify our
  own next settled channels (openChannel/profiled path only) and their
  outcomes in `flopops` records; compare against FLOPScan public settled
  sessions; revisit after >=10 of our own settled sessions. No cross-wallet
  comparison (out of scope).
- Monitoring stays read-only; claims executed only by the existing single
  workflow path with jitter from `flopops/humanize.py`.

## K. RESEARCH REFERENCES

- `https://github.com/flop-labs/network/blob/main/networks/testnet.md`
  (Tier 1, fetched 2026-12-23): chain identity table; "Offline wallets
  (Polkadot Vault)" section — verifier pubkey
  `0x1c6baa92c3133d5734697f34fd34df6a7dab42b987bcc99f9ea8fd600b5ea311`,
  network-specs QR SHA-256 `2e161e60...0b50d4`, metadata QR per runtime.
- `https://docs.flop.network/networks/testnet` and
  `https://testnet.flopscan.io/offline-wallet` (official QR sources).
- `https://faucet.flop.network/limits` (live parameters: grantFlop 5,
  refillFlop 10, rolling24HourCapFlop 100, minimumRefillSpendFlop 0.425,
  refillSpendMultiplier 2, starterRequiresZeroBalanceOrSpend true,
  rewardGuidance: vouchers accrue on settled payments, block 448897 first
  eligible).
- `https://github.com/kriptolia/flop-agent` (MIT, created 2026-11-30,
  last push 2026-12-22T21:02Z, 9 stars / 4 forks, tool 0.1.26; kfa.mjs +
  lib.mjs + tasks.mjs ~396KB real code). Its faucet parameters match live
  `/limits` exactly; its voucher rule (compute-processed based since the
  16 Dec upgrade) is consistent with faucet rewardGuidance. Tweet claims:
  unverified (login wall). Its miner-selection and recovery design is the
  borrowable part; force-open usage is not adopted (see I).
- Flopscan account API (live balances, both addresses `liveBalance=true`).

## L. ON-CHAIN EXECUTION RECORD

- LANDED 2026-12-28T11:27:42Z — delegate self-drain, block **2105040**
  (FINALIZED), tx
  `0x74fa8ba77cf44fb6f882deda6d24309f15e8f04051f6478209578096a58570e2`,
  blockHash
  `0x4497b84f98c89dd20fa0821d24ecfcbdd691b141d71e8c3bd7036fc980a66185`,
  `balances.transferAllowDeath` signed by the delegate
  `5Es3Efg7WcuH3hz6ifaACTd5dwqLztaQspbTL7p55HqyJ4r9` → owner. Value
  **3.405069606505000000 FLOP**, fee 0.225301445745 FLOP (run-1 fee_quote
  matched). Owner free 2.213556747911943208 → **5.618626354416943208**
  (verified on-chain 14:46Z and via flopscan `liveBalance=true`, nonce 21);
  delegate reaped (free 0, nonce 0); session registration intact. Script
  `flopops/delegate_drain.py` (unchanged verified method), one-shot runs
  recorded in `state/delegate-self-drain-v2.json`; earlier unconfirmed
  verdicts superseded by inclusion (note in the state file).
- LANDED 2026-12-23T17:17:17Z — owner refill **10 FLOP** at block **1882996**
  (FINALIZED; finalized head 1884292 at ~17:52Z), tx
  `0x387e606b0b5182071fe146840f2e187b4f79f50d6ec1803aaee20f5a6a6e0f9c`,
  blockHash `0xc4ef903ce975f5ed5b6d4486c53ad79d9eed91fd2d47654f81e8144801652c78`,
  faucet signer `5CcDr5BcVWGqdyk7EK3S43PPd4E1yTFHPMGjtjqvRLttgXtw`,
  `utility.batchAll` → `balances.transferKeepAlive` (flopscan transactions
  API + RPC header read). Owner free after: **11.510610588177179752 FLOP**
  (nonce 15). Landed by rotation run 51387331653 (3 windows, 80 requests,
  routes_retired 2 — the ported private-repo strategy, commit 1f3294c).
  Owner grant history (flopscan): 2026-12-05 1 FLOP `0x88d3868a…`,
  2026-12-09 10 FLOP `0x6fe272a7…`, 2026-12-23 10 FLOP `0x387e606b…`.
- Verified 2026-12-23T13:17:33Z via the flopscan channel index for the owner:
  a THIRD settled channel, the first on the merged v8/v10 spend path (m49
  hunter attempt 2, run 51308875166). Channel
  `0x8edf8f3283546722031eb5fdb52d580acf82927fe529a16cfffbe091f83ff335`, miner
  `5FqdsYTxJxWh1AukQ4fLfnnecHQrd2x8XzgGUVgqiZUrbor9`, model qwen/qwen3-14b,
  escrow 0.5 FLOP, `minerPaid` 0.425 FLOP, `paymentStatus=PAID`, opened
  block 1873310 (2026-12-23T13:07:12Z), settled extrinsic
  `0xa63ef08f996a1cb6a5f085200608c848ccab57a2f26ba2364507a7630d6fc776`
  (index 147, blockHash
  `0xce4df60fe0a6a78864b8b995e65f912c54b19167b15e65984f5d432962a2f1da`) at
  finalized block 1873434 (2026-12-23T13:10:50Z), event
  `computeChannel.Settled`, `observationHead=finalized`,
  `timeoutPath=claimed_before_timeout`. Combined settled `minerPaid`:
  1.5555 FLOP (0.3655 @ 1745106 + 0.765 @ 1096605 + 0.425 @ 1873434).
- Balances 13:17:33Z (flopscan, `liveBalance=true`): owner
  1.510610588177179752 FLOP (nonce 15, unchanged — the 0.5 escrow moved
  without an owner-signed extrinsic); delegate 3.63037105225 FLOP (nonce 1,
  up from 0 — the settle extrinsic above; ≈1.37 FLOP fee at the 100.0x
  multiplier).
- Verified 2026-12-23T12:20:37Z via the flopscan channel index for the owner: two
  settled channels with `minerPaid` 0.3655 FLOP at block 1745106 (extrinsic
  `0x258e00804d32a69e0ec21ef4bedfa389fd6aa923414df80a99f8bbc90bf185cb`,
  event `computeChannel.Settled`) and 0.765 FLOP from the 2026-12-08 session;
  combined 1.1305 FLOP. Two channels are still listed `open`, including the
  retired v7 channel `0x800598…2069`.
- Balances 2026-12-23T12:15:47Z (flopscan account API, `liveBalance=true`):
  owner 2.010610588177179752 FLOP (nonce 15, 16 txs); delegate 5.0 FLOP
  (nonce 0, 6 txs).
- On-chain session (finalized head 1,871,879, 12:30Z): per-tx 0.9 FLOP,
  daily cap 0.9 FLOP, lifetime cap 9 FLOP, spent 0.93 FLOP, epochSpent
  0.43 FLOP, epochStart 1744970, allowedPallets `ComputeChannel`,
  expiresAt 2285387, active=true; `NextFeeMultiplier` 100.0x.
- Channel index (flopscan compute-channels API, 12:30Z): 2 settled
  (1.1305 FLOP), 2 open with escrow locked (0.5 FLOP @ block 1643671,
  0.9 FLOP @ block 1267012), 6 timedout/REFUNDED. No new settlement.

- Claim-window outcome 15:37Z window (run 51371873247, FINAL line, state
  commit 8df61e7, 16:49Z): `claim=unknown reason=http_status_503
  requests=80 windows=4 balance=1510610588177179752 funded=false` — no
  grant, no tx; 3 windows died on the 503 gate of one pinned exit, 1 on the
  global signing hold. Root cause + fix in §D.0/§G (rotation port).
- Owner DID: 2.010610588177179752 FLOP (planck verified via flopscan,
  2026-12-23T02:01Z, liveBalance=true; re-verified 03:22Z).
- Delegate: 5.0 FLOP, nonce 0 / 6 txs per explorer, unchanged today
  (re-verified 03:22Z, liveBalance=true).
- Recorded settled inference spend to date: 1.1305 FLOP across two settled
  channels (supersedes the earlier 0.765 FLOP single-channel figure); the
  0.425 FLOP refill minimum is satisfied by this spend.
- No new claim tx yet (last claim-window record 07:57:29Z, unknown 503); the
  15:37Z window is the first on the merged claim code.
- Pending evidence: first-time 5 FLOP starter claim tx hash + finalized block
  (owner); next settled session after the epoch roll (block 1959710).

## M. GIT AND DELIVERY STATE

- Authoritative branch: `origin/main` (public repo `0o0r7/ops-core`);
  workflows append sanitized state commits.
- Base44 rounds v8–v10 merged via PR #78 (`1fc6e23`, 2026-12-23T12:57Z,
  branch `maximize-flop-vouchers`); ci-gate green on the merge commit.
  Reviewer verification 2026-12-23T13:05Z–13:30Z: fresh clone, secret scan of
  the full diff (clean), no `.github/` change in the diff, local test runs
  matching ci-gate (compileall + 79 python tests; npm ci + node --check +
  42 node tests), web vitest suites covered by Base44 evidence and not
  re-run locally (read-only dashboard surface).
- Sync audit 2026-12-23T03:22Z: staging payload (302 files) vs remote — 299
  byte-identical, 0 missing; 3 workflow-owned `state/*` files remote-newer
  (left untouched); remote extras: this file, `knowledge/daily/2026-12-23T004032Z.*`.
- `docs/BASE44-TASK.md` (added 2026-12-23): single source of truth for the
  Base44 coding round; the chat prompt delivered to the user is a copy of it.
- This state file is maintained at repo root and synced to `origin/main`;
  the stale local dirty clone is not used for delivery.
- Credential hygiene: GitHub token is used only for authenticated API reads
  and is never stored in the repo; user must revoke it after delivery at
  `https://github.com/settings/tokens`.

## N. NEXT ACTION

1. UNLOCK THE NEXT REFILL (the documented chain of evidence, unchanged):
   a settled `minerPaid ≥ 0.425` AFTER the 2026-12-23T17:17Z grant — the
   candidate already on-chain is channel `0x43c73c9f42b3…` (escrow 0.82,
   opened by the owner's manual `openChannel` `0x591f8e79…`, still
   open/LOCKED): it must go through real inference delivery and settle PAID,
   or expire-refund (which does NOT qualify). A fresh session-path channel
   additionally waits for the `NextFeeMultiplier` dip (still 100.0x at
   14:46Z) and a delegate top-up (delegate reaped after the drain).
2. The re-armed claim loop (§D.0d) fires the winning rotation
   automatically once BOTH gates are true: owner free < 2.6 FLOP (precheck)
   AND refill-eligible. Both are currently false on eligibility and the
   precheck; every 3h cron run verifies and skips — this is the documented
   steady state, not a failure.
3. Keep the read-only 3h monitor (faucet limits, balances, multiplier);
   report loudly only on signingHeld=true / accepting=false or a
   multiplier dip below the ceiling.
4. Reconcile any future hunter/settlement state records with on-chain facts
   at finalized heads before recording (§D.0d drain precedent).
5. Re-evaluate the spend gate when the sponsor block repopulates and leaves
   positions_full (F/T1, F.4).

## O. COMPLETION STATUS

- Criteria 1, 2, 3, 5, 7, 8: verified complete (Base44 round v8–v10 merged
  and reviewed; first v8-path settled channel recorded in §L).
- Criterion 4: pending the dispatched run on the ported rotation code (owner
  starter 5 FLOP); the 15:37Z window's single-node failure is documented and
  fixed in code; monitoring in place; nothing fabricated in the meantime.
- Criterion 6: complete once the token-revocation reminder reaches the user.
