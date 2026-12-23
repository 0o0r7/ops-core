import unittest

from flopops.claim_outcome import classify, classify_record, normalize_http_reason


class ClaimOutcomeTests(unittest.TestCase):
    def test_forwarded_only_for_a_confirmed_claim(self):
        self.assertEqual(classify("finalized"), "forwarded")
        self.assertEqual(classify("finalized", None), "forwarded")
        self.assertEqual(classify("pending", "claim_pending"), "pending:claim_pending")
        self.assertEqual(classify("unknown", "claim_response_invalid"),
                         "unknown:claim_response_invalid")

    def test_http_status_is_normalized_not_invented(self):
        self.assertEqual(classify("refused", "http_403"), "http_status_403")
        self.assertEqual(classify("unknown", "http_status_503"), "http_status_503")
        self.assertEqual(normalize_http_reason("http_status_429"), "http_status_429")
        self.assertEqual(normalize_http_reason("http_1015"), "http_status_1015")
        self.assertIsNone(normalize_http_reason("faucet_closed"))
        self.assertIsNone(normalize_http_reason(None))
        self.assertIsNone(normalize_http_reason("http_99"))

    def test_skipped_reasons_carry_their_detail(self):
        self.assertEqual(classify("skipped", "faucet_closed"), "skipped:faucet_closed")
        self.assertEqual(classify("skipped", "proxy_unavailable"), "skipped:proxy_unavailable")
        self.assertEqual(classify("rate_limited", "retry_after"), "skipped:retry_after")
        self.assertEqual(classify("skipped"), "skipped:skipped")

    def test_classification_is_idempotent(self):
        for status, reason in (("skipped", "faucet_closed"), ("refused", "http_403"),
                               ("finalized", None), ("unknown", "http_status_503")):
            first = classify(status, reason)
            self.assertEqual(classify(status, first), first, (status, reason))

    def test_record_keys_are_unchanged(self):
        record = {"recorded_at_utc": "2026-12-23T07:57:29Z", "claim": "unknown",
                  "reason": "http_status_503", "claim_tx": None, "requests": 80,
                  "windows": 4, "routes_retired": 0, "owner_free_planck": None,
                  "funded": False}
        updated = classify_record(record)
        self.assertEqual(list(updated), list(record))
        self.assertEqual(updated["claim"], "unknown")
        self.assertEqual(updated["reason"], "http_status_503")
        skipped = classify_record(record | {"claim": "skipped", "reason": "faucet_closed"})
        self.assertEqual(list(skipped), list(record))
        self.assertEqual(skipped["reason"], "skipped:faucet_closed")

    def test_non_mapping_record_is_rejected(self):
        with self.assertRaises(TypeError):
            classify_record(["claim"])


if __name__ == "__main__":
    unittest.main()
