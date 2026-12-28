"""One HTTP extrinsic submission with bounded finalized-block inspection."""

from __future__ import annotations

import time


def submit_and_wait(substrate: SubstrateInterface, extrinsic, tx_hash: str,
                    timeout_seconds: int = 150) -> str | None:
    """Broadcast once over HTTP, then inspect finalized blocks without a subscription."""
    last_scanned = substrate.get_block_number(substrate.get_chain_finalised_head())
    receipt = substrate.submit_extrinsic(extrinsic, wait_for_inclusion=False,
                                         wait_for_finalization=False)
    if receipt.extrinsic_hash != tx_hash:
        raise ValueError("submitted_transaction_changed")
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        head = substrate.get_block_number(substrate.get_chain_finalised_head())
        for number in range(last_scanned + 1, head + 1):
            block_hash = substrate.get_block_hash(number)
            block = substrate.get_block(block_hash=block_hash)
            if any("0x" + item.extrinsic_hash.hex() == tx_hash
                   for item in block["extrinsics"]):
                return block_hash
        last_scanned = head
        time.sleep(3)
    return None


def submit_with_pool_retry(substrate: SubstrateInterface, extrinsic, tx_hash: str,
                           attempts: int = 10, wait_seconds: int = 75,
                           pause_seconds: int = 30) -> str | None:
    """Broadcast the exact prepared extrinsic across pool-capacity windows.

    A saturated pool answers 1014/1016 ("the transaction couldn't enter the
    pool because of the limit") and drops the transaction instantly. The
    prepared bytes are deterministic, so re-broadcasting them unchanged is
    safe: the pool deduplicates an already-imported transaction instead of
    double-sending (chain-verified on 2026-12-28 with the drain). Each attempt
    is followed by bounded finalized-block scanning; a None return means the
    transaction was never observed included and stays parked for the next
    reconciliation run.
    """
    for attempt in range(attempts):
        try:
            block_hash = submit_and_wait(substrate, extrinsic, tx_hash,
                                         timeout_seconds=wait_seconds)
            if block_hash is not None:
                return block_hash
            print(f"FINAL|funding_pool=admitted_not_included|attempt={attempt}")
        except Exception as exc:
            print(f"pool retry {attempt}: {type(exc).__name__}: {str(exc)[:120]}")
        time.sleep(pause_seconds)
    return None

