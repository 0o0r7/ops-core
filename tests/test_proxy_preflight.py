import unittest
from unittest.mock import patch

from flopops.proxy_preflight import check_limits, select_fixed_node
from flopops.http_helper import HTTPResponse


class ProxyPreflightTests(unittest.TestCase):
    def test_first_route_is_fixed_even_when_it_is_insecure(self):
        subscription = (
            "trojan://secret@first.example:443?allowInsecure=1\n"
            "trojan://secret@second.example:443"
        )
        with self.assertRaisesRegex(ValueError, "node_tls_insecure"):
            select_fixed_node(subscription)

    def test_checks_faucet_through_explicit_proxy_without_claim(self):
        with patch("flopops.proxy_preflight.request", return_value=HTTPResponse(
                200, {}, b'{"faucet":{"status":"open"}}')) as sent:
            self.assertEqual(check_limits("http://127.0.0.1:18080"), "open")
        self.assertEqual(sent.call_args.args, ("https://faucet.flop.network/limits",))
        self.assertEqual(sent.call_args.kwargs["proxy_url"], "http://127.0.0.1:18080")


if __name__ == "__main__":
    unittest.main()
