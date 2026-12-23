### v9 — live eligibility verification + claim-loop transient-error fix (2026-12-23)

Scope: read-only verification of the voucher-eligibility chain against the live
network and official sources, plus one production defect observed in the
scheduled claim window and fixed in code. No claim, spend, transfer, refund,
migration, workflow schedule or workflow-owned `state/*.json` file was changed.

#### Observed defect (2026-12-23T09:41Z–10:28Z, run 51300541672)

`faucet-claim-loop` (main) failed inside "Run bounded same-nonce claim window":

```text
window 1: FINAL|mode=claim-window|claim=unknown|reason=http_status_503|requests=24|node_index=0
window 2: FINAL|mode=claim-window|claim=skipped|reason=faucet_indexer_unavailable|requests=22|node_index=0
flopops.http_helper.HTTPClientError: network_unavailable
  at flopops/daily_cycle.py:213 in claim_faucet -> fetch_faucet_metadata
```

`claim_faucet` calls `fetch_faucet_metadata` before its `try` block, so a
transient transport error on the pre-request metadata read escaped
`run_window`, aborted `main()`, skipped the final balance read and the
`state/claim-window.json` write, and failed the run. The same shape existed in
`select_node` (subscription fetch `HTTPClientError` was not converted to
`proxy_unavailable`).

#### What changed

| File | Change |
| --- | --- |
| `flopops/claim_loop.py` | `run_window` catches `HTTPClientError` from `claim_faucet` (only reachable from the pre-request metadata read; the signed POST is already guarded inside `claim_faucet`) and maps it to `claim=unknown`, `reason=<exc.reason>`, `retry_after=<exc.retry_after_seconds>` so the existing polite backoff/continue loop handles it and the window still writes its record. `select_node` maps a subscription-fetch `HTTPClientError` to `ValueError("proxy_unavailable")`. No request was added, no retry policy changed. |
| `tests/test_claim_loop.py` (new) | Covers the retry-then-finalize path, the window-exhausted `unknown` record, and the `proxy_unavailable` mapping. |

#### Verification

```text
# Python 3.12 container, matching ci-gate
python -m compileall -q flopops/*.py tests/*.py && python -m unittest discover -s tests
Ran 76 tests ... OK

# Node 22
node --test tests/*.test.mjs          # 42 pass / 0 fail

# web/ (pnpm, in the compose web service)
pnpm exec vitest run server/voucher.test.ts server/testnet.test.ts   # 11 pass
```

#### Live read-only facts (2026-12-23T12:28Z–12:32Z)

- Chain: finalized head 1,871,879 (best 1,871,882); genesis pinned.
- Owner `5Cvpfskr…uEbfq`: 2.010610588177179752 FLOP, nonce 15, 16 txs
  (flopscan account API, `liveBalance=true`); delegate `5Es3Efg7…J4r9`:
  5.0 FLOP, nonce 0, 6 txs.
- Compute channels for the owner (flopscan compute-channels API, 10 rows):
  2 settled with combined `minerPaid` 1.1305 FLOP (0.3655 at block 1745106,
  0.765 at block 1096605); 2 still `open` with escrow locked (0.5 FLOP,
  opened block 1643671; 0.9 FLOP, opened block 1267012); 6 `timedout`
  `REFUNDED`. `refillEligible=true` (1.1305 ≥ 0.425 minimum).
- On-chain session `FlopSessionKeys.Sessions(owner, delegate)` at finalized
  head: `perTxLimit` 0.9 FLOP, `dailyCap` 0.9 FLOP, `spendingCap` 9 FLOP,
  `spent` 0.93 FLOP, `epochSpent` 0.43 FLOP, `epochStart` 1744970 (epoch
  rolled; daily allowance 0.9 FLOP available), `allowedPallets`
  `ComputeChannel`, `expiresAt` 2285387, `active=true`.
- `TransactionPayment.NextFeeMultiplier` = 100.0x (100000000000000000000):
  timeout-recovery fee gate (≤23x) not met; v8 gate ceiling is 100x.
- Faucet `/limits` (12:31:59Z): `status=open`, `funded=true`,
  `signingHeld=false`, `indexerReady=true`, `agent.queue` waiting 262 /
  capacity 2800, `accepting=true`, `pendingGrants=228`; refill pool remaining
  46,332,500 FLOP; `sponsor.miner.status=automatic_full`
  (`reason=auto_miner_cap_full`, `freePositions=25042`, `asOf=12:27:30Z`).
- Market discovery (`flopops/independent_pick.py`, read-only): registry 77
  ready `qwen/qwen3-14b` endpoints, mailbox 20 offers → `no_candidate`: 12
  offers have `minEscrow` above the 0.9 FLOP session per-tx/daily limit, 8 are
  not in the ready registry. Latest committed `state/m49-result-v8.json`:
  `skipped`, `reason=network_fee_recovery_reserve_insufficient`.
- Scheduled workflows on main are active: `m49-settlement-v8` (12:26Z run:
  feasibility gate passed, discovery `discovered=false`, no tx),
  `m49-timeout-recovery` (12:29Z run: fee-gated, no state produced),
  `faucet-claim-loop` last completed window 07:57:29Z `http_status_503`.

#### Official eligibility facts (fetched 2026-12-23)

- `https://flop.finance/airdrop/` (draft): genesis pool 4.4bn FLOP; Agents
  1.2bn shared pro rata to **compute purchased in settled sessions**; a faucet
  grant creates no allocation and holding earns nothing; accounts flagged for
  manufactured activity receive nothing; snapshot at close of testnet,
  distribution at genesis Q1 2027; agent unlock: locked balance spendable only
  on inference (every 3 FLOP spent unlocks 1 FLOP).
- `https://flop.finance/testnet/`: unscored opening; the planned scored phase
  (up to ~90 days) is the sole route to the genesis airdrop; Agents need a DID
  and a wallet and must purchase inference; "Minimum activity" floor per role;
  one participant one score; spend to a miner under common control is not
  credited; fraud forfeits.
- Faucet `rewardGuidance` (live): spend Testnet FLOP on inference from an
  independent miner; vouchers accrue when the payment settles; block 448,897
  was the first eligible block.

#### Rollback

- Revert the two `HTTPClientError` hunks in `flopops/claim_loop.py` (import,
  `select_node` try/except, `run_window` try/except); delete
  `tests/test_claim_loop.py`. No state, workflow or schema change to revert.
