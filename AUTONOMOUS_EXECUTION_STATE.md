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
4. Claim landing tracked: delegate balance increase recorded with real tx hash
   and finalized block, OR external blocker documented with continued
   read-only monitoring. PENDING (external queue state).
5. Browser "Claim capacity full" mitigation strategy documented. DONE.
6. State file sanitized, synced to remote; GitHub token revocation reminder
   delivered. DONE (reminder pending in final report).
7. Base44 coding round: brief pushed (`docs/BASE44-TASK.md`); round v8 (T1–T7)
   implemented on the working branch with tests green and
   `docs/HANDOFF_append_v8.md` appended. PENDING reviewer pull + review per §F.5.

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

1. Track claim landing: when `agent.queue.accepting=true` and queue drains,
   one signed refill claim via the existing faucet-claim-loop path (single
   request, honor Retry-After / cooldowns). Verify delegate balance +10 FLOP
   via flopscan, record tx hash + finalized block.
2. Adopt from kfa (design only, no code yet; all compatible with HANDOFF):
   refund-ratio miner filter, capacity re-read immediately before channel
   open, finality wait before opening, expiry-based refund recovery
   (`timeout` / `expireForceOpen` then `finalize`), multi-turn compute
   sessions to raise voucher-yielding compute.
3. Channel-pattern hypothesis validation on our own settlements only (see I).
4. Re-evaluate spend path when `sponsor.miner.status` leaves positions_full.
5. Base44 round v8 is implemented on the working branch (T1–T7; evidence and
   rollback in `docs/HANDOFF_append_v8.md`): review the diff — no secrets, tests
   green, HANDOFF appended, §D/§L updated with verified facts only — then
   integrate and resume the claim/spend loop.
5a. v9 (`docs/HANDOFF_append_v9.md`): review and merge the claim-loop
   transient-error fix (`flopops/claim_loop.py`, `tests/test_claim_loop.py`)
   so the scheduled claim window keeps its state record on a metadata
   network blip.
5b. v10 (`docs/HANDOFF_append_v10.md`): review and merge the claim-rule
   correction and discovery fixes (`daily_cycle.py`, `claim_loop.py`,
   `independent_pick.py`, tests) so the scheduled claim window and the v8
   settlement workflow use the faucet's real rules and can see the 0.5 FLOP
   offers.
6. After 10 of our own resolved sessions, run
   `node flopops/channel_pattern_report.mjs` over
   `state/base44/channel-pattern.jsonl` and record the hypothesis verdict. Keep
   `FLOP_MULTI_TURN` unset until the operator approves a sequential-session loop.

## G. BLOCKERS

- CLASS 3 (external): agent queue backlog swings (pendingGrants 261→1733→≈140
  within hours); browser claims refused with "Claim capacity full. This
  attempt was not forwarded. Retry in 32 seconds." — saturation semantics, not
  an IP ban (ipGrantsPerDay=3, ipCooldownSeconds=10).
- CLASS 3 (external): sponsor miner positions_full at 03:10Z; sponsor block
  empty at 03:22Z — inference-spend gate impaired; blocks the spend→refill
  chain of evidence. At 12:27Z sponsor reports `automatic_full` with
  `freePositions=25042`, so the capacity gate is not the blocker now.
- CLASS 1 (fixed on branch) 12:57Z: the false `no_candidate` was a discovery
  bug — `/api/miners` default page 77/711 and mailbox default 20/~5.7k rows
  hid every ≤0.9 FLOP offer. `all=1` + mailbox paging + 0.5 floor fixed; live
  discovery now selects a 0.5 FLOP offer. Needs merge to main for the v8
  workflow to use it.
- CLASS 3 (external): `NextFeeMultiplier` at the 100x ceiling (timeout-recovery
  fee gate ≤23x unmet); the v8 gate ceiling is 100x. Policy migration to
  3.5/4/9 is prohibited until post-revocation counter retention is proven
  (HANDOFF T6). The registered 0.9/0.9/9 policy still fits a 0.5 FLOP offer
  (0.9 FLOP daily available after the epoch roll).
- CLASS 1 (fixed on branch) 12:53Z: the claim gate logic contradicted the
  faucet rules (24h cooldown after finalized, 24h reconciliation park after a
  503 "not forwarded"). Corrected per HANDOFF_append_v10; needs merge to main.
- CLASS 1 (fixed on branch) 12:32Z: `claim_loop` aborted the whole window on a
  pre-request `HTTPClientError` from `fetch_faucet_metadata` (run 51300541672,
  09:41Z) and wrote no state; fixed in `flopops/claim_loop.py` with
  `tests/test_claim_loop.py` (HANDOFF_append_v9). Needs review + merge to main
  for the scheduled workflow to use it.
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

- Owner DID: 2.010610588177179752 FLOP (planck verified via flopscan,
  2026-12-23T02:01Z, liveBalance=true; re-verified 03:22Z).
- Delegate: 5.0 FLOP, nonce 0 / 6 txs per explorer, unchanged today
  (re-verified 03:22Z, liveBalance=true).
- Recorded settled inference spend to date: 1.1305 FLOP across two settled
  channels (supersedes the earlier 0.765 FLOP single-channel figure); the
  0.425 FLOP refill minimum is satisfied by this spend.
- No new claim tx and no new settled channel since the 2026-12-22 report.
- Pending evidence: refill claim tx hash + finalized block; next settled
  session tx hash + finalized block.

## M. GIT AND DELIVERY STATE

- Authoritative branch: `origin/main` (public repo `0o0r7/ops-core`);
  workflows append sanitized state commits.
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

1. Scheduled monitoring (job 583673) continues; when queue conditions hold
   (accepting=true, backlog drained), the faucet-claim-loop path lands the
   10 FLOP refill; record tx hash + finalized block in §L and
   `state/claim-window.json`.
2. Review and integrate the v8 round (T1–T7) per §F.5; the branch is pushed
   with tests green and no secrets in the diff.
3. Re-evaluate the spend gate when the sponsor block repopulates and leaves
   positions_full (F/T1, F.4).

## O. COMPLETION STATUS

- Criteria 1, 2, 3, 5: verified complete.
- Criterion 4: pending on external queue reopening (CLASS 3); monitoring in
  place; nothing fabricated in the meantime.
- Criterion 6: complete once the token-revocation reminder reaches the user.
- Criterion 7 (Base44 round): round v8 implemented on the working branch
  (T1–T7, tests green, `docs/HANDOFF_append_v8.md`); awaiting reviewer pull and
  review per §F.5.
