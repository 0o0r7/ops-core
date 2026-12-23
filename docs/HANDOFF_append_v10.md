### v10 — claim-rule correction + independent-miner discovery fixes (2026-12-23)

Scope: re-read the faucet's own documented claim rules, correct the claim gate
logic that contradicted them, and fix two discovery bugs that produced a false
`no_candidate` on the voucher-earning spend path. No live claim, spend,
transfer, refund, migration or workflow schedule was changed.

#### Authoritative claim rules (faucet root text, fetched 2026-12-23)

`https://faucet.flop.network/` (text/plain) and `/chain` state:

- `POST /v1/testnet/agent-claims` (`async: true`, poll `GET .../status` with
  `Authorization: Bearer <receipt>`).
- First-time 5 FLOP starter claim: requires zero balance (free + reserved == 0)
  **or** ≥ 0.425 FLOP lifetime finalized miner-paid compute-channel spend.
- Refill: requires ≥ 0.425 FLOP finalized minerPaid spend **after the previous
  grant**; scales at 2x finalized gross compute-channel spend, 10 FLOP minimum,
  100 FLOP per-account rolling 24h cap, whole-FLOP allowance down to 2 FLOP
  near the cap.
- **"Qualifying refills have no address cooldown."**
- `429 daily_cap`: shared rolling 24 h limit full — wait the `Retry-After`
  (a minute or more), then ask once.
- `503 low_balance`: faucet out of funds until a refill. The browser queue gate
  ("Claim capacity full. This attempt was not forwarded. Retry in 32 seconds.")
  is also a 503: the attempt was not forwarded.
- `/limits` `faucet.agent.cooldownSeconds: 86400` is the faucet's advertised
  cooldown; it does not apply to qualifying refills.

Address facts (12:30Z–12:53Z, flopscan `liveBalance=true`):
owner `5Cvpfskr…` 2.010610588177179752 FLOP (nonce 15, 16 txs), never received
a faucet grant → first-time 5 FLOP starter claim; lifetime finalized minerPaid
spend 1.1305 FLOP ≥ 0.425 → starter condition met. Delegate `5Es3Efg7…`
5.0 FLOP (nonce 0, 6 txs): drained to 0 at block 1825724 (2026-12-22T16:14Z),
signed claim request staged at 16:21:53Z → 5 FLOP starter landed. The owner's
claim is a 5 FLOP starter, not a 10 FLOP refill.

#### What changed

| File | Change |
| --- | --- |
| `flopops/daily_cycle.py` | `_claim_cooldown` now follows the faucet rules: a `finalized` claim imposes no 24 h address cooldown; a 503/5xx (`http_*`) or 429 waits only `max(30s, claim_retry_after_s)` ("claim_retry_after"), then a new claim is allowed. Only a transport outcome where the request may have been forwarded (`unknown`/`pending` without an HTTP status) still requires the same-nonce reconciliation replay. `faucet_readiness` reports `queue_full` when `faucet.agent.queue.accepting is False`. |
| `flopops/claim_loop.py` | `rate_limited` (429) now waits its `Retry-After` inside the window instead of ending the window; the inter-window sleep honors the recorded `retry_after_s`; `faucet_queue_full` is a transient hold. |
| `flopops/independent_pick.py` | Registry query adds `all=1` (the default `/api/miners` response is capped to the least-loaded page: 77 of 711 ready rows, hiding 18 of 20 mailbox offers). Mailbox reads up to 5 pages of `limit=100` (the default is 20 of ~5.7k standing offers). The offer filter requires `minEscrow >= 0.5 FLOP` (the escrow floor: 85% of 0.50 = 0.425 refill threshold) so `escrow_planck` equals the offer `minEscrow` in both settlement workflows. |
| `tests/test_daily_cycle.py`, `tests/test_claim_loop.py`, `tests/test_offer_priority.py` | Updated/new coverage for the cooldown rules, `queue_full`, 429 Retry-After, `all=1`, mailbox paging. |

#### Observed effect (read-only, 12:50Z–12:57Z)

- Before: `independent_pick.py` → `no_candidate` (registry page 77/711; mailbox
  20 rows; all in-registry offers > 0.9 FLOP or not on the page).
- After: `independent_pick=capacity fits=True chosen=5H5ozpqXcJYj of=23
  refund_ratio=None` → `selected nonce=12865475072412277362 escrow=0.5
  margin=594 settled=1779` (23 candidates fit the 0.9 FLOP session limit;
  mailbox is a rotating firehose, so the chosen row varies per run).
- Chain facts: on-chain session per-tx 0.9 / daily 0.9 / lifetime 9 FLOP,
  spent 0.93, epochStart 1744970 (epoch rolled → 0.9 FLOP daily available);
  `NextFeeMultiplier` 100.0x (= v8 ceiling); delegate free 5.0 FLOP.

#### Verification

```text
# Python 3.12 container, matching ci-gate
python -m compileall -q flopops/*.py tests/*.py && python -m unittest discover -s tests
Ran 79 tests ... OK

# Node 22
node --test tests/*.test.mjs          # 42 pass / 0 fail
```

#### Rollback

- `daily_cycle.py`: restore the previous `_claim_cooldown` body and drop the
  `queue_full` branch in `faucet_readiness`.
- `claim_loop.py`: remove `"rate_limited"` from the retry set, restore
  `sleep_jitter(20, 45)`, drop `faucet_queue_full`.
- `independent_pick.py`: drop `all=1`, `mailbox_rows`, the 0.5 floor filter.
- Tests revert with the code.
