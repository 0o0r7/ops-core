import unittest

from flopops.humanize import jitter_seconds


class HumanizeTests(unittest.TestCase):
    def test_jitter_uses_inclusive_bounds(self):
        self.assertEqual(jitter_seconds(12, 34, randbelow=lambda low, high: low), 12)
        self.assertEqual(jitter_seconds(12, 34, randbelow=lambda low, high: high), 34)

    def test_invalid_bounds_fail_closed(self):
        for bounds in ((-1, 2), (3, 2), (0, 86_401)):
            with self.subTest(bounds=bounds), self.assertRaises(ValueError):
                jitter_seconds(*bounds)


if __name__ == "__main__":
    unittest.main()
