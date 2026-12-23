### v8 — voucher-path resilience round (Base44 coding round, 2026-12-23)

Scope: T1–T7 of the round brief. No workflow schedule, workflow-owned `state/*.json`
file, secret, proxy route or live on-chain write was changed by this round. The
deliverables are code, tests and docs; every live number quoted below was read
from a public endpoint at the stated time.

#### What changed

| Item | Files | Change |
| --- | --- | --- |
| T3 claim-loop robustness | `flopops/claim_outcome.py` (new), `flopops/claim_loop.py` | A pure classifier maps each attempt to the documented vocabulary `forwarded` / `skipped:<reason>` / `http_status_<n>` and writes it into the existing `reason` field of `state/claim-window.json`. The key set of that record is unchanged (`tests/test_claim_outcome.py` asserts key order and idempotence), so the scheduled monitor and reviewer keep reading the same shape. `claim` keeps its transport status vocabulary; `http_<n>` from the claim path is normalized to `http_status_<n>`; Cloudflare's `1015` edge code is classified as `http_status_1015`. |
| T3 retry discipline | `flopops/claim_loop.py` | Unchanged by design: one signed payload per nonce, `Retry-After` honored through `max(min_retry_delay, retry_after)`, one exit route per window, definitive outcomes end the window. The classifier only labels the result; it never adds a request. |
| T4 balance resilience | `flopops/balance_sources.py` (new), `flopops/claim_loop.py` | Flopscan account reads use a browser `User-Agent`, a fixed backoff (2 s, 5 s) that honors and caps `Retry-After`, and a fallback to the pinned-genesis Substrate RPC reader. Every reading carries `source` (`flopscan` / `rpc` / `unavailable`) and `observed_at_utc`; an unavailable read never reports a balance. `claim_loop` records the source in `state/claim-loop.log` only — not in `state/claim-window.json`, to keep that schema fixed. |
| T1 miner selection | `flopops/miner_selection.py` (new), `flopops/independent_pick.py` | Refund-ratio filter and ranking (design borrowed from `kriptolia/flop-agent`, Tier 3). A measured refund share above `MAX_REFUND_RATIO` (0.25) drops the candidate; an unmeasured miner is kept and ranked below a measured low-refund one. Ranking order: free capacity, measured-low refunds, escrow, open failures, settlements, expiry. Unknown facts never exclude and never invent a ratio. |
| T1 capacity re-read | `flopops/session_spend.mjs` | Unchanged and confirmed present: `capacityReservation.readMinerCapacity` is re-read inside `beforeOpen` immediately before escrow, and a non-fitting miner skips with `miner_capacity_unavailable` before any transaction. |
| T1 refund recovery | `flopops/timeout_recovery.py` | Unchanged: one-shot, fee-gated `computeChannel.timeout` recovery for a stuck channel only. No force-open path was added. |
| T2 multi-turn | `flopops/multi_turn.mjs` (new), `flopops/session_spend.mjs` | `FLOP_MULTI_TURN=1` (exact string) enables a plan of sequential settled single-turn sessions bounded by the remaining per-tx, daily and lifetime budget, and reports `turns_planned` / `turns_reason` / `turns_in_channel` in the runner's FINAL record. `describeSdkSupport` reads the installed SDK source and reports its real in-channel turn count; SDK 0.17.1 hardcodes `maxTurns: 1` in `compute-channel/direct-session.js`, so the live sequential loop stays operator-gated and is **not** enabled by this round. With the flag unset nothing changes. |
| T5 channel instrumentation | `flopops/channel_pattern.mjs`, `flopops/channel_pattern_report.mjs` (new), `flopops/session_spend.mjs` | Each attempt that reached the escrow stage appends one JSONL row to `state/base44/channel-pattern.jsonl`: path (`profiled_offer` / `offer` / `force_open` / `unknown`), outcome (`settled` / `unknown` / `failed`), offer nonce, miner, escrow, tx hash, block. Appending is best-effort and never changes the settlement result. `summarize()` evaluates the registered hypothesis only after 10 resolved samples of our own, and reports `single_path_samples_only` instead of a verdict when one path has no samples. |
| T6 dashboard | `web/server/voucher.ts`, `web/server/voucher.test.ts` (new), `web/server/_core/index.ts`, `web/client/src/pages/PublicDashboard.tsx`, `web/client/src/index.css` | A public read-only `GET /api/voucher-status` merges `faucet.flop.network/limits` and the flopscan channel index: settled spend against `minimumRefillSpendFlop`, rolling-24h cap, agent queue (waiting/capacity/accepting), pending grants, `signingHeld`, and our open channel count. Planck amounts are summed as decimal strings (no float drift, no BigInt target change). Missing values stay `null` and the panel renders `Unknown`; per-wallet rolling-24h usage is not published by the faucet and is labelled as such. No key, token or write path is involved. |
| T7 tests | `tests/test_claim_outcome.py`, `tests/test_balance_sources.py`, `tests/test_miner_selection.py`, `tests/channel_pattern.test.mjs`, `tests/multi_turn.test.mjs`, `web/server/voucher.test.ts` | New coverage for every module above. |

#### Evidence (this round)

```text
# Python 3.12 container, matching ci-gate
python -m compileall -q flopops/*.py tests/*.py && python -m unittest discover -s tests
Ran 73 tests ... OK

# Node 22 (ci-gate steps)
node --check flopops/session_spend.mjs      # clean
node --test tests/*.test.mjs                # 42 pass / 0 fail

# web/ (pnpm 10.4.1)
pnpm check (tsc --noEmit)                   # clean
pnpm exec vitest run server/voucher.test.ts server/testnet.test.ts   # 11 pass
```

Live read-only observations used by T6 and the state record
(`2026-12-23T12:15Z`–`12:21Z`):

- `https://faucet.flop.network/limits` (12:15:47Z): `status=open`,
  `indexerReady=true`, `funded=true`, `agent.queue` waiting 221 / capacity 2800,
  `accepting=true`, `pendingGrants=512`, `signingHeld=false`, refill pool
  remaining 46,290,520 FLOP; `sponsor.miner.status=automatic_full`
  (`reason=auto_miner_cap_full`, `freePositions=25119`, `asOf=12:15:07.339Z`).
- Same endpoint at 12:20Z: queue 27 / 2800, `pendingGrants=281` — the backlog is
  volatile, as recorded in the state file.
- `https://testnet.flopscan.io/api/accounts/<addr>` (12:15:47Z, `liveBalance=true`):
  owner 2.010610588177179752 FLOP, nonce 15, 16 txs; delegate 5.0 FLOP, nonce 0,
  6 txs.
- `https://testnet.flopscan.io/api/compute-channels?agent=…` (12:20:37Z): two
  settled channels totalling `minerPaid=1.1305` FLOP (0.3655 + 0.765); the
  0.3655 row settles at block 1745106 with extrinsic
  `0x258e00804d32a69e0ec21ef4bedfa389fd6aa923414df80a99f8bbc90bf185cb`
  (`computeChannel.Settled`); two channels are still listed `open`, including the
  retired v7 channel `0x800598…2069`.

No claim, spend, transfer, refund, migration or workflow dispatch was performed by
this round.

#### Rollback

- T3/T4: revert `flopops/claim_loop.py` to its previous imports and balance read;
  `claim_outcome.py` and `balance_sources.py` are new files and can be deleted
  without touching anything else. `state/claim-window.json` keeps its shape
  either way, so no state migration is needed.
- T1: `independent_pick.py` reverts to the previous sort key and drops the
  `refund_ratio` field; `miner_selection.py` is a new file.
- T2/T5: delete the `channel_pattern.mjs` / `multi_turn.mjs` imports and the two
  call sites in `session_spend.mjs`; the runner's behavior is otherwise unchanged
  when `FLOP_MULTI_TURN` is unset and the JSONL file is absent.
- T6: remove `registerVoucherStatus(app)` from `web/server/_core/index.ts`; the
  dashboard then falls back to its "Voucher status is unavailable" message.
  `web/server/voucher.ts` and the test are new files.
- No workflow, schedule, repository variable or `state/*.json` workflow-owned file
  needs reverting.
