import json
import unittest

from flopops.balance_sources import (
    BROWSER_UA,
    BalanceReading,
    read_balance_with_fallback,
    read_flopscan,
)
from flopops.http_helper import HTTPClientError

ADDRESS = "5CvpfskrK48MtfqmH1NQnXHfGWTRBM8Vwo4YzCkQwvKuEbfq"


class FakeResponse:
    def __init__(self, status, payload):
        self.status = status
        self.body = json.dumps(payload).encode("utf-8") if payload is not None else b""


def scripted_fetch(responses):
    calls = []

    def fetch(url, *, headers=None, timeout=None, max_response_bytes=None):
        calls.append({"url": url, "headers": headers or {}, "timeout": timeout})
        outcome = responses.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    return fetch, calls


def reading(planck, source="flopscan", live=True):
    return BalanceReading(ADDRESS, planck, source, live, 1, None, None,
                          "2026-12-23T12:00:00Z")


class FlopscanReadTests(unittest.TestCase):
    def test_successful_read_labels_the_source_and_uses_a_browser_ua(self):
        fetch, calls = scripted_fetch([FakeResponse(200, {"address": ADDRESS,
                                                          "balance": "2010610588177179752",
                                                          "liveBalance": True})])
        sleeps = []
        result = read_flopscan(ADDRESS, fetch=fetch, sleep=sleeps.append)
        self.assertEqual(result.free_planck, 2010610588177179752)
        self.assertEqual(result.source, "flopscan")
        self.assertTrue(result.live_balance)
        self.assertEqual(result.attempts, 1)
        self.assertEqual(sleeps, [])
        self.assertEqual(calls[0]["headers"]["User-Agent"], BROWSER_UA)
        self.assertTrue(calls[0]["url"].endswith("/api/accounts/" + ADDRESS))

    def test_era_t_reader_error_is_retried_with_backoff_then_reported(self):
        unavailable = FakeResponse(200, {"error": "Era-T reader unavailable"})
        fetch, calls = scripted_fetch([unavailable, unavailable, unavailable])
        sleeps = []
        result = read_flopscan(ADDRESS, fetch=fetch, sleep=sleeps.append)
        self.assertEqual(len(calls), 3)
        self.assertEqual(sleeps, [2, 5])
        self.assertIsNone(result.free_planck)
        self.assertEqual(result.source, "unavailable")
        self.assertEqual(result.detail, "flopscan_error:Era-T reader unavailable")

    def test_retry_after_is_honored_and_capped(self):
        fetch, _ = scripted_fetch([
            HTTPClientError("http_status_429", status=429, retry_after_seconds=45),
            FakeResponse(200, {"address": ADDRESS, "balance": "5", "liveBalance": True}),
        ])
        sleeps = []
        result = read_flopscan(ADDRESS, fetch=fetch, sleep=sleeps.append)
        self.assertEqual(sleeps, [20])
        self.assertEqual(result.free_planck, 5)

    def test_invalid_balance_is_never_reported_as_a_number(self):
        for payload in ({"balance": 12}, {"balance": "-1"}, {"address": ADDRESS}, {}):
            with self.subTest(payload=payload):
                fetch, _ = scripted_fetch([FakeResponse(200, payload)] * 3)
                result = read_flopscan(ADDRESS, fetch=fetch, sleep=lambda _delay: None)
                self.assertIsNone(result.free_planck)
                self.assertEqual(result.source, "unavailable")


class FallbackTests(unittest.TestCase):
    def test_rpc_fallback_labels_its_source(self):
        result = read_balance_with_fallback(
            ADDRESS,
            flopscan_reader=lambda address: reading(None, source="unavailable", live=None),
            rpc_reader=lambda address: 42,
        )
        self.assertEqual(result.free_planck, 42)
        self.assertEqual(result.source, "rpc")
        self.assertIsNone(result.live_balance)

    def test_both_sources_failing_stays_unavailable(self):
        def broken(address):
            raise OSError("rpc down")

        result = read_balance_with_fallback(
            ADDRESS,
            flopscan_reader=lambda address: reading(None, source="unavailable", live=None),
            rpc_reader=broken,
        )
        self.assertIsNone(result.free_planck)
        self.assertEqual(result.source, "unavailable")
        self.assertIn("rpc_unavailable", result.normalized()["detail"])

    def test_normalized_output_carries_the_source_label(self):
        payload = reading(2_010_610_588_177_179_752).normalized()
        self.assertEqual(payload["source"], "flopscan")
        self.assertEqual(payload["free_flop"], "2.010610588177179752")
        self.assertEqual(payload["observed_at_utc"], "2026-12-23T12:00:00Z")
        self.assertNotIn("body", payload)

    def test_address_is_required(self):
        with self.assertRaises(ValueError):
            read_flopscan("")
        with self.assertRaises(ValueError):
            read_flopscan(ADDRESS, attempts=0)


if __name__ == "__main__":
    unittest.main()
