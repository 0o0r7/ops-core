### v7 independent-miner attempt - channel opened on-chain, runner orphaned it (2026-12-19)

Run 50509217695 passed every gate (operator-thread pin, in-run discovery of nonce
3571539856496211129 on calibrated miner 5GCF2LAo9vMACkhgSCyvQfvJCwJhS4bdf1gzJnwehSv68GbR,
offline signature verification, finalized nonce-unused/expiry/capacity/reserve checks -
state/m49-pre-escrow-v7.json), then the wrapped session open SUCCEEDED on-chain:
computeChannel.ChannelOpened for channel
0x80059828fe973d3a805068f62ba2f0f037f136758cb909db53b4658fc5f12069 at finalized
block 1643671 with system.ExtrinsicSuccess, 0.5 FLOP escrow debited from the owner and
1.364942947750 FLOP network fee paid by the delegate. The runner was killed by the 600s
workflow timeout while awaiting miner acknowledgement and printed no FINAL line.

Finalized reconciliation (pinned SDK 0.17.1 against chain metadata): the channel remains
state=open with lockedComputeConsumed=0. The SDK via=offer path generates an ephemeral
session key per process and only via=force persists a seed through onPrepared, so the
kill orphaned the channel - turns and the cooperative agent_receipt_sig both require the
lost key. The channel times out at openedAt+3600s; the observed runtime pattern refunds
zero-turn escrow in full via computeChannel.TimedOutRefunded. Full record:
state/m49-v7-reconciliation.json.

No settlement or voucher resulted. Offer nonce 3571539856496211129 must not be replayed.
A further funded attempt requires a durable session path (via=force with onPrepared
persistence, or ack-timeout recovery inside the workflow timeout) and a delegate fee
reserve re-quote; the delegate's remaining balance cannot cover open + recovery fees at
the observed multiplier.
