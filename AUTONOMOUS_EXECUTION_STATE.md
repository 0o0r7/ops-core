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
7. Base44 coding round initiated: `docs/BASE44-TASK.md` handoff brief pushed to
   `origin/main`; copy-paste prompt delivered to user. PENDING (awaiting Base44
   stable signal, then reviewer pull + review per §F.5).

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

## D. CURRENT PROJECT STATUS (verified 2026-12-23T02:01Z)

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
5. Base44 coding round (brief: `docs/BASE44-TASK.md`): after the stable
   signal per the documented method, pull the diff and review — no secrets,
   tests green, HANDOFF appended, §L updated with verified facts only; then
   integrate and resume the claim/spend loop.

## G. BLOCKERS

- CLASS 3 (external): agent queue backlog swings (pendingGrants 261→1733→≈140
  within hours); browser claims refused with "Claim capacity full. This
  attempt was not forwarded. Retry in 32 seconds." — saturation semantics, not
  an IP ban (ipGrantsPerDay=3, ipCooldownSeconds=10).
- CLASS 3 (external): sponsor miner positions_full at 03:10Z; sponsor block
  empty at 03:22Z — inference-spend gate impaired; blocks the spend→refill
  chain of evidence.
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
- Refill eligibility = at least 0.425 FLOP settled spend since last grant
  (0.765 FLOP recorded) -> expected refill grant 10 FLOP; rolling 24h cap
  100 FLOP per wallet; one signed request per attempt.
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

- Owner DID: 2.010610588177179752 FLOP (planck verified via flopscan,
  2026-12-23T02:01Z, liveBalance=true; re-verified 03:22Z).
- Delegate: 5.0 FLOP, nonce 0 / 6 txs per explorer, unchanged today
  (re-verified 03:22Z, liveBalance=true).
- Recorded settled inference spend to date: 0.765 FLOP (airdrop metric).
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
2. Wait for the Base44 stable signal per the documented method; then pull,
   review per §F.5, and integrate per the documented branch/PR flow.
3. Re-evaluate the spend gate when the sponsor block repopulates and leaves
   positions_full (F/T1, F.4).

## O. COMPLETION STATUS

- Criteria 1, 2, 3, 5: verified complete.
- Criterion 4: pending on external queue reopening (CLASS 3); monitoring in
  place; nothing fabricated in the meantime.
- Criterion 6: complete once the token-revocation reminder reaches the user.
- Criterion 7 (Base44 round): initiated — brief pushed; awaiting stable
  signal.
