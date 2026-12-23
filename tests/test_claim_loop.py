import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import flopops.claim_loop as claim_loop
from flopops.http_helper import HTTPClientError

NODE_A = {"proto": "vless", "server": "192.0.2.1", "port": 443, "uuid": "test-a"}
NODE_B = {"proto": "vless", "server": "198.51.100.7", "port": 443, "uuid": "test-b"}
TX_HASH = "0x" + "a" * 64


class _FakeBox:
    def __init__(self, *args, **kwargs):
        self.stopped = False

    def start(self):
        return self

    def stop(self):
        self.stopped = True


class _Args:
    def __init__(self, min_retry_delay=30):
        self.min_retry_delay = min_retry_delay


def _window(candidates, claim_side_effect, deadline=5.0, budget=40, burn=None,
            min_retry_delay=0):
    """Run one window with the proxy route and faucet fully mocked."""
    with patch.dict(os.environ, {"OPS_CORE_SINGBOX_BINARY": "/tmp/sing-box-test"}), \
         patch.object(claim_loop, "load_candidates", return_value=candidates), \
         patch.object(claim_loop, "health_check", lambda node: None), \
         patch.object(claim_loop, "SingBox", _FakeBox), \
         patch.object(claim_loop, "claim_faucet", side_effect=claim_side_effect), \
         patch.object(claim_loop, "sleep_jitter"), \
         patch.object(claim_loop, "save_burn", lambda value: None):
        return claim_loop.run_window(
            Path("unused"), "5Es3Efg7WcuH3hz6ifaACTd5dwqLztaQspbTL7p55HqyJ4r9",
            "1", {} if burn is None else burn,
            __import__("time").monotonic() + deadline, budget,
            _Args(min_retry_delay=min_retry_delay),
        )


class ClaimLoopResilienceTests(unittest.TestCase):
    def test_metadata_network_error_is_retried_inside_the_window(self):
        # 2026-12-23 09:41 run: fetch_faucet_metadata raised network_unavailable
        # before any signed payload was sent and aborted the whole run.
        calls = {"n": 0}

        def flaky(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise HTTPClientError("network_unavailable")
            return "finalized", None, "1", None, TX_HASH

        record, used = _window([NODE_A], flaky)
        self.assertEqual(record["claim"], "finalized")
        self.assertEqual(record["claim_tx"], TX_HASH)
        self.assertEqual(record["requests"], 2)
        self.assertEqual(used, 2)

    def test_metadata_network_error_exhausting_the_window_records_unknown(self):
        def dead(*args, **kwargs):
            raise HTTPClientError("network_unavailable")

        record, used = _window([NODE_A], dead, deadline=0.5, min_retry_delay=30)
        self.assertEqual(record["claim"], "unknown")
        self.assertEqual(record["reason"], "network_unavailable")
        self.assertIsNone(record["claim_tx"])
        self.assertEqual(record["requests"], 1)
        self.assertEqual(used, 1)

    def test_rate_limit_retry_after_is_honored_inside_the_window(self):
        # 429 daily_cap: "wait the Retry-After (a minute or more), then ask once".
        calls = {"n": 0}

        def limited(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                return "rate_limited", "retry_after", "1", 2, None
            return "finalized", None, "1", None, TX_HASH

        record, used = _window([NODE_A], limited)
        self.assertEqual(record["claim"], "finalized")
        self.assertEqual(used, 2)

    def test_subscription_fetch_error_reports_proxy_unavailable(self):
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / "sing-box"
            binary.write_text("", encoding="utf-8")
            with patch.dict(os.environ, {"PROXY_SUB_URL": "https://example.test/sub",
                                         "OPS_CORE_SINGBOX_BINARY": str(binary)}), \
                 patch.object(claim_loop, "http_request",
                              side_effect=HTTPClientError("network_unavailable")):
                with self.assertRaises(ValueError) as raised:
                    claim_loop.load_candidates({})
        self.assertEqual(str(raised.exception), "proxy_unavailable")


class ClaimLoopRotationTests(unittest.TestCase):
    """The private-repo winning strategy: rotate exit nodes inside a window."""

    def test_edge_rejection_burns_node_and_rotates_to_next_candidate(self):
        # An edge-blocked exit (403/1015) must not end the run: burn the node
        # and try the next candidate with the same nonce.
        calls = {"n": 0}

        def blocked_then_landed(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                return "refused", "http_403", "1", None, None
            return "finalized", None, "1", None, TX_HASH

        burn = {}
        record, used = _window([NODE_A, NODE_B], blocked_then_landed, burn=burn)
        self.assertEqual(record["claim"], "finalized")
        self.assertEqual(used, 2)
        self.assertEqual(record["routes_retired"], 1)
        self.assertIn("192.0.2.1:443", burn)
        self.assertEqual(burn["192.0.2.1:443"]["reason"], "edge_rejected")

    def test_wallet_level_refusals_stop_after_three_candidates(self):
        # A refusal agreed by three distinct exit nodes is the address's own
        # state: rotating further cannot help and would be spam.
        def always_refused(*args, **kwargs):
            return "refused", "http_400", "1", None, None

        record, used = _window([NODE_A, NODE_B, NODE_A], always_refused)
        self.assertEqual(record["claim"], "refused")
        self.assertTrue(record.get("permanent"))
        self.assertEqual(used, 3)

    def test_consecutive_503_gate_rotates_for_a_clean_egress(self):
        # The 503 capacity gate is faucet-global, but after four consecutive
        # blocks one candidate diversifying the egress is still polite.
        calls = {"n": 0}

        def gated_then_landed(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] <= 4:
                return "unknown", "http_status_503", "1", 5, None
            return "finalized", None, "1", None, TX_HASH

        record, used = _window([NODE_A, NODE_B], gated_then_landed, deadline=120)
        self.assertEqual(record["claim"], "finalized")
        self.assertEqual(used, 5)

    def test_finalized_stops_rotating_immediately(self):
        calls = {"n": 0}

        def landed_first(*args, **kwargs):
            calls["n"] += 1
            return "finalized", None, "1", None, TX_HASH

        record, used = _window([NODE_A, NODE_B], landed_first)
        self.assertEqual(record["claim"], "finalized")
        self.assertEqual(used, 1)
        self.assertEqual(calls["n"], 1)


if __name__ == "__main__":
    unittest.main()
