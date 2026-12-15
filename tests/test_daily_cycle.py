import datetime as dt
import tempfile
import unittest
from pathlib import Path

from flopops.daily_cycle import (
    TESTNET_GENESIS, _claim_cooldown, _format_final, _run_spend,
    faucet_readiness, read_state,
)


class DailyCycleTests(unittest.TestCase):
    def test_final_line_omits_unsafe_values(self):
        line = _format_final("2026-12-15T00:00:00Z", {
            "mode": "grant", "spend_skipped": "endpoint_ad_missing",
            "unsafe": "private key material", "also_unsafe": "value|with|delimiters",
        })
        self.assertEqual(
            line,
            "2026-12-15T00:00:00Z|FINAL|mode=grant|spend_skipped=endpoint_ad_missing",
        )

    def test_read_state_accepts_only_sanitized_final_records(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "faucet.log"
            path.write_text(
                "2026-12-15T00:00:00Z|FINAL|mode=grant|spend_skipped=endpoint_ad_missing\n"
                "not-a-final-line|RAW|wallet=response\n"
                "2026-12-15T00:00:01Z|FINAL|payload=unsafe secret\n",
                encoding="utf-8",
            )
            self.assertEqual(read_state(path), [{
                "timestamp": "2026-12-15T00:00:00Z", "mode": "grant",
                "spend_skipped": "endpoint_ad_missing",
            }])

    def test_missing_ad_skips_spend_without_network(self):
        result = _run_spend(
            owner_address="owner", miner="", model="model",
            endpoint_ad_json="", records=[], balance=10**30,
        )
        self.assertEqual(result, {"status": "skipped", "reason": "endpoint_ad_missing"})

    def test_claim_cooldown_and_unknown_reconciliation(self):
        now = dt.datetime(2026, 12, 15, tzinfo=dt.timezone.utc)
        recent = [{"timestamp": "2026-12-14T23:59:00Z", "claim": "finalized"}]
        self.assertEqual(_claim_cooldown(recent, now), "claim_cooldown")
        unknown = [{"timestamp": "2026-12-01T00:00:00Z", "claim": "unknown"}]
        self.assertEqual(_claim_cooldown(unknown, now), "claim_requires_reconciliation")

    def test_faucet_readiness_reads_nested_status_and_fails_closed(self):
        limits = {
            "network": "testnet", "stale": False, "signingHeld": False,
            "claimService": {"genesisHash": TESTNET_GENESIS, "indexerReady": True},
            "faucet": {"status": "open", "funded": True,
                       "agent": {"claimPath": "/v1/testnet/agent-claims"}},
        }
        self.assertEqual(faucet_readiness(limits), "open")
        limits["stale"] = True
        self.assertEqual(faucet_readiness(limits), "stale")
        limits["stale"] = False
        limits["faucet"]["agent"]["claimPath"] = "/unexpected"
        self.assertEqual(faucet_readiness(limits), "metadata_invalid")


if __name__ == "__main__":
    unittest.main()
