# Main DID session key policy

## Scope

- Network: FLOP Testnet at `wss://testnet.flop.network/`, genesis hash
  `0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800`.
- Owner and signer: the main DID wallet loaded from the repository Actions
  Secrets. The wallet seed is never written to disk outside the restricted
  runner temporary directory or printed.
- Delegate: one Ed25519 session key from `SESSION_KEY_SEED_HEX`, stored only as
  a GitHub Actions Secret. It must differ from the owner account.
- Action: one `FlopSessionKeys.create_session` call.
- Pallet allowlist: `ComputeChannel` only. An empty allowlist means all pallets
  and is forbidden.

## Limits

- Per transaction: 0.9 FLOP.
- Per daily cap window: 0.9 FLOP.
- Lifetime: 9 FLOP.
- Duration: 864,000 blocks, the maximum documented in the official
  [FLOP Yellowpaper §6.2](https://github.com/flop-labs/yellowpaper/blob/main/yellowpaper.md#62-agent-autonomy--operating-without-per-action-consensus).

The 0.9 FLOP per-operation bound follows the existing x402 client limit. The
runtime metadata is checked at run time, and the workflow refuses a different
chain genesis or missing call.

## Idempotency and recovery

The workflow is manual only. It commits a sanitized pending intent before
signing, commits the signed transaction fingerprint before submitting, and
commits the finalized result afterward. `DelegateSessions` is checked before
every transaction. Existing sessions are never widened or recreated. If a run
ends after a transaction fingerprint is committed but before finalized state is
confirmed, the workflow fails closed and requires chain reconciliation before
any further submission.

Logs contain only a `FINAL` status, public account identifiers, block number,
and transaction hash. Credential and session-key values, signed request
bodies, and raw RPC responses are excluded.
