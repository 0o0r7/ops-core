import datetime as dt
import unittest
from email.message import Message
from unittest.mock import patch
from urllib.error import HTTPError

from flopops.http_helper import HTTPClientError, _validate_url, parse_retry_after, request


class HTTPHelperTests(unittest.TestCase):
    @patch("flopops.http_helper.urllib.request.build_opener")
    def test_only_unsigned_session_probe_receives_one_valid_challenge(self, opener):
        challenge = "ab" * 32
        url = "https://example.com/session/info"
        def respond(values, retry=False):
            headers = Message()
            headers["Set-Cookie"] = "excluded"
            for value in values:
                headers["X-Flop-Session-Challenge"] = value
            if retry:
                headers["Retry-After"] = "20"
            opener.return_value.open.side_effect = HTTPError(url, 401, "", headers, None)

        respond([challenge])
        response = request(url, session_probe=True)
        self.assertEqual(response.status, 401)
        self.assertEqual(response.headers, {"x-flop-session-challenge": challenge})
        self.assertEqual(response.body, b"")
        for endpoint, options, values in (
            (url, {"session_probe": False}, [challenge]),
            (url, {"headers": {"x-flop-signature": "signed"}}, [challenge]),
            (url, {"method": "POST"}, [challenge]),
            (url + "-proof", {}, [challenge]),
            (url, {}, [challenge, challenge]),
            (url, {}, ["z" * 64]),
            (url, {}, []),
        ):
            respond(values)
            with self.assertRaises(HTTPClientError):
                request(endpoint, **{"session_probe": True, **options})
        respond([challenge], retry=True)
        with self.assertRaises(HTTPClientError) as error:
            request(url, session_probe=True)
        self.assertEqual(error.exception.retry_after_seconds, 20)

    def test_requires_https_without_embedded_credentials_or_fragment(self):
        for url in (
            "http://example.com", "https://user:pass@example.com", "https://example.com/#fragment",
        ):
            with self.subTest(url=url), self.assertRaises(HTTPClientError):
                _validate_url(url)
        _validate_url("https://example.com/path")

    def test_public_proof_route_is_scoped_to_the_unsigned_m49_challenge(self):
        endpoint = "https://m49.flopmesh.com/session/info-proof"
        content = {"content-type": "application/json"}
        challenge = b'{"challenge":"' + b"a" * 64 + b'","version":2}'
        for url, headers, body in (
            ("https://faucet.flop.network/v1/testnet/agent-claims", content, challenge),
            (endpoint, {"authorization": "disallowed"}, challenge),
            (endpoint, content, challenge[:-1] + b',"extra":true}'),
            (endpoint, content, challenge.replace(b"2}", b"1}")),
            (endpoint, content, challenge.replace(b"aa", b"a")),
            (endpoint, content, None),
        ):
            with self.subTest(url=url, body=body), self.assertRaises(HTTPClientError) as rejected:
                request(url, method="POST", headers=headers, body=body, public_m49_proof=True)
            self.assertEqual(rejected.exception.reason, "invalid_proof_request")

    def test_parses_retry_after_seconds_and_http_date(self):
        self.assertEqual(parse_retry_after("42"), 42)
        now = dt.datetime(2026, 12, 15, tzinfo=dt.timezone.utc)
        self.assertEqual(parse_retry_after("Tue, 15 Dec 2026 00:00:11 GMT", now=now), 11)
        self.assertIsNone(parse_retry_after("not-a-date", now=now))

    def test_explicit_proxy_must_be_local_and_credential_free(self):
        for proxy in ("https://127.0.0.1:8080", "http://user:pass@127.0.0.1:8080",
                      "http://example.com:8080", "http://127.0.0.1:8080/path"):
            with self.subTest(proxy=proxy), self.assertRaises(HTTPClientError) as error:
                request("https://faucet.flop.network/limits", proxy_url=proxy)
            self.assertEqual(error.exception.reason, "invalid_proxy")


if __name__ == "__main__":
    unittest.main()
