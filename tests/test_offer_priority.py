import unittest
from unittest.mock import patch

from flopops import independent_pick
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

    def test_registry_query_asks_for_every_public_miner(self):
        # The default /api/miners response is capped to the least-loaded page;
        # without all=1, offers from miners off that page are rejected as
        # "not in registry" (observed: 77 of 711 ready rows, no candidate).
        self.assertIn("all=1", independent_pick.REGISTRY)
        self.assertIn("model=", independent_pick.REGISTRY)

    def test_mailbox_requests_full_pages_and_dedupes(self):
        # The default mailbox response is 20 of ~5.7k standing offers; the
        # server caps limit at 100 per page.
        calls = []

        def fake_get_json(url, timeout=25):
            calls.append(url)
            rows = [{"offer": {"miner": "m1", "nonce": "1"}}]
            more = "offset=0" in url
            return {"data": rows, "pagination": {"hasMore": more}}

        with patch.object(independent_pick, "get_json", side_effect=fake_get_json):
            rows = independent_pick.mailbox_rows(pages=3)
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(calls), 2)
        self.assertIn("limit=100", calls[0])
        self.assertIn("offset=0", calls[0])
        self.assertIn("offset=100", calls[1])
