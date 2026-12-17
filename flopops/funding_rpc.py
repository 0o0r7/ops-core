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

