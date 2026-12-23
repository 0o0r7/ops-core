import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import flopops.claim_loop as claim_loop
from flopops.http_helper import HTTPClientError

NODE = {"proto": "vless", "server": "192.0.2.1", "port": 443, "uuid": "test"}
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

        with patch.dict(os.environ, {"OPS_CORE_SINGBOX_BINARY": "/tmp/sing-box-test"}), \
             patch.object(claim_loop, "select_node", return_value=(NODE, 0)), \
             patch.object(claim_loop, "SingBox", _FakeBox), \
             patch.object(claim_loop, "claim_faucet", side_effect=flaky), \
             patch.object(claim_loop, "sleep_jitter"):
            record, used = claim_loop.run_window(
                Path("unused"), "5Es3Efg7WcuH3hz6ifaACTd5dwqLztaQspbTL7p55HqyJ4r9",
                "1", {}, time.monotonic() + 5, 5, _Args(min_retry_delay=0),
            )
        self.assertEqual(record["claim"], "finalized")
        self.assertEqual(record["claim_tx"], TX_HASH)
        self.assertEqual(record["requests"], 2)
        self.assertEqual(used, 2)

    def test_metadata_network_error_exhausting_the_window_records_unknown(self):
        with patch.dict(os.environ, {"OPS_CORE_SINGBOX_BINARY": "/tmp/sing-box-test"}), \
             patch.object(claim_loop, "select_node", return_value=(NODE, 0)), \
             patch.object(claim_loop, "SingBox", _FakeBox), \
             patch.object(claim_loop, "claim_faucet",
                          side_effect=HTTPClientError("network_unavailable")), \
             patch.object(claim_loop, "sleep_jitter"):
            record, used = claim_loop.run_window(
                Path("unused"), "5Es3Efg7WcuH3hz6ifaACTd5dwqLztaQspbTL7p55HqyJ4r9",
                "1", {}, time.monotonic() + 0.5, 5, _Args(),
            )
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

        with patch.dict(os.environ, {"OPS_CORE_SINGBOX_BINARY": "/tmp/sing-box-test"}), \
             patch.object(claim_loop, "select_node", return_value=(NODE, 0)), \
             patch.object(claim_loop, "SingBox", _FakeBox), \
             patch.object(claim_loop, "claim_faucet", side_effect=limited), \
             patch.object(claim_loop, "sleep_jitter") as sleeper:
            record, used = claim_loop.run_window(
                Path("unused"), "5Es3Efg7WcuH3hz6ifaACTd5dwqLztaQspbTL7p55HqyJ4r9",
                "1", {}, time.monotonic() + 5, 5, _Args(min_retry_delay=0),
            )
        self.assertEqual(record["claim"], "finalized")
        self.assertEqual(used, 2)
        self.assertEqual(sleeper.call_count, 1)
        self.assertEqual(sleeper.call_args.args[0], 2)

    def test_subscription_fetch_error_reports_proxy_unavailable(self):
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / "sing-box"
            binary.write_text("", encoding="utf-8")
            with patch.dict(os.environ, {"PROXY_SUB_URL": "https://example.test/sub",
                                         "OPS_CORE_SINGBOX_BINARY": str(binary)}), \
                 patch.object(claim_loop, "http_request",
                              side_effect=HTTPClientError("network_unavailable")):
                with self.assertRaises(ValueError) as raised:
                    claim_loop.select_node({})
        self.assertEqual(str(raised.exception), "proxy_unavailable")


if __name__ == "__main__":
    unittest.main()
