# FLOP Ops-Core — Coder Handoff Package (v1, public-repo edition)

Read this file completely before writing any code. It is binding for every agent.
Also read `AGENTS.md` and `docs/STANDARDS.md` — they are binding too.

## 0. Mission
FLOP testnet ops automation for the main DID (`5Cvpfskr…uEbfq`, wallet on-chain):
faucet claim in the ~19:23 UTC daily grant block, DID presence posts, real
inference spend (x402), escrow refund follow-up, plus a daily knowledge stack.
Goal: real, logged, on-chain activity on the main DID for airdrop eligibility.
**Compliance rule: no anti-abuse circumvention. Human-like, low-volume, jittered
timing. Never bypass rate limits or cooldowns — honor Retry-After always.
No proxy rotation, IP quota evasion, retry storms, or CAPTCHA bypass.**

## 0.1 Repository separation (critical)
- `0o0r7/ops-core` (this repo) = clean public baseline. Selected source files
  only; new history beginning at `e575631`.
- `0o0r7/ops-core-private` = legacy private repo. **Never make it public, never
  merge/mirror/push its history into this repo.**

## 1. Repo map (target state)
```
ops-core/
  flopops/            # Python ops engine
  identity/           # public DID document only; NO pem/keystore files allowed
  knowledge/          # daily knowledge stack (markdown, every claim has a reference URL)
  web/                # dashboard (React/Vite)
  docs/STANDARDS.md   # binding engineering standards
  docs/HANDOFF.md     # this file
  AGENTS.md           # binding agent rules (root)
  .github/workflows/
    ci-gate.yml           # standards enforcement (exists)
    credential-readiness.yml  # offline credential check (PR #1)
    flop-daily.yml        # claim + presence + spend, 2 windows/day with jitter
    knowledge-daily.yml   # crawl FLOP sources → knowledge/daily/
```

## 2. Hard rules (CI enforces; violations block merge)
1. **Secrets**: nothing secret in the working tree. Passphrases/PEMs come from
   GitHub Secrets only (`DID_PASSPHRASE`, `IDENTITY_PEM_MAIN`,
   `DID_WALLET_KEYSTORE_JSON`). Workflows write them to restricted temp files
   and clean up in `always()`.
2. **No plaintext private keys committed.** CI runs gitleaks on every push.
3. Network calls only through the shared HTTP helper (`timeout` mandatory).
4. All timing jitter comes from `flopops/humanize.py` (single source).
5. Sanitized state only, under `state/`; never commit raw API/faucet/wallet
   responses into logs, PRs, or step summaries.
6. Python: stdlib + pinned deps; no new heavyweight frameworks.
7. Commit convention: `<module>: <change>`.
8. Every workflow sets `timeout-minutes` and `concurrency` (cancel-in-progress)
   and least-privilege `permissions:`.

## 3. Task backlog (execute in order; one task per PR)

### T0 — CI gate — DONE on public repo (run 49356570651 green)

### T1 — Public security and credential migration
1. Review/merge PR #1 (credential-readiness).
2. Ensure the three Actions Secrets exist via a secure flow (owner-side entry;
   never paste credentials in chat).
3. Gitleaks on fresh clone + full public history = 0 findings; no PEM/keystore.
4. Sanitize every operational workflow/CLI output before enabling live runs.
5. Finish with reviewed PR + observed acceptance evidence.
Acceptance: credential-readiness passes on default branch; scans clean.

### T2 — Cockpit merge
Import `flop-participation-cockpit` web + knowledge source (no old history,
no secrets) → `web/` + `knowledge/`; merge its AGENTS lessons; archive the
source repo. Acceptance: `pnpm build` passes in `web/`.

### T3 — knowledge-daily workflow
Daily crawl of official FLOP docs, GitHub activity, official X account →
`knowledge/daily/YYYY-MM-DD.md`; every fact carries a source URL; new items only.
Acceptance: manual run produces a dated file with ≥3 valid sources.

### T4 — flop-daily v2 (humanized)
Two windows/day (grant block ~19:23 UTC + one randomized off-window probe),
jitter via `humanize.py`, shared timeout-aware HTTP helper, honor Retry-After /
cooldowns / caps, sanitized state only, main DID only. Schedule activation is
gated by the repository variable `T4_HUMANIZED_DAILY_SCHEDULE_APPROVED=true`; it is
unset by default. Manual runs require the default branch and an explicit
`grant` or read-only `probe` mode. No live run is part of PR review.

| Operation | Preconditions and policy | Failure behavior / evidence |
| --- | --- | --- |
| Faucet claim | Testnet metadata reports open; advertised genesis equals the pinned Testnet genesis; one signed claim request only; never retry a 429/unknown response before the faucet's cooldown/`Retry-After`. | Refused/unknown is recorded with status and sanitized reason; no raw response body is logged. |
| Balance | Query the main DID on the pinned Testnet genesis. | Unavailable balance hard-stops inference spend. |
| Presence | Main DID only; one signed post to the documented Technocore lobby route per 24 hours. | Cooldown and `Retry-After` are honored; no reward/eligibility inference. |
| Inference spend | Require a fresh miner-signed endpoint ad verified with the pinned FLOP SDK, matching Testnet genesis, miner account, verified model identity, fresh reachable HTTPS endpoint, fresh session info proof, active calibration, signed mailbox offer, and an active T6 `ComputeChannel` session. Session limits must be exactly 0.9 FLOP/transaction, 0.9 FLOP/day and 9 FLOP lifetime; reserve no more than 0.9 FLOP and stop on cap/circuit-breaker/reconciliation failures. | Any failed gate logs `spend_skipped=<reason>` and still permits claim/presence/balance. No proxy rotation, automatic retry, force-open, or retry storm. Final settlement evidence contains only transaction hash and finalized block. |
| State and secrets | Append one sanitized `FINAL` line to `state/faucet.log`; Actions secrets are written to mode-0600 temporary files and removed in an `always()` step. Only the exact three existing credential secrets and `SESSION_KEY_SEED_HEX` are read. | No raw wallet/API/miner response, credential, or prompt output enters logs, summaries, or commits. HTTP uses `flopops/http_helper.py`; chain RPC uses the pinned Substrate WebSocket client. |

The official public offer feed currently does not include endpoint ads. A
scheduled grant therefore performs claim, balance and presence, and skips
inference spend unless an independently supplied fresh signed ad is present.
Do not populate the manual ad input with secret data. A post-approval manual
grant run must be observed before setting `T4_HUMANIZED_DAILY_SCHEDULE_APPROVED=true`.
Acceptance: supervisor-approved PR; then one observed full cycle with a
sanitized `FINAL` result and finalized on-chain settlement evidence if all
spend gates pass. No spend is expected when a gate is unavailable.

### T5 — Dashboard (read-only)
`web/` reads public repo data via GitHub API (no client token): DID status,
claim age, spend, escrow, knowledge index. Deploy to GitHub Pages.
Acceptance: production build + live Pages route verified; artifacts leak-free.

### T6 — Session key registration
Idempotent agent-account/session-key registration per current official docs
(page: agent-accounts-and-spend-control), testnet only.
Acceptance: registration tx in Transaction History; no duplicate on re-run.

## 4. Review loop
One task = one PR → CI green + supervisor review → merge. Never mark a phase
complete without acceptance evidence.

## 5. Known facts (do not re-derive)
- Faucet grant block ≈ 19:23–19:27 UTC; 24h address cooldown; `ipCooldownSeconds=86400`.
- Cloudflare 1015 on shared Actions egress IPs; self-heals ~2h. Never retry-storm.
- Main DID last grant 2026-12-09T19:22:52Z. Spend so far: 0.7650 FLOP (airdrop metric).
- Operational workflows withheld from public repo until output handling is sanitized.
