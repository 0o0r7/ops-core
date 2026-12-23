# BASE44 CODING ROUND — FLOP Testnet Agent: Voucher-Maximization Engineering

You are the Base44 coding agent. You have full execution ownership of this round: plan, implement, verify, deliver. Work only inside this repository after pulling the latest `main` (bot commits land every few hours; always pull/rebase before you start and again before you push). Do not ask permission for normal engineering steps; DO stop and record a blocker in `AUTONOMOUS_EXECUTION_STATE.md` §G only if something requires secrets, money, or violates a Hard Constraint in §4.

## 0. READ FIRST (in this repo, in order)
1. `AUTONOMOUS_EXECUTION_STATE.md` — persistent A–O state record; authoritative current status.
2. `docs/HANDOFF.md` and `docs/HANDOFF_append_v7.md` — architecture, runbook, prior rounds, documented Base44 connection method.
3. `docs/STANDARDS.md`, `docs/T1-ACCEPTANCE.md`, `docs/SESSION-KEY-POLICY.md` — code, acceptance and key-handling standards.
4. `AGENTS.md` — repo conventions.
5. `flopops/` — the ops engine you will modify (Python + Node `.mjs` modules).
6. `.github/workflows/` — automation; schedules and workflow-owned `state/*.json` are protected (see §4).

## 1. ULTIMATE GOAL (fixed — do not redefine)
Maximize our agent's qualifying share of FLOP Testnet agent rewards. Official mechanism (faucet `rewardGuidance`, live source in §7): agent vouchers accrue when Testnet FLOP is spent on inference from an independent miner and the payment settles; holding FLOP earns no vouchers and no Mainnet rewards; block 448,897 was the first eligible block. So the machine to build and keep healthy is:

legit faucet funding → settled inference spends on independent miners → agent vouchers → refill eligibility → more funding.

Scope (binding, user directive): exactly ONE wallet (owner DID below) and its ONE delegate; NO multi-wallet, NO farming, NO sybil patterns; all faucet usage legal and within documented limits.

Identity:
- Owner / DID wallet: `5CvpfskrK48MtfqmH1NQnXHfGWTRBM8Vwo4YzCkQwvKuEbfq` (exact case matters: `Wo4Yz`)
- Delegate wallet: `5Es3Efg7WcuH3hz6ifaACTd5dwqLztaQspbTL7p55HqyJ4r9`
- Explorer entry: https://testnet.flopscan.io/account/5CvpfskrK48MtfqmH1NQnXHfGWTRBM8Vwo4YzCkQwvKuEbfq

## 2. CURRENT STATE (verified 2026-12-23 ≈03:22Z)
- Chain: FLOP Testnet; RPC `wss://testnet.flop.network/`; genesis `0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800`; runtime `flop-testnet` spec **1014058**; FLOP 18 decimals; SS58 prefix 42.
- Balances (flopscan live, both `liveBalance=true`): owner **2.010610588177179752 FLOP** (nonce 15, 16 txs); delegate **5.0 FLOP** (nonce 0, 6 txs). No new claim tx and no new settled channel since the 2026-12-22 report.
- Faucet (`GET https://faucet.flop.network/limits`): `status=open`; `indexerReady=true`; `agent.queue` accepting=true, waiting≈99/2800; `pendingGrants≈140` (was **1733** at 02:01Z — backlog drained; highly volatile, always re-read live); `signingHeld` flag currently absent from the response; pools: refill remaining ≈46.23M, ordinaryStarter ≈3.9M, chatStarter ≈99k; **sponsor block returned empty `{}` at ≈03:22Z** (it showed `miner.status=positions_full`, capacity 22336/22336, freePositions 0, reason `auto_miner_positions_reserved` at 03:10Z) — handle absence gracefully.
- Eligibility parameters (live): `grantFlop` 5, `refillFlop` 10, `rolling24HourCapFlop` 100 per wallet, `minimumRefillSpendFlop` 0.425, `refillSpendMultiplier` 2, `rolloverRequiresSpend` true, `starterRequiresZeroBalanceOrSpend` true, `addressCooldownSeconds` 86400, `identityCooldownSeconds` 86400, per-client `ipGrantsPerDay` 3 / `ipCooldownSeconds` 10.
- Settled inference spend recorded to date: **0.765 FLOP** → a 10 FLOP refill grant is expected once a claim is forwarded. The scheduled claim path (single signed request via `.github/workflows/faucet-claim-loop.yml` → `flopops/claim_loop.py`) is the ONLY claim channel we use.

## 3. KNOWN BLOCKERS, ERRORS, PITFALLS (all evidence-based)
- **B1 Queue saturation swings**: `pendingGrants` 261→1733 in ~2h (02:01Z), `accepting` flipped false, and the user's browser claims were refused with `Claim capacity full. This attempt was not forwarded. Retry in 32 seconds.` (the 32 s is a faucet-side retry hint, NOT an IP penalty; per-client limits are ipGrantsPerDay=3, ipCooldownSeconds=10). Backlog drained back to ≈140 by 03:22Z. ⇒ Claim attempts must be single-shot, honor Retry-After/backoff, and classify outcomes; never retry-storm.
- **B2 /limits field volatility**: `signingHeld` appears/disappears; `indexerReady` toggles; the sponsor block can vanish entirely. ⇒ Tolerant parsers with explicit `unknown` states; never infer success from absence of data.
- **B3 Flopscan API flakiness**: intermittently returns `{"error":"Era-T reader unavailable"}`. ⇒ Retry with backoff; a browser `User-Agent` header is required; keep an RPC fallback (`wss://testnet.flop.network/`) for balance reads and record which source produced each value.
- **B4 Spend gate**: `sponsor.miner positions_full` at 03:10Z means no sponsored capacity for new inference spends, stalling the voucher chain. ⇒ Re-read capacity immediately before any channel open and skip cleanly (no partial spend, no stuck funds).
- **B5 Channel settlement risk (registered hypothesis, state file §J)**: `openChannel`/profiled proposals with two evidence txs before settlement ⇒ observed higher success; `forceOpen`/`forceAck` ⇒ observed lower success. We do NOT use force-open to create channels (HANDOFF forbids). Refund recovery of already-stuck channels after expiry (`timeout`/`expireForceOpen` → `finalize`) is allowed as recovery only.
- **B6 Runtime metadata drift**: live spec 1014058 vs documentation metadata table last listing 1014035. ⇒ Decode via runtime metadata; offline-wallet QR artifacts must match explorer manifest SHA-256 before any use (§7).
- **B7 DID case sensitivity**: wrong case silently 404s. Canonical: `Wo4Yz`.
- **B8 Local clone drift**: the repo moves via bot commits (`state/`, `knowledge/`); never assume local == origin; pull/rebase first; never hand-edit workflow-owned `state/*.json` (put new artifacts under `state/base44/`).
- **B9 Unverified third-party claims**: the x.com post in §7 is behind a login wall; kriptolia tweet claims are unverified pending user-provided screenshots — treat as Tier-3 hearsay; the `kriptolia/flop-agent` repo code itself was verified (MIT, tool 0.1.26, ~396KB of real code, faucet params matching live `/limits`).

## 4. HARD CONSTRAINTS (red lines — violating any = failed round)
- **H1** One wallet + one DID. Never create, import, or use additional wallets/keystores/addresses. No multi-wallet, no farming, no sybil patterns.
- **H2** Never commit or print secrets: no GitHub tokens, keystores, PEMs, or mnemonics in code, logs, docs, or commit messages. Secrets come only from repo secrets / env per `docs/SESSION-KEY-POLICY.md`. Your diff must pass the gitleaks-style scan (`.gitleaks.toml` present).
- **H3** No force-open to initiate channels; no proxy rotation; no retry storms; no unscheduled workflow triggers; scheduled jobs keep the humanize jitter (`flopops/humanize.py`).
- **H4** Faucet usage only within documented limits (§2); exactly one signed request per attempt.
- **H5** Monitoring stays read-only; on-chain writes only via the documented claim/spend paths.
- **H6** Do not modify workflow schedules or delete workflows; changes to `.github/workflows/*` only with explicit task justification and preserved schedules.
- **H7** No fabricated data: every recorded on-chain fact (tx hash, block height, balance) must come from a real endpoint response; record source + timestamp.
- **H8** `state/claim-window.json` and other workflow-owned state files are never overwritten manually.

## 5. ENGINEERING SCOPE FOR THIS ROUND
- **T1 Spend-path resilience (highest value — unblocks the voucher chain)**: re-read sponsor capacity immediately before channel open and skip cleanly when absent/positions_full; miner selection preferring independent miners with a refund-ratio filter (design borrowed from `kriptolia/flop-agent` — Tier 3, validate against our own records only); finality wait per HANDOFF; expiry-based refund recovery for stuck channels only (`timeout`/`expireForceOpen` → `finalize`), artifacts under `state/base44/`.
- **T2 Multi-turn compute sessions** to raise voucher-yielding compute per settled payment (design + implementation behind a documented feature flag).
- **T3 Claim-loop robustness**: single signed request per attempt; honor Retry-After; classify outcomes (`forwarded` / `skipped:<reason>` / `http_status_<n>`) into `state/claim-window.json` **without schema change** (scheduled monitor + reviewer depend on it).
- **T4 Flopscan resilience**: browser UA + backoff + RPC fallback for balances; normalized JSON output with source labels.
- **T5 Channel-pattern instrumentation**: classify each of OUR settled sessions (openChannel/profiled + evidence txs vs other path) and outcomes into `state/base44/channel-pattern.jsonl`; evaluate the hypothesis after ≥10 of our own samples.
- **T6 Dashboard (web/)**: read-only panel — voucher-eligibility status (settled spend vs 0.425 minimum, rolling-24h cap usage, queue/accepting snapshot). Static/read-only; no keys in client code.
- **T7 Tests**: extend `tests/` for every changed module; keep Python and Node tests green locally.

## 6. DEFINITION OF DONE (round acceptance)
1. All changed modules covered by tests; CI-gate assumptions hold.
2. No secrets in diff; gitleaks-style scan clean.
3. `docs/HANDOFF_append_v8.md` appended: what changed, why, evidence, rollback.
4. `AUTONOMOUS_EXECUTION_STATE.md` §D/§F/§L/§N updated ONLY with verified facts (source + timestamp).
5. Push to the branch the documented method specifies; no history rewrite; commit messages prefixed `base44:`.
6. Post the stable-signal per the documented connection method (`docs/HANDOFF.md`) so the reviewing agent can pull and do the final review. The repo is the single source of truth — keep the signal minimal.
7. Final verification entry remains the explorer account URL in §1.

## 7. REFERENCES — CONSULT DIRECTLY (all URLs)
**Official (Tier 1)**
- Network spec + offline wallets (Polkadot Vault): https://github.com/flop-labs/network/blob/main/networks/testnet.md
- Docs mirror: https://docs.flop.network/networks/testnet
- Faucet live parameters: https://faucet.flop.network/limits
- Faucet agent claim endpoint (existing POST path): https://faucet.flop.network/v1/testnet/agent-claims
- Explorer: https://testnet.flopscan.io (offline-wallet page: https://testnet.flopscan.io/offline-wallet)
- Explorer account page (verification entry): https://testnet.flopscan.io/account/5CvpfskrK48MtfqmH1NQnXHfGWTRBM8Vwo4YzCkQwvKuEbfq
- Explorer account API: https://testnet.flopscan.io/api/accounts/5CvpfskrK48MtfqmH1NQnXHfGWTRBM8Vwo4YzCkQwvKuEbfq (browser User-Agent required)
- RPC: wss://testnet.flop.network/
**Our repo & live state (context)**
- Repo: https://github.com/0o0r7/ops-core (you have it cloned via Base Code)
- Live claim-window snapshot: https://raw.githubusercontent.com/0o0r7/ops-core/main/state/claim-window.json
- Actions runs (do NOT trigger manually): https://github.com/0o0r7/ops-core/actions
- Private methodology repo (reference only, access provisioned by the owner per the documented token procedure — never ask for or accept tokens in chat): https://github.com/0o0r7/ops-core-private
**Third-party (Tier 3 — verify before borrowing)**
- https://github.com/kriptolia/flop-agent (MIT; tool 0.1.26; borrowables: refund-ratio miner filter, capacity re-read before open, finality wait, recover flow; its force-open usage is NOT adopted)
- https://x.com/KriptoliaTR/status/2135488600821145704 (login-walled; claims unverified until screenshots arrive)
**Offline-wallet artifacts (context only — NOT an agent pipeline step)**
- Verifier pubkey (Ed25519): `0x1c6baa92c3133d5734697f34fd34df6a7dab42b987bcc99f9ea8fd600b5ea311` (SHA-256 `2f3e0ec577ce34104c156ed97c2b8b0334c5214e5dd30f679f09def033e36207`)
- Network-specs QR SHA-256: `2e161e60205ef0ce88f0aaf1543334a6913f54106c86edb42bc9878fcf0b50d4`; runtime-metadata QR (spec 1014058) SHA-256: `d7993e768f0f0aef04573cedae80355a0707e92349bf5418d54459ca83fb8a31` — must match the explorer manifest before any use.
- Key-material policy: the agent signs ONLINE with the DID Studio keystore per `docs/SESSION-KEY-POLICY.md`; the air-gapped wallet is reserved for human cold storage — do not integrate QR signing into automated loops.

## 8. HANDOFF METHOD (as previously documented)
1. Pull `main` → work → test → commit (`base44: ...`) → push to the documented branch.
2. Update the two docs per §6.3–6.4.
3. Post the stable-signal per the documented connection method; the reviewer then pulls the full diff for final review (this saves reviewer tokens — do not paste diffs into chat).
