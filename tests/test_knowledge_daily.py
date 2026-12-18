import os
import unittest
from unittest.mock import patch

from flopops import knowledge_daily as collector


class KnowledgeCollectorTests(unittest.TestCase):
    def test_x_without_token_is_explicitly_unavailable(self):
        with patch.dict(os.environ, {}, clear=True):
            lines = collector.collect_x_history()
        self.assertTrue(any("unavailable" in line for line in lines))
        self.assertFalse(any("tweet" in line.lower() and "retrieved" in line.lower()
                             for line in lines))

    def test_github_pagination_stops_at_short_page(self):
        calls = []

        def fake(url):
            calls.append(url)
            return [{"id": str(len(calls))}] if len(calls) == 1 else []

        with patch.object(collector, "get_json", side_effect=fake):
            rows = collector.paged_json("https://api.github.com/example", pages=50)
        self.assertEqual(rows, [{"id": "1"}])
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
