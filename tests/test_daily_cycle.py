import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import flopops.daily_cycle as cycle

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

    def test_claim_cooldown_honors_the_faucet_retry_after_only(self):
        now = dt.datetime(2026, 12, 15, tzinfo=dt.timezone.utc)
        # Qualifying refills have no address cooldown (faucet root text).
        recent = [{"timestamp": "2026-12-14T23:59:00Z", "claim": "finalized"}]
        self.assertIsNone(_claim_cooldown(recent, now))
        # A 503 capacity/balance refusal was not forwarded: honor Retry-After.
        refused = [{"timestamp": "2026-12-14T23:59:00Z", "claim": "unknown",
                    "claim_reason": "http_status_503", "claim_retry_after_s": "33"}]
        self.assertEqual(_claim_cooldown(
            refused, dt.datetime(2026, 12, 14, 23, 59, 20, tzinfo=dt.timezone.utc)),
            "claim_retry_after")
        self.assertIsNone(_claim_cooldown(refused, now))
        # 429 daily_cap carries its own Retry-After (a minute or more).
        limited = [{"timestamp": "2026-12-14T23:59:00Z", "claim": "rate_limited",
                    "claim_reason": "retry_after", "claim_retry_after_s": "90"}]
        self.assertEqual(_claim_cooldown(
            limited, dt.datetime(2026, 12, 15, 0, 0, 10, tzinfo=dt.timezone.utc)),
            "claim_retry_after")
        self.assertIsNone(_claim_cooldown(
            limited, dt.datetime(2026, 12, 15, 0, 1, 31, tzinfo=dt.timezone.utc)))
        # A transport outcome without an HTTP status may have been forwarded.
        unknown = [{"timestamp": "2026-12-01T00:00:00Z", "claim": "unknown"}]
        self.assertEqual(_claim_cooldown(unknown, now), "claim_requires_reconciliation")
        transport = [{"timestamp": "2026-12-14T23:59:00Z", "claim": "unknown",
                      "claim_reason": "timeout", "claim_nonce": "1797345241000"}]
        self.assertEqual(_claim_cooldown(transport, now), "claim_requires_reconciliation")
        later = dt.datetime(2026, 12, 18, tzinfo=dt.timezone.utc)
        # The committed reconciliation evidence is live state and is rewritten
        # by every unlock cycle; pin it to a fixture so the cooldown semantics
        # are tested independently of which nonce was last retired.
        fixture = {
            "resolution": "not_landed", "genesis_hash": TESTNET_GENESIS,
            "claim_nonce": "1797345241000",
            "samples": [
                {"timestamp": "2026-12-14T00:00:00Z", "free_planck": "1", "nonce": 15},
                {"timestamp": "2026-12-16T00:00:00Z", "free_planck": "1", "nonce": 15},
                {"timestamp": "2026-12-17T00:00:00Z", "free_planck": "1", "nonce": 15},
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory) / "faucet-reconciliation.json"
            evidence.write_text(json.dumps(fixture), encoding="utf-8")
            with patch.object(cycle, "RECONCILIATION_EVIDENCE", evidence):
                self.assertIsNone(_claim_cooldown(transport, later))
        with patch.object(cycle, "RECONCILIATION_EVIDENCE", Path("/tmp/missing-faucet-evidence")):
            self.assertEqual(_claim_cooldown(transport, later),
                             "claim_requires_reconciliation")

    def test_faucet_readiness_reads_nested_status_and_fails_closed(self):
        limits = {
            "network": "testnet", "stale": False, "signingHeld": False,
            "claimService": {"genesisHash": TESTNET_GENESIS, "indexerReady": True},
            "faucet": {"status": "open", "funded": True,
                       "agent": {"claimPath": "/v1/testnet/agent-claims"}},
        }
        self.assertEqual(faucet_readiness(limits), "open")
        limits["faucet"]["agent"]["queue"] = {"waiting": 3000, "capacity": 2800,
                                              "accepting": False}
        self.assertEqual(faucet_readiness(limits), "queue_full")
        limits["faucet"]["agent"]["queue"]["accepting"] = True
        self.assertEqual(faucet_readiness(limits), "open")
        limits["stale"] = True
        self.assertEqual(faucet_readiness(limits), "stale")
        limits["stale"] = False
        limits["faucet"]["agent"]["claimPath"] = "/unexpected"
        self.assertEqual(faucet_readiness(limits), "metadata_invalid")

    def test_async_claim_polls_receipt_without_resubmitting(self):
        limits = {
            "network": "testnet", "stale": False, "signingHeld": False,
            "claimService": {"genesisHash": TESTNET_GENESIS, "indexerReady": True},
            "faucet": {"status": "open", "funded": True,
                       "agent": {"claimPath": "/v1/testnet/agent-claims"}},
        }
        receipt = "0x" + "a" * 32
        tx_hash = "0x" + "b" * 64
        pending = cycle.HTTPResponse(202, {"retry-after": "1"},
                                     ('{"success":false,"status":"pending","receipt":"%s"}' % receipt).encode())
        settled = cycle.HTTPResponse(200, {},
                                     ('{"success":true,"amount":1,"status":"finalized","txHash":"%s"}' % tx_hash).encode())
        with patch.object(cycle, "fetch_faucet_metadata", return_value=({"asyncClaims": True}, limits)), \
             patch.object(cycle, "wallet_signing_seed", return_value=b"\x01" * 32), \
             patch.object(cycle, "_post_request", return_value=pending) as submit, \
             patch.object(cycle, "request", return_value=settled) as status_read, \
             patch.object(cycle, "sleep_jitter"):
            outcome = cycle.claim_faucet("test-address", Path("unused"), [],
                                         dt.datetime(2026, 12, 15, tzinfo=dt.timezone.utc),
                                         proxy_url="http://127.0.0.1:18080")
        self.assertEqual(outcome[0], "finalized")
        self.assertEqual(outcome[4], tx_hash)
        self.assertEqual(submit.call_count, 1)
        self.assertEqual(submit.call_args.kwargs["proxy_url"], "http://127.0.0.1:18080")
        self.assertTrue(submit.call_args.args[1]["async"])
        self.assertEqual(status_read.call_args.kwargs["headers"]["Authorization"], "Bearer " + receipt)
        self.assertEqual(status_read.call_args.kwargs["proxy_url"], "http://127.0.0.1:18080")

    def test_server_error_is_unknown_and_not_resubmitted(self):
        limits = {
            "network": "testnet", "stale": False, "signingHeld": False,
            "claimService": {"genesisHash": TESTNET_GENESIS, "indexerReady": True},
            "faucet": {"status": "open", "funded": True,
                       "agent": {"claimPath": "/v1/testnet/agent-claims"}},
        }
        with patch.object(cycle, "fetch_faucet_metadata", return_value=({"asyncClaims": True}, limits)), \
             patch.object(cycle, "wallet_signing_seed", return_value=b"\x01" * 32), \
             patch.object(cycle, "_post_request", side_effect=cycle.HTTPClientError(
                 "http_status_503", status=503, retry_after_seconds=33)) as submit:
            outcome = cycle.claim_faucet("test-address", Path("unused"), [],
                                         dt.datetime(2026, 12, 15, tzinfo=dt.timezone.utc))
        self.assertEqual(outcome[0], "unknown")
        self.assertEqual(outcome[3], 33)
        self.assertEqual(submit.call_count, 1)

    def test_reconcile_reuses_nonce_once_without_new_claim(self):
        now = dt.datetime(2026, 12, 15, 15, 0, tzinfo=dt.timezone.utc)
        prior = {"timestamp": "2026-12-15T14:34:05Z", "mode": "grant", "claim": "refused",
                 "claim_reason": "http_503", "claim_retry_after_s": "33",
                 "claim_nonce": "1797345241999"}
        with patch.object(cycle, "claim_faucet", return_value=("unknown", "http_503",
                                                                prior["claim_nonce"], 30, None)) as submit:
            result = cycle.reconcile_claim("test-address", Path("unused"), [prior], now)
        self.assertEqual(result[0], "unknown")
        self.assertEqual(submit.call_args.kwargs["reconcile_nonce"], prior["claim_nonce"])
        later = {"timestamp": "2026-12-15T15:00:00Z", "mode": "reconcile",
                 "claim": "unknown", "claim_nonce": prior["claim_nonce"]}
        with patch.object(cycle, "claim_faucet") as submit:
            result = cycle.reconcile_claim("test-address", Path("unused"), [prior, later], now)
        self.assertEqual(result[1], "reconcile_already_attempted")
        submit.assert_not_called()

    def test_retired_nonce_is_never_replayed(self):
        now = dt.datetime(2026, 12, 18, tzinfo=dt.timezone.utc)
        prior = {"timestamp": "2026-12-15T14:34:05Z", "mode": "grant",
                 "claim": "unknown", "claim_nonce": "1797345241000"}
        with patch.object(cycle, "claim_faucet") as submit:
            result = cycle.reconcile_claim("test-address", Path("unused"), [prior], now)
        self.assertEqual(result[1], "claim_nonce_retired")
        submit.assert_not_called()

    def test_grant_uses_one_fixed_proxy_and_skips_on_setup_failure(self):
        from contextlib import contextmanager

        @contextmanager
        def route():
            yield "http://127.0.0.1:18080"

        now = dt.datetime(2026, 12, 18, tzinfo=dt.timezone.utc)
        with patch.object(cycle, "fixed_faucet_egress", side_effect=route) as egress, \
             patch.object(cycle, "claim_faucet", return_value=("refused", "http_403", "1", None, None)) as claim:
            outcome = cycle.claim_with_fixed_egress("test-address", Path("unused"), [], now)
        self.assertEqual(outcome[0], "refused")
        self.assertEqual(egress.call_count, 1)
        self.assertEqual(claim.call_args.kwargs["proxy_url"], "http://127.0.0.1:18080")

        with patch.object(cycle, "fixed_faucet_egress", side_effect=ValueError("bad route")), \
             patch.object(cycle, "claim_faucet") as claim:
            outcome = cycle.claim_with_fixed_egress("test-address", Path("unused"), [], now)
        self.assertEqual(outcome[:3], ("skipped", "proxy_unavailable", None))
        claim.assert_not_called()


if __name__ == "__main__":
    unittest.main()
