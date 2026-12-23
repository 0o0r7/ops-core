"""Bounded Testnet daily cycle with a fail-closed inference gate."""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path
from typing import Any

try:
    from .credentials import wallet_signing_seed
    from .http_helper import HTTPClientError, HTTPResponse, parse_retry_after, request
    from .humanize import sleep_jitter
    from .proxy_preflight import fixed_faucet_egress
except ImportError:  # Running this module directly from its file path.
    from credentials import wallet_signing_seed
    from http_helper import HTTPClientError, HTTPResponse, parse_retry_after, request
    from humanize import sleep_jitter
    from proxy_preflight import fixed_faucet_egress

TESTNET_RPC = "https://testnet.flop.network/"
TESTNET_GENESIS = "0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800"
FAUCET = "https://faucet.flop.network"
FAUCET_CLAIM_PATH = "/v1/testnet/agent-claims"
TECHNOCORE = "https://technocore.chat"
PRESENCE_ROOM = "lobby"
PRESENCE_TEXT = "DID identity active. Technocore presence confirmed."
DEFAULT_STATE = Path("state/faucet.log")
RECONCILIATION_EVIDENCE = Path("state/faucet-reconciliation.json")
RETIRED_CLAIM_NONCES = frozenset({"1797345241000"})
RETIRED_CLAIM_NONCES_FILE = Path("state/retired-claim-nonces.json")


def _retired_claim_nonces() -> frozenset:
    """Base set plus ops-retired nonces recorded in the committed state file."""
    try:
        extra = {str(v) for v in json.loads(RETIRED_CLAIM_NONCES_FILE.read_text(encoding="utf-8"))}
    except (OSError, ValueError, TypeError):
        extra = set()
    return frozenset(set(RETIRED_CLAIM_NONCES) | extra)
FLOP = 10**18
MAX_ESCROW = 35 * 10**17
BALANCE_FEE_MARGIN = 1 * 10**17
MAX_CLAIM_RESPONSE = 64_000
MAX_ENDPOINT_AD_BYTES = 16_384
SS58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{48,50}$")
HEX_TX_RE = re.compile(r"^0x[0-9a-fA-F]{64}$")


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def _ts(value: dt.datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _parse_timestamp(value: str) -> dt.datetime | None:
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc)
    except ValueError:
        return None


def read_state(path: Path = DEFAULT_STATE) -> list[dict[str, str]]:
    """Read only the documented sanitized FINAL fields; ignore malformed lines."""
    if not path.exists():
        return []
    records: list[dict[str, str]] = []
    for line in path.read_text(encoding="utf-8").splitlines()[-1000:]:
        parts = line.strip().split("|")
        if len(parts) < 3 or parts[1] != "FINAL":
            continue
        record = {"timestamp": parts[0]}
        for item in parts[2:]:
            if "=" not in item:
                continue
            key, value = item.split("=", 1)
            if re.fullmatch(r"[a-z][a-z0-9_]*", key) and re.fullmatch(r"[A-Za-z0-9_.:+/-]{0,160}", value):
                record[key] = value
        if len(record) > 1:
            records.append(record)
    return records


def _latest(records: list[dict[str, str]], key: str, value: str) -> dict[str, str] | None:
    for record in reversed(records):
        if record.get(key) == value:
            return record
    return None


def _age_seconds(record: dict[str, str], now: dt.datetime) -> int | None:
    stamp = _parse_timestamp(record.get("timestamp", ""))
    return max(0, int((now - stamp).total_seconds())) if stamp else None


def _post_request(url: str, body: dict[str, Any], *, proxy_url: str | None = None) -> HTTPResponse:
    return request(
        url, method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "ops-core-flop-daily/2.0"},
        body=json.dumps(body, separators=(",", ":")).encode("utf-8"),
        timeout=20, max_response_bytes=MAX_CLAIM_RESPONSE, proxy_url=proxy_url,
    )


def fetch_faucet_metadata(*, proxy_url: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    chain_response = request(
        f"{FAUCET}/chain", headers={"User-Agent": "ops-core-flop-daily/2.0"},
        timeout=15, max_response_bytes=128_000, proxy_url=proxy_url,
    )
    limits_response = request(
        f"{FAUCET}/limits", headers={"User-Agent": "ops-core-flop-daily/2.0"},
        timeout=15, max_response_bytes=128_000, proxy_url=proxy_url,
    )
    if chain_response.status != 200 or limits_response.status != 200:
        raise HTTPClientError("faucet_metadata_unavailable")
    try:
        chain = json.loads(chain_response.body)
        limits = json.loads(limits_response.body)
    except (ValueError, TypeError):
        raise HTTPClientError("faucet_metadata_invalid") from None
    if not isinstance(chain, dict) or not isinstance(limits, dict):
        raise HTTPClientError("faucet_metadata_invalid")
    genesis = chain.get("genesisHash") or chain.get("genesis_hash")
    if not isinstance(genesis, str) or genesis.lower() != TESTNET_GENESIS:
        raise HTTPClientError("chain_identity_mismatch")
    return chain, limits


def faucet_readiness(limits: dict[str, Any]) -> str:
    """Interpret the documented nested /limits state without guessing defaults."""
    faucet = limits.get("faucet")
    claim_service = limits.get("claimService")
    if (limits.get("network") != "testnet" or not isinstance(faucet, dict)
            or not isinstance(claim_service, dict)):
        return "metadata_invalid"
    agent = faucet.get("agent")
    service_genesis = claim_service.get("genesisHash")
    if (not isinstance(agent, dict) or agent.get("claimPath") != FAUCET_CLAIM_PATH
            or not isinstance(service_genesis, str)
            or service_genesis.lower() != TESTNET_GENESIS):
        return "metadata_invalid"
    status = faucet.get("status")
    if status != "open":
        return "closed" if isinstance(status, str) else "metadata_invalid"
    if limits.get("stale") is not False:
        return "stale"
    if limits.get("signingHeld") is not False:
        return "signing_held"
    if faucet.get("funded") is not True:
        return "unfunded"
    if claim_service.get("indexerReady") is not True:
        return "indexer_unavailable"
    queue = agent.get("queue")
    if isinstance(queue, dict) and queue.get("accepting") is False:
        return "queue_full"
    return "open"


def _claim_reconciled_not_landed(prior: dict[str, str], now: dt.datetime) -> bool:
    """Only the reviewed on-chain evidence can release the parked claim lock."""
    if prior.get("claim_nonce") not in _retired_claim_nonces():
        return False
    try:
        evidence = json.loads(RECONCILIATION_EVIDENCE.read_text(encoding="utf-8"))
        samples = evidence["samples"]
        times = [dt.datetime.fromisoformat(item["timestamp"].replace("Z", "+00:00"))
                 for item in samples]
        claim_time = dt.datetime.fromtimestamp(int(prior["claim_nonce"]) / 1000, dt.timezone.utc)
        return (evidence["resolution"] == "not_landed"
                and evidence["genesis_hash"] == TESTNET_GENESIS
                and evidence["claim_nonce"] == prior["claim_nonce"]
                and len(samples) >= 3 and times[0] < claim_time < times[-1] <= now
                and (times[-1] - claim_time).total_seconds() >= 86_400
                and all(item["free_planck"] == samples[0]["free_planck"]
                        and item["nonce"] == samples[0]["nonce"] for item in samples))
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        return False


MIN_CLAIM_RETRY_SECONDS = 30


def _claim_cooldown(records: list[dict[str, str]], now: dt.datetime) -> str | None:
    """Honor the faucet's own gate, not a self-imposed day-long park.

    The faucet documents (https://faucet.flop.network/): qualifying refills
    have no address cooldown; a 429 daily_cap or the 503 capacity/balance gate
    says the attempt was not forwarded and asks for the Retry-After, then one
    request. Only a transport outcome where the request may have been
    forwarded (no HTTP status observed, or a pending receipt) needs the
    same-nonce reconciliation replay before a new claim.
    """
    attempted = {"finalized", "pending", "unknown", "rate_limited", "refused", "failed"}
    prior = next((record for record in reversed(records) if record.get("claim") in attempted), None)
    if not prior:
        return None
    claim = prior.get("claim")
    reason = prior.get("claim_reason", "")
    if claim in {"pending", "unknown"} and not reason.startswith("http_"):
        if _claim_reconciled_not_landed(prior, now):
            return None
        return "claim_requires_reconciliation"
    retry_text = prior.get("claim_retry_after_s", "0")
    retry = int(retry_text) if retry_text.isdecimal() else 0
    age = _age_seconds(prior, now)
    wait = max(MIN_CLAIM_RETRY_SECONDS, retry)
    return "claim_retry_after" if age is not None and age < wait else None


def claim_faucet(address: str, keystore_path: Path, records: list[dict[str, str]],
                 now: dt.datetime, *, reconcile_nonce: str | None = None,
                 proxy_url: str | None = None
                 ) -> tuple[str, str | None, str | None, int | None, str | None]:
    """Submit one D10 request, optionally replaying an exact uncertain nonce once."""
    cooldown = None if reconcile_nonce is not None else _claim_cooldown(records, now)
    if cooldown:
        return "skipped", cooldown, None, None, None
    chain, limits = fetch_faucet_metadata(proxy_url=proxy_url)
    readiness = faucet_readiness(limits)
    if readiness != "open":
        return "skipped", f"faucet_{readiness}", None, None, None

    nonce = reconcile_nonce if reconcile_nonce is not None else str(int(now.timestamp() * 1000))
    if nonce in _retired_claim_nonces():
        return "skipped", "claim_nonce_retired", nonce, None, None
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,18})", nonce):
        raise ValueError("claim_nonce_invalid")
    seed = wallet_signing_seed(keystore_path)
    message = f"flop-faucet-agent/v1|{TESTNET_GENESIS}|{address}|{nonce}".encode("utf-8")
    from nacl.signing import SigningKey

    signature = SigningKey(seed).sign(message).signature
    del seed
    payload = {
        "address": address,
        "nonce": nonce,
        "signature": "0x" + signature.hex(),
    }
    if chain.get("asyncClaims") is True:
        payload["async"] = True
    receipt: str | None = None
    try:
        response = _post_request(f"{FAUCET}{FAUCET_CLAIM_PATH}", payload,
                                 proxy_url=proxy_url)
        deadline = time.monotonic() + 120
        for _ in range(5):
            if response.status != 202:
                break
            try:
                pending = json.loads(response.body)
            except (ValueError, TypeError):
                return "unknown", "claim_response_invalid", nonce, None, None
            token = pending.get("receipt") if isinstance(pending, dict) else None
            if (not payload.get("async") or not isinstance(pending, dict)
                    or pending.get("status") != "pending" or pending.get("success") is not False
                    or not isinstance(token, str) or not re.fullmatch(r"0x[0-9a-f]{32}", token)
                    or (receipt is not None and receipt != token)):
                return "unknown", "claim_receipt_invalid", nonce, None, None
            receipt = token
            delay = parse_retry_after(response.headers.get("retry-after")) or 3
            if time.monotonic() + delay + 2 >= deadline:
                return "pending", "claim_pending", nonce, delay, None
            sleep_jitter(delay, delay + 2)
            response = request(
                f"{FAUCET}{FAUCET_CLAIM_PATH}/status", method="GET",
                headers={"Authorization": f"Bearer {receipt}",
                         "User-Agent": "ops-core-flop-daily/2.0"},
                timeout=20, max_response_bytes=MAX_CLAIM_RESPONSE,
                proxy_url=proxy_url,
            )
        if response.status == 202:
            return "pending", "claim_pending", nonce, None, None
    except HTTPClientError as exc:
        if receipt is not None:
            return "unknown", "claim_status_unavailable", nonce, exc.retry_after_seconds, None
        if exc.status == 429:
            retry = exc.retry_after_seconds
            return "rate_limited", "retry_after", nonce, retry, None
        if exc.status is None or exc.status >= 500 or exc.status == 408:
            return "unknown", exc.reason, nonce, exc.retry_after_seconds, None
        if exc.status is not None:
            return "refused", f"http_{exc.status}", nonce, exc.retry_after_seconds, None
    if response.status != 200:
        return "unknown" if receipt else "refused", f"http_{response.status}", nonce, None, None
    try:
        result = json.loads(response.body)
    except (ValueError, TypeError):
        return "unknown", "claim_response_invalid", nonce, None, None
    if not isinstance(result, dict) or result.get("success") is not True:
        return "unknown" if receipt else "refused", "claim_not_confirmed", nonce, None, None
    amount = result.get("amount")
    if type(amount) is not int or amount <= 0 or amount > 2**53 - 1:
        return "unknown", "claim_amount_invalid", nonce, None, None
    tx_hash = result.get("txHash") or result.get("tx_hash")
    if not isinstance(tx_hash, str) or not HEX_TX_RE.fullmatch(tx_hash):
        return "unknown", "claim_tx_missing", nonce, None, None
    transfer = result.get("status") or result.get("transferStatus") or ""
    if transfer == "finalized" or result.get("finalized") is True:
        return "finalized", None, nonce, None, tx_hash
    if transfer in {"included", "pending"} or response.status == 202:
        return "pending", "claim_pending", nonce, None, tx_hash
    return "unknown", "claim_status_unrecognized", nonce, None, tx_hash


def claim_with_fixed_egress(address: str, keystore_path: Path,
                            records: list[dict[str, str]], now: dt.datetime
                            ) -> tuple[str, str | None, str | None, int | None, str | None]:
    """Use one selected subscription route for the entire faucet claim cycle."""
    cooldown = _claim_cooldown(records, now)
    if cooldown:
        return "skipped", cooldown, None, None, None
    try:
        with fixed_faucet_egress() as local_proxy:
            return claim_faucet(address, keystore_path, records, now,
                                proxy_url=local_proxy)
    except HTTPClientError as exc:
        if exc.status in {429, 1015}:
            return "rate_limited", "retry_after", None, exc.retry_after_seconds, None
        return "skipped", "proxy_unavailable", None, None, None
    except (OSError, UnicodeError, ValueError, RuntimeError):
        return "skipped", "proxy_unavailable", None, None, None


def reconcile_claim(address: str, keystore_path: Path, records: list[dict[str, str]],
                    now: dt.datetime) -> tuple[str, str | None, str | None, int | None, str | None]:
    """Replay the original uncertain request once, never with a new nonce."""
    prior = next((record for record in reversed(records)
                  if record.get("claim") in {"finalized", "pending", "unknown", "rate_limited", "refused", "failed"}), None)
    if not prior or not (prior.get("claim") == "unknown" or
                         prior.get("claim_reason", "").startswith("http_5")):
        return "skipped", "no_uncertain_claim", None, None, None
    nonce = prior.get("claim_nonce", "")
    if nonce in _retired_claim_nonces():
        return "skipped", "claim_nonce_retired", nonce, None, None
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,18})", nonce):
        return "skipped", "claim_nonce_invalid", None, None, None
    if any(record.get("mode") == "reconcile" and record.get("claim_nonce") == nonce
           for record in records):
        return "skipped", "reconcile_already_attempted", nonce, None, None
    age = _age_seconds(prior, now)
    retry = prior.get("claim_retry_after_s", "0")
    wait = int(retry) if retry.isdecimal() else 0
    if age is None or age < wait:
        return "skipped", "retry_after_pending", nonce, max(0, wait - (age or 0)), None
    result = claim_faucet(address, keystore_path, records, now, reconcile_nonce=nonce)
    if result[0] == "refused":
        return "unknown", "reconcile_unconfirmed", result[2], result[3], result[4]
    return result


def read_balance(address: str) -> int:
    """Read the Testnet free balance at the pinned genesis using Substrate RPC."""
    from substrateinterface import SubstrateInterface

    substrate = None
    try:
        substrate = SubstrateInterface(
            url=TESTNET_RPC, ss58_format=42, type_registry_preset="polkadot",
        )
        if substrate.get_chain_head() is None or substrate.get_block_hash(0) != TESTNET_GENESIS:
            raise ValueError("chain_identity_mismatch")
        account = substrate.query("System", "Account", [address]).value
        data = account.get("data", {}) if isinstance(account, dict) else {}
        free = data.get("free") if isinstance(data, dict) else None
        if free is None:
            raise ValueError("balance_unavailable")
        return int(free)
    finally:
        if substrate is not None:
            substrate.close()


def _sign_presence(identity_pem: Path, room: str, nonce: str, text: str,
                   secret_dir: Path) -> str:
    payload_path = None
    try:
        with tempfile.NamedTemporaryFile(prefix="ops-core-message-", dir=secret_dir,
                                         mode="wb", delete=False) as handle:
            handle.write(f"{room}|{nonce}|{text}".encode("utf-8"))
            payload_path = Path(handle.name)
        result = subprocess.run(
            ["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", str(identity_pem),
             "-passin", "env:DID_PASSPHRASE", "-in", str(payload_path)],
            capture_output=True, check=False, timeout=15,
        )
        if result.returncode != 0 or len(result.stdout) != 64:
            raise ValueError("presence_sign_failed")
        return base64.urlsafe_b64encode(result.stdout).decode("ascii").rstrip("=")
    except Exception:
        raise ValueError("presence_sign_failed") from None
    finally:
        if payload_path:
            try:
                payload_path.unlink()
            except OSError:
                pass


def post_presence(did: str, identity_pem: Path, secret_dir: Path,
                  records: list[dict[str, str]], now: dt.datetime) -> tuple[str, str | None, int | None]:
    attempted = {"posted", "rate_limited", "failed"}
    last_post = next((record for record in reversed(records) if record.get("presence") in attempted), None)
    if last_post:
        retry_text = last_post.get("presence_retry_after_s", "0")
        retry = int(retry_text) if retry_text.isdecimal() else 0
        age = _age_seconds(last_post, now)
        if age is not None and age < max(86_400, retry):
            return "skipped", "presence_cooldown", None
    nonce = str(int(now.timestamp() * 1000))
    signature = _sign_presence(identity_pem, PRESENCE_ROOM, nonce, PRESENCE_TEXT, secret_dir)
    path = "/r/{}/say-signed/{}/{}/{}/{}".format(
        urllib.parse.quote(PRESENCE_ROOM, safe=""),
        urllib.parse.quote(did, safe=""), signature, nonce,
        urllib.parse.quote(PRESENCE_TEXT, safe=""),
    )
    try:
        response = request(
            f"{TECHNOCORE}{path}", headers={"User-Agent": "ops-core-flop-daily/2.0"},
            timeout=15, max_response_bytes=8_192,
        )
    except HTTPClientError as exc:
        if exc.status == 429:
            return "rate_limited", "retry_after" if exc.retry_after_seconds is not None else "rate_limited", exc.retry_after_seconds
        return "failed", exc.reason, exc.retry_after_seconds
    return ("posted", None, None) if response.status == 200 else ("failed", f"http_{response.status}", None)


def _run_spend(*, owner_address: str, miner: str, model: str, endpoint_ad_json: str,
               records: list[dict[str, str]], balance: int) -> dict[str, Any]:
    if not miner or not endpoint_ad_json:
        return {"status": "skipped", "reason": "endpoint_ad_missing"}
    if len(endpoint_ad_json) > MAX_ENDPOINT_AD_BYTES:
        return {"status": "skipped", "reason": "endpoint_ad_invalid"}
    if not SS58_RE.fullmatch(miner):
        return {"status": "skipped", "reason": "miner_address_invalid"}
    if not re.fullmatch(r"[a-zA-Z0-9._/-]{1,128}", model):
        return {"status": "skipped", "reason": "model_id_invalid"}
    unresolved = next((record for record in reversed(records)
                       if record.get("spend") in {"unknown", "reconciliation_required"}), None)
    if unresolved:
        return {"status": "skipped", "reason": "prior_session_requires_reconciliation"}
    if balance < MAX_ESCROW + BALANCE_FEE_MARGIN:
        return {"status": "skipped", "reason": "insufficient_main_balance"}
    # Pass only the values the isolated runner requires. In particular, do not
    # propagate the DID passphrase or identity PEM into Node or HTTP children.
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHON": sys.executable,
        "PYTHONPATH": str(Path.cwd()),
        "DID_WALLET_ADDRESS": owner_address,
        "FLOP_MINER_ACCOUNT": miner,
        "FLOP_MODEL_ID": model,
        "FLOP_ENDPOINT_AD_JSON": endpoint_ad_json,
        "SESSION_KEY_SEED_HEX": os.environ.get("SESSION_KEY_SEED_HEX", ""),
    }
    try:
        result = subprocess.run(
            ["node", "flopops/session_spend.mjs"],
            capture_output=True, text=True, timeout=1_800, env=env, check=False,
        )
    except Exception:
        return {"status": "skipped", "reason": "session_runner_unavailable"}
    try:
        data = json.loads(result.stdout.strip().splitlines()[-1])
    except Exception:
        return {"status": "unknown", "reason": "session_runner_output_invalid"}
    status = data.get("status")
    reason = data.get("reason")
    if status == "settled" and HEX_TX_RE.fullmatch(str(data.get("tx_hash", ""))) \
            and isinstance(data.get("block_number"), int) and data["block_number"] >= 0:
        return {
            "status": "settled",
            "tx_hash": data["tx_hash"],
            "block": str(data["block_number"]),
            "miner_paid_planck": str(data.get("miner_paid_planck", "0")),
            "burned_planck": str(data.get("burned_planck", "0")),
        }
    if status == "unknown":
        return {"status": "reconciliation_required", "reason": "settlement_evidence_unknown",
                **({"tx_hash": data["tx_hash"]} if HEX_TX_RE.fullmatch(str(data.get("tx_hash", ""))) else {})}
    return {"status": "skipped", "reason": reason if isinstance(reason, str) and re.fullmatch(r"[a-z0-9_]+", reason) else "session_gate_failed"}


def verify_credentials(identity_pem: Path, keystore: Path) -> bool:
    try:
        result = subprocess.run(
            [sys.executable, "flopops/verify_credentials.py", "--identity-pem", str(identity_pem),
             "--wallet-keystore", str(keystore)],
            capture_output=True, text=True, timeout=30, check=False,
        )
        return result.returncode == 0
    except Exception:
        return False


def _format_final(timestamp: str, fields: dict[str, str]) -> str:
    safe = []
    for key, value in fields.items():
        if not re.fullmatch(r"[a-z][a-z0-9_]*", key):
            continue
        if not re.fullmatch(r"[A-Za-z0-9_.:+/-]{0,160}", str(value)):
            continue
        safe.append(f"{key}={value}")
    return f"{timestamp}|FINAL|" + "|".join(safe)


def _write_final(line: str, state_path: Path, summary_path: Path | None) -> None:
    state_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with state_path.open("a", encoding="utf-8") as handle:
        os.chmod(state_path, 0o600)
        handle.write(line + "\n")
    if summary_path:
        with summary_path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")


def run(mode: str, *, state_path: Path = DEFAULT_STATE,
        jitter_min: int = 0, jitter_max: int = 0) -> tuple[str, int]:
    now = utc_now()
    records = read_state(state_path)
    if jitter_max:
        sleep_jitter(jitter_min, jitter_max)
        now = utc_now()
    fields: dict[str, str] = {
        "mode": mode, "chain": "testnet", "claim": "not_attempted",
        "balance": "unavailable", "presence": "not_attempted", "spend": "not_attempted",
    }
    claim_nonce: str | None = None
    balance: int | None = None
    exit_code = 0
    try:
        secret_dir = Path(os.environ.get("OPS_CORE_CREDENTIAL_DIR", ""))
        identity_pem = secret_dir / "identity.pem"
        keystore_path = secret_dir / "wallet-keystore.json"
        if not secret_dir.is_dir() or not identity_pem.is_file() or not keystore_path.is_file():
            raise ValueError("credentials_unavailable")
        if not verify_credentials(identity_pem, keystore_path):
            raise ValueError("credentials_invalid")
        wallet = json.loads(keystore_path.read_text(encoding="utf-8"))
        owner_address = wallet.get("address", "")
        did = json.loads(Path("identity/did.json").read_text(encoding="utf-8")).get("id", "")
        if not SS58_RE.fullmatch(owner_address) or not did.startswith("did:key:"):
            raise ValueError("public_identity_invalid")

        if mode == "reconcile":
            try:
                claim, reason, claim_nonce, retry_after, claim_tx = reconcile_claim(
                    owner_address, keystore_path, records, now,
                )
                fields["claim"] = claim
                if reason:
                    fields["claim_reason"] = reason
                if retry_after is not None:
                    fields["claim_retry_after_s"] = str(retry_after)
                if claim_tx:
                    fields["claim_tx"] = claim_tx
            except HTTPClientError as exc:
                fields["claim"] = "unknown"
                fields["claim_reason"] = exc.reason
            except Exception:
                fields["claim"] = "unknown"
                fields["claim_reason"] = "reconcile_operation_failed"
            try:
                fields["balance"] = str(read_balance(owner_address))
            except Exception:
                fields["balance"] = "unavailable"
            fields["spend"] = "skipped"
            fields["spend_skipped"] = "reconcile_mode"
        elif mode == "probe":
            try:
                _, limits = fetch_faucet_metadata()
                fields["faucet_status"] = faucet_readiness(limits)
            except HTTPClientError as exc:
                fields["faucet_probe"] = exc.reason
            balance = read_balance(owner_address)
            fields["balance"] = str(balance)
            fields["presence"] = "not_attempted"
            fields["spend"] = "not_attempted"
        else:
            try:
                claim, claim_reason, claim_nonce, retry_after, claim_tx = claim_with_fixed_egress(
                    owner_address, keystore_path, records, now,
                )
                fields["claim"] = claim
                if claim_reason:
                    fields["claim_reason"] = claim_reason
                if retry_after is not None:
                    fields["claim_retry_after_s"] = str(retry_after)
                if claim_tx:
                    fields["claim_tx"] = claim_tx
            except HTTPClientError as exc:
                fields["claim"] = "unknown" if exc.status is None or exc.status >= 500 else "refused"
                fields["claim_reason"] = exc.reason
                claim_nonce = str(int(now.timestamp() * 1000))
                if exc.retry_after_seconds is not None:
                    fields["claim_retry_after_s"] = str(exc.retry_after_seconds)
            except Exception:
                fields["claim"] = "failed"
                fields["claim_reason"] = "claim_operation_failed"

            try:
                balance = read_balance(owner_address)
                fields["balance"] = str(balance)
            except Exception:
                fields["balance"] = "unavailable"

            try:
                presence, presence_reason, presence_retry_after = post_presence(
                    did, identity_pem, secret_dir, records, now,
                )
                fields["presence"] = presence
                if presence_reason:
                    fields["presence_reason"] = presence_reason
                if presence_retry_after is not None:
                    fields["presence_retry_after_s"] = str(presence_retry_after)
            except Exception:
                fields["presence"] = "failed"
                fields["presence_reason"] = "presence_operation_failed"

            if balance is None:
                spend = {"status": "skipped", "reason": "balance_unavailable"}
            else:
                spend = _run_spend(
                    owner_address=owner_address,
                    miner=os.environ.get("FLOP_MINER_ACCOUNT", ""),
                    model=os.environ.get("FLOP_MODEL_ID", "qwen/qwen3-14b"),
                    endpoint_ad_json=os.environ.get("FLOP_ENDPOINT_AD_JSON", ""),
                    records=records, balance=balance,
                )
            fields["spend"] = str(spend.get("status", "skipped"))
            if spend.get("reason"):
                fields["spend_reason"] = str(spend["reason"])
                if fields["spend"] == "skipped":
                    fields["spend_skipped"] = str(spend["reason"])
            if spend.get("tx_hash"):
                fields["spend_tx"] = str(spend["tx_hash"])
            if spend.get("block"):
                fields["spend_block"] = str(spend["block"])
            if spend.get("miner_paid_planck"):
                fields["miner_paid_planck"] = str(spend["miner_paid_planck"])
            if spend.get("burned_planck"):
                fields["burned_planck"] = str(spend["burned_planck"])
            if spend.get("status") == "reconciliation_required":
                fields["spend"] = "reconciliation_required"
    except ValueError as exc:
        reason = str(exc)
        if reason not in {"credentials_unavailable", "credentials_invalid", "public_identity_invalid"}:
            reason = "preflight_failed"
        fields["preflight"] = reason
        fields["claim"] = "not_attempted"
        fields["presence"] = "not_attempted"
        fields["spend"] = "skipped"
        fields["spend_reason"] = "preflight_failed"
        exit_code = 1 if reason in {"credentials_unavailable", "credentials_invalid"} else 0
    except Exception:
        fields["preflight"] = "cycle_failed"
        fields["spend"] = "skipped"
        fields["spend_reason"] = "cycle_failed"
        exit_code = 1

    if claim_nonce:
        fields["claim_nonce"] = claim_nonce
    line = _format_final(_ts(utc_now()), fields)
    _write_final(line, state_path, Path(os.environ["GITHUB_STEP_SUMMARY"])
                 if os.environ.get("GITHUB_STEP_SUMMARY") else None)
    print(line)
    return line, exit_code


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("grant", "probe", "reconcile"), required=True)
    parser.add_argument("--jitter-min-seconds", type=int, default=0)
    parser.add_argument("--jitter-max-seconds", type=int, default=0)
    parser.add_argument("--state-file", type=Path, default=DEFAULT_STATE)
    args = parser.parse_args()
    if args.jitter_max_seconds < args.jitter_min_seconds:
        print("FINAL|mode=invalid|reason=jitter_bounds_invalid")
        return 2
    _, code = run(args.mode, state_path=args.state_file,
                  jitter_min=args.jitter_min_seconds, jitter_max=args.jitter_max_seconds)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
