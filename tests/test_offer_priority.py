import unittest

from flopops.independent_pick import MIN_V7_ESCROW_PLANCK, offer_priority


def candidate(minimum, failed=0, settled=100, expiry=2000):
    return dict(escrow=minimum, open_failed=failed, settled=settled,
                row={"offer": {"expiry": str(expiry)}})


class OfferPriorityTests(unittest.TestCase):
    def test_lower_minimum_does_not_win_when_both_cost_the_floor(self):
        floor = MIN_V7_ESCROW_PLANCK
        self.assertLess(offer_priority(candidate(floor)), offer_priority(candidate(1, failed=3)))
        self.assertEqual(offer_priority(candidate(1)), offer_priority(candidate(floor)))

    def test_one_planck_of_actual_cost_takes_precedence(self):
        floor = MIN_V7_ESCROW_PLANCK
        self.assertLess(offer_priority(candidate(floor, failed=5)),
                        offer_priority(candidate(floor + 1)))

    def test_history_then_expiry_break_ties(self):
        self.assertLess(offer_priority(candidate(1, settled=101)), offer_priority(candidate(1)))
        self.assertLess(offer_priority(candidate(1, expiry=2001)), offer_priority(candidate(1)))
