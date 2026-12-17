import unittest

from flopops.funding_policy import FUND_AMOUNT, funding_gate, worst_case_funding_fee


class FundingPolicyTests(unittest.TestCase):
    def test_scales_quote_to_runtime_cap_with_headroom(self):
        bound = worst_case_funding_fee(126_012_764_348_036_048, 57_005_646_758_814_126_256)
        self.assertGreater(bound, 240_000_000_000_000_000)
        self.assertLess(bound, 250_000_000_000_000_000)

    def test_accepts_bounded_self_funding(self):
        bound = funding_gate(
            quoted_fee=126_012_764_348_036_048,
            multiplier_raw=57_005_646_758_814_126_256,
            spec_version=1_014_057,
            owner_free=8_510_982_508_365_363_364,
            delegate_free=0,
            existential_deposit=10_000_000_000_000_000,
        )
        self.assertLessEqual(FUND_AMOUNT + bound, 1_500_000_000_000_000_000)

    def test_refuses_unbounded_or_duplicate_funding(self):
        base = dict(quoted_fee=126_012_764_348_036_048,
                    multiplier_raw=57_005_646_758_814_126_256,
                    spec_version=1_014_057, owner_free=8_510_982_508_365_363_364,
                    delegate_free=0, existential_deposit=10_000_000_000_000_000)
        for update in (dict(delegate_free=1), dict(spec_version=1_014_048),
                       dict(quoted_fee=300_000_000_000_000_000),
                       dict(owner_free=FUND_AMOUNT)):
            with self.subTest(update=update), self.assertRaises(ValueError):
                funding_gate(**(base | update))
