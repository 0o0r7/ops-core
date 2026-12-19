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
| Inference spend | Require a fresh miner-signed endpoint ad verified with the pinned FLOP SDK, matching Testnet genesis, miner account, verified model identity, fresh reachable HTTPS endpoint, fresh session info proof, active calibration, signed mailbox offer, and an active T6 `ComputeChannel` session. The approved runner policy is exactly 3.5 FLOP/transaction, 4 FLOP/day and 9 FLOP lifetime; reserve no more than 3.5 FLOP, bounded further by remaining on-chain limits. The existing registration evidence remains 0.9/0.9/9 and blocks spending until a separately verified on-chain policy migration and stop on cap/circuit-breaker/reconciliation failures. | Any failed gate logs `spend_skipped=<reason>` and still permits claim/presence/balance. No proxy rotation, automatic retry, force-open, or retry storm. Final settlement evidence contains only transaction hash and finalized block. |
| State and secrets | Append one sanitized `FINAL` line to `state/faucet.log`; Actions secrets are written to mode-0600 temporary files and removed in an `always()` step. Only the exact three existing credential secrets and `SESSION_KEY_SEED_HEX` are read. | No raw wallet/API/miner response, credential, or prompt output enters logs, summaries, or commits. HTTP uses `flopops/http_helper.py`. Since PR #11, balance reads use the Substrate client over HTTPS at `https://testnet.flop.network/` and verify the pinned Testnet genesis. |

The official public offer feed currently does not include endpoint ads. A
scheduled grant therefore performs claim, balance and presence, and skips
inference spend unless an independently supplied fresh signed ad is present.
Do not populate the manual ad input with secret data. A post-approval manual
grant run must be observed before setting `T4_HUMANIZED_DAILY_SCHEDULE_APPROVED=true`.
Acceptance: supervisor-approved PR; then one observed full cycle with a
sanitized `FINAL` result and finalized on-chain settlement evidence if all
spend gates pass. No spend is expected when a gate is unavailable.

#### T4-SPEND evidence — 2026-12-16

The preflight verified `main` at `c384b0d455a8889da7dbaa99d21dfffcfc186188`.
A read-only [faucet limits check](https://faucet.flop.network/limits) returned
HTTP 200, `faucet.funded=true`, `faucet.status=open`,
`sponsor.miner.status=low_balance`, and `faucet.agent.queue.accepting=true`.
The published starter rule was `"starterRequiresZeroBalanceOrSpend": true`
under `faucet.agent`. The wallet already held
`8510982508365363364` planck (8.510982508365363364 FLOP), so the starter
zero-balance condition was not met. No eligibility test required a claim.

Faucet nonce `1797345241000` was originally parked as
`reconciliation_required`. The December 18 finalized-chain review in
`state/faucet-reconciliation.json` found no 10 FLOP credit: the DID account's
free balance and nonce were identical before the request and through December
17, and no DID-signed transaction appears in the indexed interval. The original
503 and same-nonce reconciliation results remain unchanged in `state/faucet.log`.
The reviewed evidence releases the claim lock only for a new nonce. The old
nonce is retired in code and cannot be replayed.
Inference spend requires an operator-supplied fresh signed miner endpoint
advertisement, verified identity, endpoint proof and calibration, and
visible T6 limits before escrow (0.9 FLOP per transaction, 0.9 FLOP daily,
9 FLOP lifetime). This task had no such ad and the miner sponsor reported
low balance. No escrow or inference settlement was recorded.

- [Run 49558321199](https://github.com/0o0r7/ops-core/actions/runs/49558321199). State commit [`354b795`](https://github.com/0o0r7/ops-core/commit/354b795). Probe. Balance read succeeded. The old readiness parser reported an unknown faucet status.

  ```text
  2026-12-15T14:05:06Z|FINAL|mode=probe|chain=testnet|claim=not_attempted|balance=8510982508365363364|presence=not_attempted|spend=not_attempted|faucet_status=unknown
  ```

- [Run 49563419265](https://github.com/0o0r7/ops-core/actions/runs/49563419265). State commit [`c4f88cc`](https://github.com/0o0r7/ops-core/commit/c4f88cc). Probe. Balance read failed over the former WebSocket path.

  ```text
  2026-12-15T14:29:44Z|FINAL|mode=probe|chain=testnet|claim=not_attempted|balance=unavailable|presence=not_attempted|spend=skipped|faucet_status=open|preflight=cycle_failed|spend_reason=cycle_failed
  ```

- [Run 49564365094](https://github.com/0o0r7/ops-core/actions/runs/49564365094). State commit [`c67a5d8`](https://github.com/0o0r7/ops-core/commit/c67a5d8). Grant. The faucet returned HTTP 503. The legacy refusal label does not establish a definitive outcome. Presence was off-chain.

  ```text
  2026-12-15T14:34:05Z|FINAL|mode=grant|chain=testnet|claim=refused|balance=unavailable|presence=posted|spend=skipped|claim_reason=http_503|claim_retry_after_s=33|spend_reason=balance_unavailable|spend_skipped=balance_unavailable|claim_nonce=1797345241000
  ```

- [Run 49567174801](https://github.com/0o0r7/ops-core/actions/runs/49567174801). State commit [`41dae49`](https://github.com/0o0r7/ops-core/commit/41dae49). Same-nonce reconciliation. The faucet returned HTTP 503 again. No settlement evidence was returned.

  ```text
  2026-12-15T14:47:11Z|FINAL|mode=reconcile|chain=testnet|claim=unknown|balance=8510982508365363364|presence=not_attempted|spend=skipped|claim_reason=http_status_503|claim_retry_after_s=32|spend_skipped=reconcile_mode|claim_nonce=1797345241000
  ```

- [Run 49757597833](https://github.com/0o0r7/ops-core/actions/runs/49757597833). State commit [`3aaa49c`](https://github.com/0o0r7/ops-core/commit/3aaa49c). T4-SPEND probe. HTTPS balance read succeeded and the faucet indexer reported unavailable.

  ```text
  2026-12-16T08:52:33Z|FINAL|mode=probe|chain=testnet|claim=not_attempted|balance=8510982508365363364|presence=not_attempted|spend=not_attempted|faucet_status=indexer_unavailable
  ```

- [Run 49757851048](https://github.com/0o0r7/ops-core/actions/runs/49757851048). State commit [`dca42ff`](https://github.com/0o0r7/ops-core/commit/dca42ff). T4-SPEND grant. The parked claim was skipped, presence was skipped due to its cooldown, and spend was skipped because the endpoint advertisement was missing.

  ```text
  2026-12-16T08:53:52Z|FINAL|mode=grant|chain=testnet|claim=skipped|balance=8510982508365363364|presence=skipped|spend=skipped|claim_reason=claim_requires_reconciliation|presence_reason=presence_cooldown|spend_reason=endpoint_ad_missing|spend_skipped=endpoint_ad_missing
  ```

No T4 transaction hashes were recorded in these runs. Cumulative recorded T4 inference spend is 0 FLOP.

#### Fixed-egress faucet preflight

The read-only `faucet-proxy-preflight` workflow fetches `PROXY_SUB_URL` once,
selects the first parsed node before contacting the faucet, and sends one GET
to `/limits` through a local sing-box proxy. The client binary is pinned by
SHA-256. A failed route, quota response, or transport error ends the run with
no replacement node. The workflow does not sign, submit, or retry a claim and
does not write repository state. Temporary proxy configuration is removed.

This preflight is separate from `flop-daily` and cannot initiate a claim. The
December 9 successful grant predates the December 15 uncertain request and
does not serve as its reconciliation evidence.

The grant path now fetches the same subscription once after the claim cooldown
gate, selects one route, and keeps it for `/chain`, `/limits`, the signed claim,
and any receipt reads. A route setup failure skips the claim before signing or
assigning a new nonce. A 429 or uncertain POST result ends the attempt; the
runner does not switch nodes or submit another claim. The local proxy client
is checksum-pinned and its temporary configuration is removed in the workflow.

#### Fixed-egress grant acceptance — 2026-12-18

PRs #47, #48, and #49 were merged after green CI. The read-only
[proxy preflight run 50208062505](https://github.com/0o0r7/ops-core/actions/runs/50208062505)
reported `FINAL|proxy_preflight=passed|faucet=open|claim=not_attempted`.
The single subsequent manual
[grant run 50209667376](https://github.com/0o0r7/ops-core/actions/runs/50209667376)
completed on `main` and committed its sanitized state as
[`8d82fe8`](https://github.com/0o0r7/ops-core/commit/8d82fe8524d1d62cda99d8258b764ec35935122a):

```text
2026-12-18T02:29:03Z|FINAL|mode=grant|chain=testnet|claim=refused|balance=7175988686114506249|presence=posted|spend=skipped|claim_reason=http_403|spend_reason=endpoint_ad_missing|spend_skipped=endpoint_ad_missing|claim_nonce=1797560933000
```

The run made no confirmed faucet grant or inference settlement. The HTTP 403
body was intentionally not logged, so its exact application reason is unknown.
The public [faucet limits](https://faucet.flop.network/limits) at the time
reported `faucet.status=open`, `funded=true`, `queue.accepting=true`,
`starterRequiresZeroBalanceOrSpend=true`, and
`minimumRefillSpendFlop=0.425`. The public
[channel index](https://testnet.flopscan.io/api/compute-channels?agent=5CvpfskrK48MtfqmH1NQnXHfGWTRBM8Vwo4YzCkQwvKuEbfq&limit=30&offset=0)
listed one settled channel with `minerPaid=0.765 FLOP`, updated on
2026-12-08T13:50:09Z. It predates the documented December 9 grant and is not
evidence of qualifying spend after that grant. No second claim was dispatched.

The [m49 offer feed](https://mailbox.testnet.flop.network/api/session-offers?miner=5DegktgyqcFjEwYZSe9QxSc8rHSz26w9xe3K94yQRoGUmXKG&limit=10)
returned zero rows in a read-only December 18 query. No settlement attempt was
made. The next inference run still requires a fresh signed offer, endpoint
admission proof, available miner capacity, and a fresh fee-reserve quote.

#### T4-SPEND m49 preflight — 2026-12-16

A read-only query of the [m49 mailbox offers](https://mailbox.testnet.flop.network/api/session-offers?miner=5DegktgyqcFjEwYZSe9QxSc8rHSz26w9xe3K94yQRoGUmXKG&limit=10)
found a miner-signed direct offer for `qwen/qwen3-14b` at precision 2. At Testnet
block `1486621`, the first offer satisfying a minimum escrow of at most 3.5 FLOP
and an expiry beyond block `1486821` had nonce `4362405242440940985`, minimum
escrow `470000000000000000` planck, maximum duration `3600` blocks, and expiry
block `1486970`. The pinned SDK 0.17.1 verified the offer signature against the
Testnet genesis. The mailbox returned `venue: null` and `venueVerified: false`.
Offer freshness must be checked again before use because it is block bounded.

Two read-only `chain_getHeader` JSON-RPC requests were sent by HTTP POST to
identify the current block. No miner endpoint POST or transaction was sent.
The CLI was initially unavailable, so `@flop-labs/cli@0.12.2` was installed in
an isolated temporary directory. The requested command, with the selected
nonce and Testnet profile, exited before its action handler with this complete
error (no miner POST or transaction occurred):

```json
{
  "ok": false,
  "code": "INVALID_INPUT",
  "message": "error: unknown option '--offer-nonce'",
  "retryable": false,
  "next": "run `flop --help`"
}
```

This CLI version cannot pin the selected offer nonce through `session run`.
The registered T6 session still records 0.9 FLOP per transaction and per day;
its separately proposed cap revision is not active. No signed endpoint ad gate
was reached, and there is no new transaction hash from this preflight.

#### Temporary supervisor review — 2026-12-16

The owner delegated supervisor authority for this continuation. PR #13 was
reviewed and squash-merged as `a8e11fb`; PR #14 was reviewed, its import conflict
with #13 was resolved while retaining both helpers, and it was squash-merged as
`38d0a44`. Focused SDK-layout and planck-cap tests passed; all PR CI checks
passed. Main CI [run 49778245425](https://github.com/0o0r7/ops-core/actions/runs/49778245425)
passed after the cap revision.

The runner now enforces 3.5/4/9, but `state/session-registration.json` still
records the original 0.9/0.9/9 registration. `register_session.py` also retains
the old policy and returns early for an existing delegate; dispatching that
workflow would not migrate it. No registration workflow was dispatched and no
on-chain limit update is claimed. A migration must verify existing cumulative
spend and preserve the 9 FLOP lifetime ceiling across any session replacement.

The [m49 ad request](https://github.com/flop-labs/network/issues/3771#issuecomment-7767575362)
was visible without an operator reply at this check. Bounded GET requests to the
m49 mailbox feed failed with `network_unavailable`, including a check outside
the sandbox; no fresh offer or endpoint advertisement was obtained. No live
miner POST, escrow, settlement, schedule change or repository-variable change
was made during this supervisor review.

#### T6 policy migration implementation

The `session-registration` workflow accepts `migrate=true` on main. The existing
`prepare/sign/submit` stages then prepare immutable evidence, revoke the original
session, and create the replacement respectively. This is a one-shot operation;
never redispatch after an uncertain outcome. Pending transaction fingerprints and
finalized records are retained under `state/session-migration/`, while the original
`state/session-registration.json` remains unchanged. The sign stage performs a
live revocation in migration mode; it is not an offline signing operation.

The migration reads the owner/delegate `Sessions` storage at finalized block hashes.
After finalized revocation, the runtime must still expose the revoked session's
`spent` and `epoch_spent` counters. If it deletes these counters, migration stops
without creating a replacement; this runtime behavior has not been verified live.
Do not dispatch migration before reviewing that compatibility requirement. No
pre-revocation snapshot is substituted for missing post-revocation consumption.
The replacement cap is exactly `9e18 - spent` planck. A nonzero `epoch_spent`,
identity/scope mismatch, insufficient remaining lifetime budget, or a pending
transaction record stops the process. The first implementation supports one
migration only and does not renew or reset a completed migration.

The repository spend runner reads the new finalized `registered.json` record,
verifies that carried consumption plus the replacement cap equals 9 FLOP, and
requires the actual session cap to match that record. Its signed-ad, offer,
endpoint-proof, calibration and current allowance gates remain mandatory. No raw
CLI execution is an authorized substitute. Recheck issue #3771 before each live
execution. This implementation is not evidence that migration or settlement ran.

#### First settlement using the existing T6 session

PR #16 was merged as `7f8a5be`, but migration dispatch is prohibited until deployed
runtime counter retention after revocation is proven. The SDK 0.17.1 source exposes
revoke/create and ordinary session reads; it does not establish post-revocation
counter retention. No migration has been dispatched.

Migration is not a prerequisite for a small first settlement. The runner can use
the original registered 0.9/0.9/9 policy when no migration evidence exists, or the
finalized migrated policy with carried lifetime consumption. Any incomplete or
malformed migration evidence blocks fallback. The current on-chain policy must
match the selected registration, and the budget is bounded by that policy and
current per-transaction, daily and lifetime remaining allowances. These checks
run again before escrow. All signed-ad, offer, identity, proof and calibration
gates remain required. A historical 0.47 FLOP offer is not a fresh admission or
settlement approval by itself.

At this continuation's check, issue #3771 still contained only the owner's ad
request, and the fresh bounded m49 mailbox GET returned `network_unavailable`.
No valid fresh ad/offer pair was obtained and no live spend was attempted.

#### Authorized m49 offer/proof substitution

The supervisor authorized the one-shot `m49-settlement` workflow to run in GitHub
Actions, since Cloud sandbox TCP failures do not establish a mailbox outage.
This path is pinned to miner `5DegktgyqcFjEwYZSe9QxSc8rHSz26w9xe3K94yQRoGUmXKG`,
endpoint `https://m49.flopmesh.com`, model `qwen/qwen3-14b`, offer nonce
`9148980730884481757`, escrow 0.85 FLOP, original 0.9/0.9/9 policy, prompt
`Say hello.`, and max-tokens 32. No alternate nonce is selected automatically.

Pending an operator reply on #3771, the signed endpoint-ad requirement is
explicitly substituted by a miner-signed offer binding the enclave key plus a
fresh SDK-verified endpoint challenge response signed by that enclave key. The
proof must bind the expected genesis, miner and full registry model identity.
The SDK still verifies offer signature, fee profile and unspent nonce. Expiry
must exceed the finalized block by more than 200 blocks, and the offer is fetched
again before escrow. Calibration and current session allowance checks remain.
Evidence records `admission=signed_offer_plus_live_endpoint_proof`; it must never
be described as a verified signed endpoint advertisement. A durable intent stops
repeat executions. Any rate-limit/Retry-After or uncertain outcome stops progress.
This is not permission to dispatch migration or change schedule variables.

#### m49 Actions attempt — 2026-12-17

The authorized offer/proof substitution was implemented in PR #18, merged as
`fa68a8d` after green CI. Eight Node tests passed. Gitleaks initially classified
the exact supervisor-published enclave verification key as a generic API key;
an exact-match exception for that public key resolved the false positive.
No private key or credential value was added.

Exactly one manual execution was dispatched on main:
[run 49948068741](https://github.com/0o0r7/ops-core/actions/runs/49948068741).
The operator-thread check passed: #3771 still contained only our ad request.
The bounded, proxy-free mailbox GET from GitHub Actions returned HTTP 403 with
no Retry-After at `2026-12-17T01:09:52Z`. No retry or alternate nonce was attempted.
This is an HTTP refusal in the Actions environment, not the Cloud sandbox TCP
failure and not proof of a general mailbox outage.

The job stopped before committing a spend intent or invoking the repository
runner. Nonce `9148980730884481757` could not be independently retrieved or
verified. Signature, unspent status, expiry margin, endpoint proof, calibration
and current allowance gates were not established by this execution. There was
no SDK rejection, runner FINAL, state commit, miner POST or on-chain transaction.
No settlement hash or finalized settlement block exists for this attempt; no
inference spend was incurred. Migration dispatch, schedules and repository
variables were not changed. Resume only after reviewing the HTTP refusal and
re-establishing fresh authorized offer and admission evidence.

#### Three-host diagnostic and supervisor-supplied offer

The diagnostic workflow was added in PR #20 (`a8d1d71`). Exactly one
[Actions diagnostic run 49949339199](https://github.com/0o0r7/ops-core/actions/runs/49949339199)
made one bounded, proxy-free HEAD request per host. Results: mailbox `/` HTTP 404,
m49 `/` HTTP 401, gateway `/` HTTP 200; all curl exits were zero, no Retry-After.
This establishes HTTP reachability for those HEAD requests, not functional RPC
or proof readiness. The all-three-403 stop condition was not met. No mailbox
GET was repeated by this diagnostic.

The supervisor authorized supplying the full public offer response as the
`offer_json` workflow input instead of fetching mailbox offers. The updated exact
nonce is `6016531560315586640`, escrow 0.47 FLOP, advertised expiry 1516630 and
maxDuration 3600; all other miner/model/enclave and original-session caps remain.
The supplied signature was checked locally with SDK 0.17.1 and pinned genesis;
it verified, and changing a signed expiry field failed verification. Freshness
and unused status are separate chain checks and are not established by this test.

The runner verifies the supplied signature before connecting to RPC and records
`offer_source=supervisor_supplied_verified_offline`. A local source adapter supplies
only the selected signed row to the pinned SDK offer verifier; it sends no network
GET to the mailbox. The SDK continues to check runtime fee profile, signature,
model, precision and unused nonce at a finalized head. The >200-block margin and
chain recheck immediately before escrow remain. The original signed-offer plus
live endpoint-proof admission substitution remains explicit. Public raw input is
read from the workflow event file into a temporary file, not interpolated into
shell commands, printed in logs or committed as a raw response. It is removed in
an always step. No migration, schedule or variable change is authorized.

#### Supplied-offer Actions result — 2026-12-17

PR #21 was merged as `6d69847` after green CI (ten Node tests passed). Exactly one
supplied-offer execution ran on main:
[run 49950054659](https://github.com/0o0r7/ops-core/actions/runs/49950054659).
The #3771 recheck still found no operator reply. No network mailbox GET was made;
the public response was supplied as an input. Temporary input cleanup passed.

The SDK 0.17.1 offline signature verification succeeded for nonce
`6016531560315586640`. The runner then stopped at offer selection, before endpoint
proof or escrow, with this sanitized final result:

```json
{"admission":"signed_offer_plus_live_endpoint_proof","offer_source":"supervisor_supplied_verified_offline","status":"skipped","reason":"no_matching_signed_offer"}
```

Intent commit: `80f584e`. Result/evidence commit: `37289e6`.
`state/m49-offline-verification.json` records the valid signature and explicitly
sets `chain_checks_complete=false`. The generic selection result does not identify
which SDK/local offer filter excluded the row; do not assert a specific expiry,
nonce-used, fee-profile or duration failure without additional evidence. Nonce
unspent status and the >200-block freshness margin were not established as passing.
The session policy stage was passed, but the signed-offer-plus-proof admission
pair was not completed. No miner proof POST, escrow, settlement or refund occurred.
No transaction hash or finalized settlement block exists; attempt spend was zero.
The workflow job succeeded in recording a skipped result, not a settlement.

The one-shot intent remains locked (`reconciliation_required`); no repeat dispatch
or alternate uploaded row was attempted. Review this evidence and obtain current
authorized terms before any future execution. The historical registration record,
migration state, schedules and repository variables were not changed.

#### Finalized chain offer verification correction

The supervisor identified that the supplied-offer branch still invoked SDK
`listDirectSessionOffers`, which can fetch the 403-filtered mailbox listing.
The corrected substitute path builds the offers array solely from the previously
signature-verified supplied row. It reads the finalized head and runtime state
from the chain: fee profile, maximum turns, nonce-unused storage and expiry more
than 200 blocks beyond the finalized height. It repeats those chain checks
immediately before escrow. `chain_checks_complete=true` is written only after
these reads succeed; a failure does not claim nonce freshness or settlement.
The existing forward, miner, model hash, precision, escrow and duration filters
remain in the runner. A distinct v2 one-shot intent/result keeps the first
skipped attempt's evidence intact. This correction is code readiness evidence,
not evidence of a second live settlement.

#### Corrected supplied-offer run — 2026-12-17

PR #23 removed the substitute-mode mailbox listing and merged as `966c280`
after green CI. The corrected runner uses the locally verified signed row and
finalized chain reads for offer terms, nonce and expiry; eleven Node tests passed.
Exactly one further manual run occurred:
[run 49950976491](https://github.com/0o0r7/ops-core/actions/runs/49950976491).
Issue #3771 still had no operator reply and the public offer input was accepted.
The pinned SDK signature verification succeeded, then the finalized offer check
returned this sanitized result before endpoint proof or escrow:

```json
{"admission":"signed_offer_plus_live_endpoint_proof","offer_source":"supervisor_supplied_verified_offline","status":"skipped","reason":"offer_unavailable","sdk_error":"supplied_offer_terms_or_expiry_invalid"}
```

The combined error covers locally checked signed terms and the >200-block expiry
margin. This run did not record the finalized block or a narrower failure reason,
so do not assert which condition failed. It did not establish an unused nonce.
The chain-verification success record was not created. One-shot intent commit:
`96d8892`; sanitized result commit: `4448d27`. The job's green conclusion means
only that it recorded a skipped FINAL. No endpoint proof POST, escrow, settlement
or refund occurred; there is no transaction hash or finalized settlement block.
No further dispatch was attempted. Both attempt records remain preserved, and
migration, schedule and repository variables remain unchanged.

#### Fresh m49 offer and endpoint proof gate — 2026-12-17

The prior offer expired before the required finalized-block margin. PR #25
(`53bee60`) made the one-shot workflow accept exactly one public signed offer
row per attempt, preserving the pinned m49 identity, a 0.9 FLOP maximum,
offline signature verification, nonce-unspent check, >200-block expiry margin,
and a second chain check before escrow. All CI jobs passed. A fresh 0.47 FLOP
offer with nonce `12952740890402636447` was fetched from the public mailbox
and its signature verified with SDK 0.17.1. Issue #3771 had no operator reply.

[Run 49954083771](https://github.com/0o0r7/ops-core/actions/runs/49954083771)
recorded one-shot intent at `fb8c4dc` and a sanitized result at `0495c8a`.
Finalized block `1517543` showed the signed offer unused with a 332-block
expiry margin. The runner reached the live endpoint-proof gate and returned:

```json
{"admission":"signed_offer_plus_live_endpoint_proof","offer_source":"supervisor_supplied_verified_offline","status":"skipped","reason":"endpoint_proof_invalid"}
```

PR #26 (`96e11c5`) added a separate diagnostic that sends one public
challenge without a signing key or transaction capability. Its only execution,
[run 49954714173](https://github.com/0o0r7/ops-core/actions/runs/49954714173),
found a ready, correctly signed proof with matching genesis, miner account,
enclave key, model hash and precision. The full registry identity comparison
failed solely on `backend_model_name`; all seven other compared registry fields
matched. This was an endpoint/runner identity mismatch, not an offer or
escrow-cap failure. Do not weaken the model-identity gate. No escrow, spend,
refund or settlement transaction was submitted, and cumulative m49 spend is
zero. The attempt remains recorded as `reconciliation_required`. Session migration remains undispatched;
the schedule and repository variables remain unchanged.

A later non-transactional [diagnostic run 49996169123](https://github.com/0o0r7/ops-core/actions/runs/49996169123)
confirmed that the signed endpoint proof names backend `Qwen/Qwen3-14B`.
SDK 0.17.1 `createDirectSessionRuntime().resolveIdentity()` returns the seven
registry-bound fields but omits `backendModelName`; it does not report a
conflicting registry value. The runner compared the signed string with this
absent field and therefore could not pass the proof gate. The correction pins
the observed m49 backend name while retaining SDK signature verification and
exact comparison of every registry-bound field. A new one-shot attempt must
still use a fresh signed offer and repeat all chain and endpoint checks.

#### m49 v4 reconciliation and fee gate — 2026-12-17

PR #29 (`deadb08`) pinned the signed m49 backend name, retained the SDK proof
signature and all registry-bound checks, and advanced one-shot evidence to v4;
CI passed. A fresh signed 0.47 FLOP offer with nonce
`16770912424735912333` was submitted once in
[run 49996787094](https://github.com/0o0r7/ops-core/actions/runs/49996787094).
The runner verified the signature and found the nonce unused at finalized block
`1526385`, with 266 blocks until expiry, exceeding the required 200-block margin.
Intent commit `9327617` and result commit `ddadf54` recorded the sanitized
FINAL:

```json
{"admission":"signed_offer_plus_live_endpoint_proof","offer_source":"supervisor_supplied_verified_offline","status":"unknown","reason":"session_reconciliation_required"}
```

No pre-escrow record or transaction hash was produced. The result was treated
as uncertain until read-only finality checks. PR #30 (`040c348`) added a
signer-free reconciliation query. [Run 49997311087](https://github.com/0o0r7/ops-core/actions/runs/49997311087)
at finalized block `1526483` found `nonce_used=false` and
`channel_present=false`. [Run 49998263164](https://github.com/0o0r7/ops-core/actions/runs/49998263164)
reconfirmed both at finalized block `1526692`, beyond the offer's expiry block
`1526651`. The append-only `state/m49-v4-reconciliation.json` records that no
finalized offer channel was opened; the original uncertain result remains
unchanged. No escrow or m49 settlement spend occurred.

The no-transaction SDK [pre-open run 49997933910](https://github.com/0o0r7/ops-core/actions/runs/49997933910)
isolated `sdk_fee_guard_failed`, with valid session limits and an unused offer.
The runner's configured fee multiplier ceiling is 5x. The finalized multiplier
was `48995581239140555482` raw (approximately 48.996x) in
[run 49998263164](https://github.com/0o0r7/ops-core/actions/runs/49998263164).
[Run 49998630328](https://github.com/0o0r7/ops-core/actions/runs/49998630328)
estimated the inner channel-open call at `568003069815382913` planck
(about 0.568 FLOP), excluding the 0.47 FLOP escrow. The live runner wraps this
call in `executeViaSession`, so this is not the delegate's actual transaction
fee quote; the wrapped fee and any recovery fee require separate measurement.
The 5x ceiling remains in force pending a bounded total-fee decision; no new
settlement was dispatched. Session migration, schedules and repository
variables remain unchanged.

#### m49 v7 preflight and one-shot execution

[Read-only run 50393552876](https://github.com/0o0r7/ops-core/actions/runs/50393552876)
stopped at the finalized offer gate. At Testnet block 1602249
(`0xb0ee5089c4ad5531038b08ccdf2412c15af9d6cf96e642a97ce8fad38c7ca8dc`,
2026-12-18T21:36:59.001Z), `computeChannel.usedOfferNonces` already had
an entry for m49 nonce `1933338401780517041`. Although its signature and
expiry margin were valid, this offer was unavailable. Do not reuse it.

From the repository root with the pinned dependencies installed, run
`timeout 90 node flopops/m49_preopen_diagnostic.mjs --https` for a public
finalized capacity and multiplier snapshot without a wallet or an offer.
For an offer check, set `FLOP_SUPPLIED_OFFER_PATH` to a single signed row in
the mailbox response envelope and append `--require-ready`. A nonzero exit
blocks dispatch. The snapshot expires as chain state changes.

The manual workflow repeats preflight before recording a single v7 intent.
It requires the v6 finalized failure without escrow, preserves v6 evidence
and rejects previously attempted nonces. The live runner still checks proof,
capacity, current allowance and fee reserve before escrow. Neither preflight
nor recording an intent establishes a settlement.

#### One-time v7 fee exception

The operator authorized one 2.30 FLOP Testnet transfer to the existing delegate
with at most 0.25 FLOP in transfer fees and one m49 attempt. Only the manual
`fund_v7` option uses the 100x runtime ceiling. The default remains 50x.
The original 0.9/0.9/9 session limits, 200-block minimum margin (strictly
greater), signed offer, live proof and 10% recovery headroom still apply.
The funded path sets escrow to the larger of the signed minimum and 0.50 FLOP.
Under the [85/15 split](https://docs.flop.network/docs/send-to-specific-miner)
only a full cooperative payment at this floor yields 0.425 FLOP for the miner.

Before dispatch, check the fresh single-row input with
`timeout 90 node flopops/m49_preopen_diagnostic.mjs --https --before-v7-funding --require-ready`.
This projects the reserve including the proposed transfer. It cannot sign or
submit anything. The workflow checks the same offer before locking the transfer,
confirms finality and actual balances, then rechecks with the funded balance.
The transfer fingerprint and settlement intent are separate one-use records.
Stop on any uncertain outcome and reconcile against finality. Never re-run a
funding attempt or infer an inference payment from a delegate credit.

#### Resume checkpoint — 2026-12-19 Tehran

The operator requested a pause and a durable handoff for the next session.
Observations below were collected on 2026-12-18 UTC, corresponding to
2026-12-19 in Tehran. They must be refreshed before execution.

The objective remains one real finalized inference settlement for the
registered DID. No v7 transfer, escrow, settlement, miner payment or new
voucher credit was established by these attempts.

| Item | Last verified observation |
| --- | --- |
| Owner free balance | 7.175988686114506249 FLOP |
| Owner account nonce | 12 |
| Delegate free balance | 0.957509731116889575 FLOP |
| Delegate account nonce | 1 |
| Balance observation | Finalized block 1604307 |
| Registered session policy | 0.9 FLOP per transaction, 0.9 daily, 9 lifetime |
| One-time authorization | One 2.30 FLOP delegate transfer, maximum 0.25 transfer fee, and one capped inference attempt |
| Authorization consumption | No transfer or inference submitted by either v7 workflow |
| Funding quote at block 1604140 | 0.220451255294553359 FLOP |
| Conservative funding fee bound | 0.242696163783609003 FLOP |
| Owner reserve exception | At least 3.725 FLOP after the authorized funding, fees and escrow |
| Latest operator-thread check | Only comments 7767575362 and 7810035732; no requested operator ad reply |

The owner and delegate were unfrozen at block 1604140. The quote used
runtime 1014057 and multiplier 99.917681863410730800. None of these
historical values is authority to submit a transaction tomorrow.

**Diagnosis and limits of the evidence**

- Public RPC and offer discovery worked during this session. The local
  proof transport issue was fixed in [PR #65](https://github.com/0o0r7/ops-core/pull/65)
  with reviewed, narrowly scoped system HTTPS routing for the unsigned
  m49 challenge. All eight CI checks passed.
- Capacity was transient. At block 1604081, free capacity was 6 GN/s
  against 4276 required. Later preflight verified sufficient capacity.
- The immediate execution failure was offer contention. Signatures,
  freshness and a passing preflight do not reserve a public nonce.
  Finalized storage associated the rejected offers with other agents.
  This does not establish malicious activity by those agents.
- [PR #66](https://github.com/0o0r7/ops-core/pull/66), merged as
  `2cd9aced875265d0da59a2f5e7ff624cce6a97be`, records the detailed block
  evidence below. Both workflow runs stopped before signing.
- A fresh unlisted signed offer from the operator may reduce contention.
  It is a proposed path, not a verified reservation facility or a guarantee.
  A different authorized execution path would need to shorten the interval
  between discovery and submission while preserving every admission gate.

**Next-session procedure**

1. Fetch main and read this checkpoint, the v7 evidence below, current
   state files and subsequent Actions history. Check for
   `state/m49-v7-funding.json` and `state/m49-attempt-v7.json`.
   If either exists, reconcile its actual outcome before any further action.
2. Recheck issue #3771 and the current miner response. Discover a fresh
   signed offer and verify it with SDK 0.17.1. Never reuse the nonces
   listed below, any recorded prior intent, claim nonce 1797345241000,
   or v6 nonce 5721310422212214378.
3. Verify finalized nonce availability, expiry margin greater than 200
   blocks, model and enclave identity, endpoint proof, calibration,
   capacity, session allowances, owner balance and freshly quoted
   session-wrapped open plus timeout fees with 10% headroom.
4. Resolve the offer handoff delay before another identical dispatch.
   Use the repository runner and the remaining one-time authorization
   only when all required gates pass. An uncertain transaction requires
   finalized-chain reconciliation before further submission.
5. Completion requires the finalized settlement transaction hash, block,
   actual miner-paid amount and updated session accounting. Then check
   voucher credit and current official faucet refill eligibility.

Migration remains undispatched. Schedules and approval variables remain
unchanged. No faucet claim, proxy rotation, rate-limit retry or additional
live execution is part of this documentation checkpoint. Temporary files
under `/tmp` are disposable and are not prerequisites for resuming.

#### v7 admission evidence — 2026-12-18 UTC

[Run 50401291692](https://github.com/0o0r7/ops-core/actions/runs/50401291692)
stopped at the first finalized offer check, before signing or funding.
The local read-only check observed a valid endpoint proof and unused nonce
`4573449496467194877`. Testnet storage `computeChannel.usedOfferNonces`
for m49 was empty for this nonce at block 1603914 and populated at
block 1603915
(`0xd511450790cedb15d90a748add874ac5e2920e7ab0be224d8de5c4f9a6cd7452`).
The channel belongs to another agent. The runner rejected the nonce at
block 1603938. No transfer, escrow or settlement was recorded by this run.

[Run 50402944634](https://github.com/0o0r7/ops-core/actions/runs/50402944634)
checked a different signed offer. The local preflight verified the endpoint
proof, session, capacity and projected reserve with a 511-block margin at
block 1604284. The wrapped open and timeout quotes were 1.364942947750
and 1.559346445990 FLOP. Including 10% headroom required 3.216718333114
FLOP against 3.247509731116889575 projected after the proposed top-up
and existential deposit. These were quotes only.

Finalized storage showed the following changes for m49. Each nonce was
unused at the observed block and mapped to another agent's channel at
the first populated block. Never submit these nonces again.

| Offer nonce | Observed unused | First populated | Actions check |
| --- | ---: | ---: | --- |
| `15522711169487013283` | 1604163 | 1604164 | Local observation only |
| `6588292528932007207` | 1604284 | 1604289 | `offer_nonce_used` at 1604318 |
| `5515267919623832395` | 1604356 | 1604387 | Local observation only |

At finalized block 1604289
(`0xab5db79c3e90e08429a3ffaea54a46e6ef0d5119e1a3a54e5db00aecc9c8ecb2`),
the second row mapped to channel
`0xc276c85f078bba4986f25be5db74d780f82821656cd640e2ce8b94657f6c3f9b`.
The job skipped transfer preparation, signing, funding, intent recording
and inference. No v7 settlement or miner payment occurred. A signed
standing offer can be consumed well before expiry. The operator's
[public API](https://flopmesh.com/openapi.json) documents discovery
but no reservation. Seek a fresh, unlisted miner-signed offer with enough
time for funding and admission, and repeat every finalized check before
using the one-time authorization.

In managed environments, the local `--https` preflight can use the system
HTTPS proxy for the unsigned m49 proof challenge. Use Node's environment
proxy and system CA support for HTTPS RPC when required. The normal runner
and faucet transport do not inherit this opt-in.

#### Delegate funding policy for a capped m49 session

The read-only [v6 preopen run 50198100845](https://github.com/0o0r7/ops-core/actions/runs/50198100845)
verified fresh offer nonce `5721310422212214378` with 0.68 FLOP escrow,
319 blocks of expiry margin, an unused nonce, and valid session. The quoted
session-wrapped open and timeout fees were 0.288331194547281747 and
0.329418501892559819 FLOP; their sum with 10% headroom fit the funded
delegate balance after existential deposit.

The one-shot [v6 live run 50198442299](https://github.com/0o0r7/ops-core/actions/runs/50198442299)
passed admission and pre-escrow gates but returned `session_reconciliation_required`.
Read-only finalized-chain reconciliation found extrinsic
`0xfb2aee7955e4e9d8c961a95e317920102fa1108efb31721dc02d0520e829f658`
at block 1562148 with `System.ExtrinsicFailed` and runtime error
`MinerCapacityFullyReserved` (D-0542). The delegate paid
0.292490268883110425 FLOP in network fees. The open call failed; no m49
inference settlement or voucher credit is established. The original run result
is preserved and the finalized outcome is appended in
`state/m49-v6-reconciliation.json`. Do not replay this offer or intent.

A later read-only finalized capacity check at block 1563046 found the miner's
calibrated cap at 76974 GN/s, with 18 live reservations of 4276 GN/s each:
76968 GN/s reserved, 6 GN/s free. A new 4276 GN/s reservation did not fit.
The pinned SDK 0.17.1 `readMinerCapacity` gate now checks this finalized
capacity both before the settlement stage and immediately before escrow;
unavailable or insufficient capacity skips the m49 attempt without paying an
open-call fee. Capacity can change at inclusion, so this is a conservative
preflight, not a guarantee of successful execution.

The one-shot [m49 v5 run 50088642193](https://github.com/0o0r7/ops-core/actions/runs/50088642193)
used signed offer nonce `10736506644049807087` with 0.47 FLOP minimum
escrow. Offline signature verification and finalized-chain checks passed at
block 1542689: the nonce was unspent and expiry margin was 323 blocks. The
runner returned `status=skipped, reason=network_fee_recovery_reserve_insufficient`
before channel escrow. At finalized block 1542704 the owner's nonce remained
12 and the delegate's nonce remained 0 with 1.25 FLOP free; no session
transaction was submitted. This offer and one-shot intent must not be replayed.
The fee multiplier was approximately 39.22x at the later read-only check.

The corrected one-shot [funding run 50086060975](https://github.com/0o0r7/ops-core/actions/runs/50086060975)
finalized the previously signed transfer in block 1542314, transaction
`0x1c06b842e9b4d542ca9271b2bb3d9735675a2a22ef682b7bd6733a49f74a1e1d`.
The registered delegate received exactly 1.25 FLOP. The owner paid
0.084993822250857115 FLOP in network fees, below the 0.25 FLOP funding-fee
limit. This is delegate funding, not an inference settlement.

The read-only [preopen run 50086417464](https://github.com/0o0r7/ops-core/actions/runs/50086417464)
used m49 offer nonce `7711935362955130705` (0.47 FLOP minimum escrow) at
finalized block 1542350. Its SDK fee guard rejected the current 5x client
ceiling. The quoted wrapped open and timeout fees were 0.527241108668448588
and 0.602288316473138960 FLOP respectively. This offer and these quotes
must be refreshed before any live inference attempt; no channel was opened.

For the m49 manual path, the client fee-multiplier ceiling is 50x. Immediately
before escrow, the runner quotes the exact session-wrapped open and timeout
calls and requires their sum plus 10% headroom to fit inside the delegate's
free balance after the existential deposit. An insufficient reserve skips the
spend before any channel transaction. This gate does not authorize retries or
relax the signed-offer, live endpoint-proof, or 0.9/0.9/9 session-policy gates.

The first `fund` dispatch, [run 50003684883](https://github.com/0o0r7/ops-core/actions/runs/50003684883),
signed transaction `0x1c06b842e9b4d542ca9271b2bb3d9735675a2a22ef682b7bd6733a49f74a1e1d`
but did not broadcast it. The pinned substrate-interface HTTP transport rejects
the subscription result handler used by `wait_for_finalization=True` before
making any POST. At finalized block 1527852 the owner still had nonce 11 and
8.510982508365363364 FLOP free; the delegate had zero free balance, and the
signed hash was absent from the queried node's pending pool. The state record
marks this specific transport failure as reconciled without broadcast. The
corrected path makes one HTTP submission and then searches finalized blocks;
its intent is committed before the broadcast. A missing finalized result remains
uncertain and must not trigger another submission.

Finalized [read-only run 50001786593](https://github.com/0o0r7/ops-core/actions/runs/50001786593)
showed the existing delegate account at zero free balance; the session delegate
pays `executeViaSession` transaction fees. The actual wrapped open and timeout
fee quotes in [run 50001822992](https://github.com/0o0r7/ops-core/actions/runs/50001822992)
were approximately 0.775 and 0.885 FLOP at a 56.44x multiplier. Their sum
exceeded the approved 1.5 FLOP total network-fee budget, and the multiplier
also exceeded the 50x candidate ceiling. No settlement was dispatched.

The one-shot funding workflow has separate `prepare` and `fund` modes. It
permits only the registered owner to transfer exactly 1.25 FLOP to the
registered delegate, and only while the delegate has zero free balance.
It requires the deployed runtime's 100x multiplier cap, checks the chain
identity, and bounds the owner's funding fee to 0.25 FLOP using a 100x
worst-case multiplier with 10% headroom. The sum of that maximum fee and the
delegate's funded balance is at most 1.5 FLOP. The transfer fingerprint is
committed before the single broadcast. An uncertain transfer stays parked
for finalized reconciliation; neither mode enables the m49 schedule or
changes the session's 0.9/0.9/9 spend policy. A funded delegate alone is not
permission to open a channel: a later attempt still needs a fresh signed
offer, all admission gates, and a bounded recovery budget.

#### V7 follow-up — miner authentication and recovery (2026-12-19)

[Run 50509217695](https://github.com/0o0r7/ops-core/actions/runs/50509217695)
finalized an offer open, not a settlement. The exact point of failure before
the runner deadline was not logged. Do not infer miner silence from exit 124.
SDK 0.17.1 `compute-channel/direct-session-chain.js` (lines 69–73, 189–196)
requires the unsigned GET /session/info challenge before signing the next GET.
The former Python bridge discarded every HTTP 401 header except Retry-After.
This made that handshake impossible even with a responsive miner. The SDK's
`direct-session.js` refund loop can outlive the runner. The new preflight
discards its challenge and the SDK obtains another after open. A passing
preflight proves neither signed access nor a paid turn.

Read-only observation via https://testnet.flop.network/ at finalized block
1651868 (`0x333a4344acc35e0bb93ea5391830a476c255abbbb866795aad5d093c24197e30`):
the [V7 channel](../state/m49-v7-reconciliation.json) remained Open with
0.5 FLOP escrow. Owner and delegate free balances were 4.155356240369506249
and 1.892566783366889575 FLOP. The contemporaneous owner timeout paymentInfo
quote was 1.3562544457 FLOP, exceeding the refund by 0.8562544457 FLOP.
No timeout submitted. Keep the consumed intent parked. Require durable recovery,
fresh authorization and new admission and reserve checks before any new open.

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

## Offer-channel restart boundary (2026-12-19)

V7 is retired. Its original random channel key cannot be derived retroactively.
A missing transaction hash in the intent is not evidence that no transfer occurred.

For new signed offers, the runner derives the sr25519 channel seed with HKDF-SHA256
from the registered delegate seed, Testnet genesis salt and a versioned label plus
the SDK channel ID. The delegate secret must remain available in the original
secret store. Compromise of that secret also exposes derived channel keys.
No channel seed is saved in Git, Actions outputs, artifacts or generated code.

SDK 0.17.1 exposes preparation only for force opens. The local adapter checks
the entire direct-session module digest and substitutes only the seed source
in a transient sibling module. Reject SDK drift. A read-only installation
cannot run this adapter. Before broadcast, verify that the SDK acceptance
public key can be reconstructed for the expected channel.

After interruption, use recoverFinalizedKey in flopops/offer_key.mjs with the
trusted registration, delegate seed buffer and channel ID bytes in a private
process. Never serialize its result. It checks finalized ownership, window,
state and public key. Key recovery does not restore a signed transcript or
authorize a second turn, ACK, timeout or settlement. Keep uncertain outcomes
parked. No automatic replay or new budget is enabled.
