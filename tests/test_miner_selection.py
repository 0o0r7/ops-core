import unittest

from flopops.miner_selection import (
    MAX_REFUND_RATIO,
    candidate_rank,
    observed_refund_ratio,
    refund_ratio,
    refund_ratio_exceeds,
)


class RefundRatioTests(unittest.TestCase):
    def test_ratio_is_measured_from_public_facts(self):
        facts = {"reliability": {"settledCount": 90, "refundedCount": 10}}
        self.assertAlmostEqual(refund_ratio(facts), 0.1)
        self.assertFalse(refund_ratio_exceeds(facts))

    def test_missing_facts_never_produce_a_ratio(self):
        for facts in (None, {}, {"reliability": {}}, {"reliability": {"settledCount": 10}},
                      {"reliability": {"refundedCount": 3}}, {"reliability": "unknown"}):
            with self.subTest(facts=facts):
                self.assertIsNone(refund_ratio(facts))
                self.assertFalse(refund_ratio_exceeds(facts))

    def test_ratio_above_the_cap_excludes_a_measured_miner(self):
        over = {"reliability": {"settledCount": 50, "refundedCount": 50}}
        at_cap = {"reliability": {"settledCount": 75, "refundedCount": 25}}
        self.assertTrue(refund_ratio_exceeds(over))
        self.assertFalse(refund_ratio_exceeds(at_cap))
        self.assertEqual(refund_ratio(at_cap), MAX_REFUND_RATIO)

    def test_alternate_fact_keys_are_accepted(self):
        facts = {"reliability": {"settled": 80, "timeoutRefundCount": 20}}
        self.assertAlmostEqual(refund_ratio(facts), 0.2)

    def test_negative_or_boolean_counts_are_ignored(self):
        for reliability in ({"settledCount": -1, "refundedCount": 5},
                            {"settledCount": True, "refundedCount": 5}):
            with self.subTest(reliability=reliability):
                self.assertIsNone(refund_ratio({"reliability": reliability}))


class CandidateRankTests(unittest.TestCase):
    def candidate(self, **overrides):
        base = {"fits": True, "escrow": 900_000_000_000_000_000, "open_failed": 0,
                "settled": 500, "expiry": 1000, "refund_ratio": None}
        base.update(overrides)
        return base

    def test_capacity_outranks_everything_else(self):
        self.assertLess(candidate_rank(self.candidate()),
                        candidate_rank(self.candidate(fits=False)))

    def test_measured_low_refund_outranks_unmeasured(self):
        measured = self.candidate(refund_ratio=0.05)
        unmeasured = self.candidate()
        self.assertLess(candidate_rank(measured), candidate_rank(unmeasured))

    def test_lower_refund_ratio_wins_between_measured_miners(self):
        low = self.candidate(refund_ratio=0.02)
        high = self.candidate(refund_ratio=0.20)
        self.assertLess(candidate_rank(low), candidate_rank(high))

    def test_cost_and_history_break_ties(self):
        cheap = self.candidate(refund_ratio=0.02, escrow=500_000_000_000_000_000)
        dear = self.candidate(refund_ratio=0.02)
        self.assertLess(candidate_rank(cheap), candidate_rank(dear))
        fewer_failures = self.candidate(refund_ratio=0.02, open_failed=1)
        more_failures = self.candidate(refund_ratio=0.02, open_failed=4)
        self.assertLess(candidate_rank(fewer_failures), candidate_rank(more_failures))


class OwnSampleTests(unittest.TestCase):
    def test_observed_ratio_uses_only_our_resolved_samples(self):
        records = [{"outcome": "settled"}, {"outcome": "refunded"},
                   {"outcome": "failed"}, {"outcome": "unknown"}]
        self.assertEqual(observed_refund_ratio(records), 0.5)
        self.assertIsNone(observed_refund_ratio([{"outcome": "failed"}]))
        self.assertIsNone(observed_refund_ratio([]))


if __name__ == "__main__":
    unittest.main()
