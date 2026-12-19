"""Bounded HTTP transport shared by FLOP ops modules.

The SDK may also receive the public challenge on an unsigned session probe.
Other HTTP errors expose status and Retry-After only. Error bodies are
never included in exceptions or logs. Requests are never automatically retried.
Substrate WebSocket RPC remains the responsibility of its pinned chain client.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import email.utils
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Mapping

DEFAULT_TIMEOUT_SECONDS = 20
MAX_TIMEOUT_SECONDS = 60
DEFAULT_MAX_RESPONSE_BYTES = 1_048_576
MAX_RESPONSE_BYTES = 2_097_152
MAX_REQUEST_BYTES = 1_048_576
RESPONSE_HEADERS = frozenset({"content-type", "retry-after", "date", "content-length"})


class HTTPClientError(Exception):
    """Sanitized transport error; never contains response body or URL."""

    def __init__(self, reason: str, *, status: int | None = None,
                 retry_after_seconds: int | None = None):
        super().__init__(reason)
        self.reason = reason
        self.status = status
        self.retry_after_seconds = retry_after_seconds


@dataclass(frozen=True)
class HTTPResponse:
    status: int
    headers: Mapping[str, str]
    body: bytes


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: N802
        return None


def parse_retry_after(value: str | None, *, now: dt.datetime | None = None) -> int | None:
    """Parse Retry-After as delay-seconds or HTTP-date, rounding up."""
    if not value:
        return None
    value = value.strip()
    if value.isdecimal():
        return int(value)
    try:
        retry_at = email.utils.parsedate_to_datetime(value)
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=dt.timezone.utc)
        current = now or dt.datetime.now(dt.timezone.utc)
        if current.tzinfo is None:
            current = current.replace(tzinfo=dt.timezone.utc)
        return max(0, int((retry_at - current).total_seconds() + 0.999999))
    except (TypeError, ValueError, OverflowError):
        return None


def _validate_url(url: str) -> None:
    try:
        parts = urllib.parse.urlsplit(url)
        _ = parts.port
    except ValueError as exc:
        raise HTTPClientError("invalid_url") from exc
    if (parts.scheme != "https" or not parts.hostname or parts.username is not None
            or parts.password is not None or parts.fragment):
        raise HTTPClientError("https_required")


def request(url: str, *, method: str = "GET", headers: Mapping[str, str] | None = None,
            body: bytes | None = None, timeout: int = DEFAULT_TIMEOUT_SECONDS,
            max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES,
            proxy_url: str | None = None, public_m49_proof: bool = False,
            session_probe: bool = False) -> HTTPResponse:
    """Make one HTTPS request with bounded I/O, no redirects and no retries."""
    _validate_url(url)
    if not isinstance(timeout, int) or not 1 <= timeout <= MAX_TIMEOUT_SECONDS:
        raise HTTPClientError("invalid_timeout")
    if not isinstance(max_response_bytes, int) or not 1 <= max_response_bytes <= MAX_RESPONSE_BYTES:
        raise HTTPClientError("invalid_response_limit")
    if body is not None and len(body) > MAX_REQUEST_BYTES:
        raise HTTPClientError("request_too_large")
    method = method.upper()
    if method not in {"GET", "POST", "PUT", "DELETE"}:
        raise HTTPClientError("method_not_allowed")
    req = urllib.request.Request(url, data=body, headers=dict(headers or {}), method=method)
    # Inherited proxy variables are disabled by default. An explicit local proxy is
    # permitted for one operator-selected route; callers control its scope.
    if proxy_url is not None:
        parts = urllib.parse.urlsplit(proxy_url)
        try:
            port = parts.port
        except ValueError:
            raise HTTPClientError("invalid_proxy") from None
        if (parts.scheme != "http" or parts.hostname != "127.0.0.1" or not port
                or parts.username or parts.password or parts.path or parts.query
                or parts.fragment):
            raise HTTPClientError("invalid_proxy")
    proxies = {"https": proxy_url} if proxy_url else {}
    if public_m49_proof:
        # Only the unsigned, public diagnostic can opt into the host HTTPS route.
        if (url != "https://m49.flopmesh.com/session/info-proof" or method != "POST"
                or proxy_url is not None or headers != {"content-type": "application/json"}
                or not re.fullmatch(rb'\{"challenge":"[0-9a-f]{64}","version":2\}', body or b"")):
            raise HTTPClientError("invalid_proof_request")
        route = urllib.request.getproxies().get("https")
        if route:
            proxies = {"https": route}
    opener = urllib.request.build_opener(urllib.request.ProxyHandler(proxies), _NoRedirect)
    try:
        with opener.open(req, timeout=timeout) as response:
            data = response.read(max_response_bytes + 1)
            if len(data) > max_response_bytes:
                raise HTTPClientError("response_too_large", status=response.status)
            safe_headers = {k.lower(): v for k, v in response.headers.items()
                            if k.lower() in RESPONSE_HEADERS}
            return HTTPResponse(response.status, safe_headers, data)
    except urllib.error.HTTPError as exc:
        # A 401 is the miner's challenge handshake, never a successful login.
        # Do not forward cookies, error bodies, or headers from signed requests.
        if (session_probe and exc.code == 401 and method == "GET" and not headers
                and body is None and urllib.parse.urlsplit(url).path == "/session/info"
                and "Retry-After" not in exc.headers):
            challenges = exc.headers.get_all("x-flop-session-challenge", [])
            if len(challenges) == 1 and re.fullmatch(r"[a-fA-F0-9]{64}", challenges[0]):
                exc.close()
                return HTTPResponse(401, {"x-flop-session-challenge": challenges[0]}, b"")
        retry_after = parse_retry_after(exc.headers.get("Retry-After"))
        status = int(exc.code)
        exc.close()
        reason = "redirect_refused" if 300 <= status < 400 else f"http_status_{status}"
        raise HTTPClientError(reason, status=status,
                              retry_after_seconds=retry_after) from None
    except urllib.error.URLError as exc:
        reason = "timeout" if isinstance(exc.reason, TimeoutError) else "network_unavailable"
        raise HTTPClientError(reason) from None
    except TimeoutError:
        raise HTTPClientError("timeout") from None
    except OSError:
        raise HTTPClientError("network_unavailable") from None


def _stdio() -> int:
    """Private bridge used by the pinned Node SDK; emits a bounded JSON result."""
    try:
        raw = sys.stdin.buffer.read(MAX_REQUEST_BYTES + 32_768)
        if len(raw) > MAX_REQUEST_BYTES + 32_768:
            raise HTTPClientError("request_too_large")
        spec = json.loads(raw)
        body = base64.b64decode(spec["body_base64"], validate=True) if spec.get("body_base64") else None
        result = request(
            spec["url"], method=spec.get("method", "GET"), headers=spec.get("headers", {}),
            public_m49_proof=spec.get("public_m49_proof") is True,
            session_probe=True,
            body=body, timeout=spec.get("timeout_seconds", DEFAULT_TIMEOUT_SECONDS),
            max_response_bytes=spec.get("max_response_bytes", DEFAULT_MAX_RESPONSE_BYTES),
        )
        payload = {
            "status": result.status,
            "headers": dict(result.headers),
            "body_base64": base64.b64encode(result.body).decode("ascii"),
        }
        sys.stdout.write(json.dumps(payload, separators=(",", ":")))
        return 0
    except HTTPClientError as exc:
        sys.stdout.write(json.dumps({
            "status": exc.status,
            "headers": ({"retry-after": str(exc.retry_after_seconds)}
                        if exc.retry_after_seconds is not None else {}),
            "body_base64": "",
        }, separators=(",", ":")))
        return 0 if exc.status is not None else 1
    except Exception:
        sys.stdout.write('{"error":"invalid_request"}')
        return 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stdio", action="store_true")
    args = parser.parse_args()
    return _stdio() if args.stdio else 2


if __name__ == "__main__":
    raise SystemExit(main())
