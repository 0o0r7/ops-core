import datetime as dt
import unittest

from flopops.http_helper import HTTPClientError, _validate_url, parse_retry_after


class HTTPHelperTests(unittest.TestCase):
    def test_requires_https_without_embedded_credentials_or_fragment(self):
        for url in (
            "http://example.com", "https://user:pass@example.com", "https://example.com/#fragment",
        ):
            with self.subTest(url=url), self.assertRaises(HTTPClientError):
                _validate_url(url)
        _validate_url("https://example.com/path")

    def test_parses_retry_after_seconds_and_http_date(self):
        self.assertEqual(parse_retry_after("42"), 42)
        now = dt.datetime(2026, 12, 15, tzinfo=dt.timezone.utc)
        self.assertEqual(parse_retry_after("Tue, 15 Dec 2026 00:00:11 GMT", now=now), 11)
        self.assertIsNone(parse_retry_after("not-a-date", now=now))


if __name__ == "__main__":
    unittest.main()
