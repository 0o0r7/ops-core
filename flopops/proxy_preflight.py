"""Read-only check of one fixed subscription egress for the Testnet faucet.

The first parsed node is selected before any faucet request. A failed node or
quota response ends the run; there is no fallback or IP rotation. No node,
subscription URL, response body, or proxy credential is printed.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import tempfile

from flopops.http_helper import HTTPClientError, request
from flopops.singbox import SingBox, proxy_url
from flopops.subparse import parse_subscription

FAUCET_LIMITS_URL = "https://faucet.flop.network/limits"


def select_fixed_node(subscription: str) -> dict:
    """Select one route before the claim window; never select a replacement."""
    nodes = parse_subscription(subscription)
    if not nodes:
        raise ValueError("subscription_empty")
    node = nodes[0]
    if not isinstance(node, dict):
        raise ValueError("node_invalid")
    host, port = node.get("server"), node.get("port")
    if (not isinstance(host, str) or not host or not isinstance(port, int)
            or not 1 <= port <= 65535):
        raise ValueError("node_invalid")
    tls = node.get("tls")
    if isinstance(tls, dict) and tls.get("insecure") is True:
        raise ValueError("node_tls_insecure")
    if node.get("proto") in {"vless", "vmess", "trojan", "hysteria2"}:
        if not isinstance(tls, dict) or tls.get("enabled") is not True:
            raise ValueError("node_tls_required")
    return node


def check_limits(proxy: str) -> str:
    response = request(FAUCET_LIMITS_URL, timeout=20,
                       max_response_bytes=131_072, proxy_url=proxy)
    try:
        body = json.loads(response.body)
        faucet = body["faucet"]
        status = faucet["status"]
        if status not in {"open", "closed", "paused"}:
            raise ValueError
        return status
    except (ValueError, TypeError, KeyError):
        raise ValueError("limits_invalid") from None


@contextmanager
def fixed_faucet_egress():
    """Create one local proxy for one claim cycle; never replace the node."""
    source = os.environ.get("PROXY_SUB_URL", "")
    binary = os.environ.get("OPS_CORE_SINGBOX_BINARY", "")
    if not source or not binary or not Path(binary).is_file():
        raise ValueError("proxy_unavailable")
    response = request(source, timeout=20, max_response_bytes=2_097_152)
    node = select_fixed_node(response.body.decode("utf-8"))
    with tempfile.TemporaryDirectory(prefix="ops-core-egress-",
                                     dir=os.environ.get("RUNNER_TEMP") or None) as workdir:
        box = SingBox(binary, node, workdir=workdir)
        try:
            box.start()
            yield proxy_url()
        finally:
            box.stop()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", required=True)
    parser.add_argument("--workdir", required=True)
    args = parser.parse_args()
    source = os.environ.get("PROXY_SUB_URL", "")
    if not source:
        print("FINAL|proxy_preflight=failed|reason=subscription_missing|claim=not_attempted")
        return 1
    box = None
    try:
        response = request(source, timeout=20, max_response_bytes=2_097_152)
        node = select_fixed_node(response.body.decode("utf-8"))
        workdir = Path(args.workdir)
        workdir.mkdir(mode=0o700, parents=True, exist_ok=True)
        box = SingBox(args.binary, node, workdir=str(workdir))
        box.start()
        status = check_limits(proxy_url())
        print(f"FINAL|proxy_preflight=passed|faucet={status}|claim=not_attempted")
        return 0
    except HTTPClientError as exc:
        print(f"FINAL|proxy_preflight=failed|reason={exc.reason}|claim=not_attempted")
        return 1
    except (OSError, UnicodeError, ValueError, RuntimeError):
        print("FINAL|proxy_preflight=failed|reason=configuration_or_network|claim=not_attempted")
        return 1
    finally:
        if box is not None:
            box.stop()


if __name__ == "__main__":
    raise SystemExit(main())
