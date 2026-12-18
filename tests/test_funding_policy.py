import unittest
from unittest.mock import Mock, patch

from flopops.funding_rpc import submit_and_wait
from flopops.funding_policy import (
    FUND_AMOUNT, PREVIOUS_TRANSFER, V7_OWNER, V7_DELEGATE, V7_INITIAL_DELEGATE,
    funding_gate, v7_funding_allowed, worst_case_funding_fee,
)


class FundingPolicyTests(unittest.TestCase):
    def test_v7_preserves_owner_floor_and_rejects_changed_delegate_or_fee(self):
        base = dict(quoted_fee=126_012_764_348_036_048,
                    multiplier_raw=57_005_646_758_814_126_256,
                    spec_version=1_014_057, owner_free=7_175_000_000_000_000_000,
                    delegate_free=957_509_731_116_889_575, existential_deposit=10**15)
        self.assertLessEqual(funding_gate(**base, v7=True), 250_000_000_000_000_000)
        for update in (dict(owner_free=base["owner_free"] - 1), dict(delegate_free=0),
                       dict(delegate_free=V7_INITIAL_DELEGATE + 1),
                       dict(delegate_free=V7_INITIAL_DELEGATE + 2_300_000_000_000_000_000),
                       dict(quoted_fee=200_000_000_000_000_000)):
            with self.subTest(update=update), self.assertRaises(ValueError):
                funding_gate(**(base | update), v7=True)
        with self.assertRaises(ValueError):
            funding_gate(**base)

    def test_v7_requires_confirmed_original_funding_and_legacy_registration(self):
        identity = dict(owner=V7_OWNER, delegate=V7_DELEGATE, network="testnet", genesis="chain")
        previous = dict(**identity, status="funded", tx_hash=PREVIOUS_TRANSFER,
                        amount_planck=str(FUND_AMOUNT), block_number=1542314)
        registration = dict(**identity, status="registered", scope="ComputeChannel",
                            per_tx_flop="0.9", daily_flop="0.9", lifetime_flop="9")
        self.assertTrue(v7_funding_allowed(previous, registration, "chain"))
        for update in (dict(status="broadcast_attempted"), dict(tx_hash="another"),
                       dict(delegate="other"), dict(owner="other"), dict(block_number=None)):
            self.assertFalse(v7_funding_allowed(previous | update, registration, "chain"))
        self.assertFalse(v7_funding_allowed(previous, registration | {"per_tx_flop": "3.5"}, "chain"))

    def test_http_submission_uses_no_websocket_subscription(self):
        chain = Mock()
        chain.get_chain_finalised_head.side_effect = ["head-1", "head-2"]
        chain.get_block_number.side_effect = [100, 101]
        chain.get_block_hash.return_value = "block-101"
        chain.submit_extrinsic.return_value.extrinsic_hash = "0x" + "ab" * 32
        chain.get_block.return_value = {"extrinsics": [Mock(extrinsic_hash=bytes.fromhex("ab" * 32))]}
        with patch("flopops.funding_rpc.time.monotonic", side_effect=[0, 1]):
            block = submit_and_wait(chain, Mock(), "0x" + "ab" * 32)
        self.assertEqual(block, "block-101")
        self.assertEqual(chain.submit_extrinsic.call_args.kwargs,
                         {"wait_for_inclusion": False, "wait_for_finalization": False})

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
