"""Collect bounded public evidence; never update approved protocol claims."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit

try:
    from .http_helper import HTTPClientError, request
except ImportError:
    from http_helper import HTTPClientError, request

LOWER = "2026-09-01T00:00:00Z"
REPO = "flop-labs/network"
GH = f"https://api.github.com/repos/{REPO}"
WEB = f"https://github.com/{REPO}"
X = "https://api.x.com/2/tweets/search/all"
X_USER = "https://api.x.com/2/users/by/username/flop_labs"
X_USERS = "https://api.x.com/2/users"
PROFILE = "https://x.com/flop_labs"
DOCS = "https://docs.flop.network/docs/official-links"
UA = "ops-core-evidence/2.0 (+https://github.com/0o0r7/ops-core)"
QUERIES = {
    "outbound": "from:flop_labs",
    "inbound": "to:flop_labs",
    "mentions": "@flop_labs -from:flop_labs -to:flop_labs",
}
TIERS = {
    "official_x_api": ("PASS", "PARTIAL"),
    "hosted_x_mcp": ("PASS", "PARTIAL", "FAIL", "UNKNOWN"),
    "xurl_mcp": ("PASS", "PARTIAL", "FAIL", "UNKNOWN"),
    "x_reader": ("PASS", "PARTIAL", "FAIL", "UNKNOWN"),
    "x_post_reader": ("PASS", "PARTIAL", "FAIL", "UNKNOWN"),
}
TOPICS = {
    "release": r"\breleas\w*|\bupgrade\b",
    "faucet": r"\bfaucet\b|\brefill\b",
    "miner": r"\bminer\b|\bescrow\b",
    "api": r"\bapi\b|\bsdk\b|\brpc\b",
    "testnet": r"\btestnet\b|\bvoucher\b",
}


def timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if parsed.tzinfo else None
    except (ValueError, OverflowError):
        return None


def now_utc():
    return timestamp(dt.datetime.now(dt.timezone.utc).isoformat())


def numeric(value):
    value = str(value)
    return value if re.fullmatch(r"[1-9][0-9]{0,24}", value) else None


def labels(text):
    return [name for name, pattern in TOPICS.items() if re.search(pattern, str(text)[:8000], re.I)]


def evidence(source, status):
    if source not in TIERS or status not in TIERS[source]:
        raise ValueError("unsupported_evidence_label")
    tier = ("unofficial_mirror" if source == "x_post_reader" else
            "secondary" if source == "x_reader" else "first_party_retrieval")
    return {"retrieval_source": source, "evidence_status": status, "confidence": tier}


def fail_type(exc):
    if isinstance(exc, HTTPClientError):
        status = exc.status
        if status and 400 <= status <= 599:
            return {"failure": "http_error", "http_status": status,
                    "retry_after_seconds": exc.retry_after_seconds}
        return {"failure": exc.reason if exc.reason in {
            "redirect_refused", "network_unavailable", "timeout",
            "response_too_large", "request_budget", "rate_backoff",
        } else "transport_error"}
    return {"failure": "invalid_response"}


class Client:
    def __init__(self, token=None, *, seconds=220, limit=180):
        self.token = token
        self.deadline = time.monotonic() + seconds
        self.remaining = limit
        self.blocked = False

    def get(self, endpoint, params=None):
        host = urlsplit(endpoint).hostname
        if self.blocked:
            raise HTTPClientError("rate_backoff")
        if self.remaining < 1 or time.monotonic() >= self.deadline:
            raise HTTPClientError("request_budget")
        self.remaining -= 1
        headers = {"User-Agent": UA, "Accept": "application/json"}
        if self.token:
            if host not in {"api.github.com", "api.x.com"}:
                raise ValueError("unexpected_host")
            headers["Authorization"] = f"Bearer {self.token}"
        try:
            return request(endpoint + ("?" + urlencode(params) if params else ""),
                           headers=headers, timeout=8, max_response_bytes=2_097_152)
        except HTTPClientError as exc:
            if exc.status in {403, 429} or exc.retry_after_seconds is not None:
                self.blocked = True
            raise

    def records(self, endpoint, params):
        return json.loads(self.get(endpoint, params).body)


def github_pages(client, endpoint, params, *, pages=45, size=60):
    rows = []
    for page in range(1, pages + 1):
        try:
            batch = client.records(endpoint, {**params, "per_page": size, "page": page})
            if not isinstance(batch, list) or not all(isinstance(x, dict) for x in batch):
                raise ValueError("not_a_row_list")
        except (HTTPClientError, ValueError, TypeError) as exc:
            return rows, {"status": "partial" if rows else "unavailable", **fail_type(exc)}
        rows.extend(batch)
        if len(batch) < size:
            return rows, {"status": "complete"}
    return rows, {"status": "partial", "failure": "page_cap"}


def source_row(kind, obj, retrieved):
    """Build canonical links from validated identifiers, not payload URLs."""
    if kind == "commit":
        key = obj.get("sha")
        if not isinstance(key, str) or not re.fullmatch(r"[0-9a-f]{40}", key):
            return None
        commit = obj.get("commit") or {}
        date = (commit.get("committer") or {}).get("date")
        return dict(kind=kind, id=key, revision=key, source_url=f"{WEB}/commit/{key}",
                    created_at=timestamp(date), retrieved_at=retrieved,
                    topics=labels(commit.get("message")), role="repository_history")
    key = numeric(obj.get("id"))
    if not key:
        return None
    created = timestamp(obj.get("published_at") if kind == "release" else obj.get("created_at"))
    updated = timestamp(obj.get("updated_at")) or created
    number = numeric(obj.get("number"))
    owner = obj.get("author_association") in {"OWNER", "MEMBER", "COLLABORATOR"}
    role = "maintainer_associated" if owner else "community_or_unverified"
    if kind == "release":
        url = f"{WEB}/releases"  # prefer a verified per-release URL over raw tag input
        ref = obj.get("tag_name")
        if isinstance(ref, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9./_-]{0,79}", ref) and ".." not in ref:
            from urllib.parse import quote
            url = f"{WEB}/releases/tag/{quote(ref, safe='/')}"
        role = "repository_release"
    elif kind in {"issue", "pull_request"} and number:
        path = "issues" if kind == "issue" else "pull"
        url, key = f"{WEB}/{path}/{number}", number
    elif kind in {"issue_comment", "review_comment"}:
        field = "issue_url" if kind == "issue_comment" else "pull_request_url"
        part = "issues" if kind == "issue_comment" else "pulls"
        match = re.fullmatch(rf"{re.escape(GH)}/{part}/([1-9][0-9]*)", str(obj.get(field)))
        if not match:
            return None
        anchor = "issuecomment" if kind == "issue_comment" else "discussion_r"
        link_path = "issues" if kind == "issue_comment" else "pull"
        url = f"{WEB}/{link_path}/{match[1]}#{anchor}{key}"
        number = match[1]
    else:
        return None
    raw_revision = json.dumps([updated, obj.get("title"), obj.get("name"), obj.get("body"),
                               obj.get("state"), obj.get("tag_name")], ensure_ascii=True)
    revision = hashlib.sha256(raw_revision.encode()).hexdigest()
    return dict(kind=kind, id=key, number=number, revision=revision, source_url=url,
                created_at=created, updated_at=updated, retrieved_at=retrieved,
                topics=labels(obj.get("title") or obj.get("name") or obj.get("body")), role=role)


def collect_github(client, since, retrieved):
    feeds = {
        "releases": ("/releases", {}, 10),
        "commits": ("/commits", {"since": since}, 45),
        "issues_and_prs": ("/issues", {"state": "all", "since": since, "sort": "updated",
                                     "direction": "desc"}, 70),
        "issue_comments": ("/issues/comments", {"since": since, "sort": "updated", "direction": "desc"}, 70),
        "review_comments": ("/pulls/comments", {"since": since, "sort": "updated", "direction": "desc"}, 45),
    }
    kinds = {"releases": "release", "commits": "commit", "issue_comments": "issue_comment",
             "review_comments": "review_comment"}
    result, coverage = {}, {}
    for name, (suffix, params, page_cap) in feeds.items():
        endpoint = GH + suffix
        rows, status = github_pages(client, endpoint, params, pages=page_cap)
        dropped = 0
        for item in rows:
            kind = kinds.get(name) or ("pull_request" if "pull_request" in item else "issue")
            # Ignore unpublished releases; other rows require a usable event date.
            if kind == "release" and (item.get("draft") or not item.get("published_at")):
                continue
            record = source_row(kind, item, retrieved)
            if not record or not record["created_at"]:
                dropped += 1
                continue
            event = record.get("updated_at") if kind != "release" else record["created_at"]
            if (event or record["created_at"]) >= since:
                key = (kind, record["id"])
                previous = result.get(key)
                if not previous or (record.get("updated_at") or "") > (previous.get("updated_at") or ""):
                    result[key] = record
        if dropped:
            status["dropped_rows"] = dropped
            if status["status"] == "complete":
                status.update(status="partial", failure="invalid_rows")
        coverage[name] = {**status, "source_url": endpoint, "retrieved_at": retrieved}
    return list(result.values()), coverage


def x_pages(client, query, start, end, *, page_cap=3):
    rows, seen = [], set()
    params = {"query": query, "start_time": start, "end_time": end, "max_results": 100,
              "tweet.fields": "created_at,conversation_id,referenced_tweets,public_metrics"}
    for _ in range(page_cap):
        try:
            payload = client.records(X, params)
            if not isinstance(payload, dict):
                raise ValueError("not_a_search_result")
            batch, meta = payload.get("data", []), payload.get("meta")
            if not isinstance(batch, list) or not isinstance(meta, dict):
                raise ValueError("invalid_search_result")
            rows.extend(batch)
            if payload.get("errors"):
                return rows, {"status": "partial" if rows else "unavailable", "failure": "api_errors"}
            if not meta.get("next_token"):
                return rows, {"status": "complete"}
            cursor = meta["next_token"]
            if not isinstance(cursor, str) or len(cursor) > 4096 or cursor in seen:
                raise ValueError("invalid_cursor")
            seen.add(cursor)
            params = {**params, "next_token": cursor}
        except (HTTPClientError, ValueError, TypeError) as exc:
            return rows, {"status": "partial" if rows else "unavailable", **fail_type(exc)}
    return rows, {"status": "partial", "failure": "page_cap"}


def x_row(row, category, status, retrieved):
    if not isinstance(row, dict):
        return None
    key = numeric(row.get("id"))
    date = timestamp(row.get("created_at"))
    conversation = numeric(row.get("conversation_id"))
    if not key or not date or not conversation:
        return None
    refs = row.get("referenced_tweets")
    references = sorted({n for r in refs if isinstance(r, dict) and (n := numeric(r.get("id")))}) if isinstance(refs, list) else []
    # Persist identifiers and analyst metadata only, not reusable post text
    # or metrics in this public repository's permanent Git history.
    return dict(id=key, created_at=date, conversation_id=conversation, referenced_post_ids=references,
                source_url=f"https://x.com/i/web/status/{key}", retrieved_at=retrieved,
                categories=[category], topics=labels(row.get("text")),
                **evidence("official_x_api", "PASS" if status == "complete" else "PARTIAL"))


def collect_x(client, token_present, enabled, since, end, retrieved, *, thread_cap=3):
    if not token_present or not enabled:
        return [], {"archive": {"status": "unavailable",
                                "failure": "missing_token" if not token_present else "disabled_no_cost_approval",
                                "source_url": X, "retrieved_at": retrieved}}
    result, coverage = {}, {}

    def run(category, query):
        rows, status = x_pages(client, query, since, end)
        dropped = 0
        for row in rows:
            record = x_row(row, category, status["status"], retrieved)
            if not record:
                dropped += 1
                continue
            key = record["id"]
            if key in result:
                old = result[key]
                old["categories"] = sorted(set(old["categories"] + record["categories"]))
                old["topics"] = sorted(set(old["topics"] + record["topics"]))
                if record["evidence_status"] == "PASS":
                    old["evidence_status"] = "PASS"
            else:
                result[key] = record
        if dropped:
            status.update(status="partial", failure="invalid_rows", dropped_rows=dropped)
        coverage[category] = {**status, "source_url": X, "query": query,
                              "start_time": since, "end_time": end, "retrieved_at": retrieved}

    for category, query in QUERIES.items():
        run(category, query)
    threads = list(dict.fromkeys(r["conversation_id"] for r in
                                 sorted(result.values(), key=lambda r: r["created_at"], reverse=True)
                                 if r["id"] != r["conversation_id"]))
    for conversation in threads[:thread_cap]:
        run(f"thread:{conversation}", f"conversation_id:{conversation}")
    coverage["thread_expansion"] = {
        "status": "partial" if len(threads) > thread_cap else "complete",
        "unexpanded_discovered_threads": max(0, len(threads) - thread_cap),
        "source_url": X, "retrieved_at": retrieved,
    }
    return list(result.values()), coverage


def collect_x_recent(client, retrieved):
    """One bounded official timeline read when archive search is forbidden."""
    try:
        lookup = client.records(X_USER, {"user.fields": "id,username"})
        user = lookup.get("data") if isinstance(lookup, dict) else None
        user_id = numeric(user.get("id")) if isinstance(user, dict) else None
        if not user_id or user.get("username", "").lower() != "flop_labs":
            raise ValueError("invalid_user_lookup")
        endpoint = f"{X_USERS}/{user_id}/tweets"
        payload = client.records(endpoint, {"max_results": 50,
            "tweet.fields": "created_at,conversation_id,referenced_tweets"})
        if not isinstance(payload, dict) or not isinstance(payload.get("data", []), list) or not isinstance(payload.get("meta"), dict):
            raise ValueError("invalid_timeline_result")
        truncated = bool(payload["meta"].get("next_token"))
        status = "partial" if truncated or payload.get("errors") else "complete"
        rows = [record for row in payload.get("data", [])
                if (record := x_row(row, "outbound_recent", status, retrieved))]
        coverage = {"status": status, "source_url": endpoint, "retrieved_at": retrieved}
        if truncated or payload.get("errors"):
            coverage["failure"] = "page_cap" if truncated else "api_errors"
        return rows, coverage
    except (HTTPClientError, ValueError, TypeError, AttributeError) as exc:
        return [], {"status": "unavailable", **fail_type(exc),
                    "source_url": X_USER, "retrieved_at": retrieved}


def groups(rows):
    by_thread = {}
    for row in rows:
        group = by_thread.setdefault(row["conversation_id"], {"source_urls": [], "topics": set()})
        group["source_urls"].append(row["source_url"])
        group["topics"].update(row["topics"])
    return {key: {"source_urls": sorted(set(group["source_urls"])), "topics": sorted(group["topics"])}
            for key, group in sorted(by_thread.items())}


def history(directory, lower):
    """Read only our sanitized output schema. Ignore unrelated legacy notes."""
    seen, through = {}, lower
    for path in sorted(directory.glob("*.json")):
        try:
            payload = json.loads(path.read_text())
            if payload.get("schema") != "flop.evidence.snapshot.v2" or payload.get("lower_bound") != lower:
                continue
            for row in payload.get("github", []):
                seen[(row["kind"], row["id"])] = row["revision"]
            if payload.get("x_window_start") == through and payload.get("x_window_complete") is True:
                through = max(through, timestamp(payload.get("x_window_end")) or through)
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            continue
    return seen, through


def markdown(snapshot):
    lines = [f"# FLOP evidence review: {snapshot['retrieved_at']}", "",
             "Source leads only. No protocol claim was approved by this collector.", "",
             "## Coverage", ""]
    for family, coverage in snapshot["coverage"].items():
        for name, item in coverage.items():
            failure = item.get("failure") or ""
            status = f" HTTP {item['http_status']}" if item.get("http_status") else ""
            lines.append(f"- {family}/{name}: {item['status']} {failure}{status}. [{name}]({item['source_url']})")
    unexpanded = snapshot["coverage"]["x"].get("thread_expansion", {}).get("unexpanded_discovered_threads", 0)
    if unexpanded:
        lines.append(f"- {unexpanded} discovered conversations were not expanded this run.")
    lines += ["", "## X conversation index (search matches and bounded thread reads)", ""]
    for key, group in snapshot["x_conversations"].items():
        links = ", ".join(f"[post]({url})" for url in group["source_urls"])
        lines.append(f"- {key} ({', '.join(group['topics']) or 'unclassified'}): {links}")
    lines += ["", "## New or revised GitHub leads", ""]
    for row in snapshot["github"]:
        lines.append(f"- [{row['kind']} {row['id']}]({row['source_url']}) · {row['role']} · "
                     f"{', '.join(row['topics']) or 'unclassified'}")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("knowledge/daily"))
    parser.add_argument("--offline", action="store_true", help="No network; verify snapshot generation.")
    args = parser.parse_args()
    lower = timestamp(os.environ.get("FLOP_KNOWLEDGE_SINCE", LOWER))
    retrieved = now_utc()
    if lower is None or lower >= retrieved:
        raise SystemExit("Invalid FLOP_KNOWLEDGE_SINCE; expected a past UTC timestamp.")
    try:
        days = int(os.environ.get("FLOP_X_WINDOW_DAYS", "14"))
        if not 1 <= days <= 30:
            raise ValueError
    except ValueError:
        raise SystemExit("FLOP_X_WINDOW_DAYS must be in 1..30.") from None
    seen, x_start = history(args.output, lower)
    now = dt.datetime.fromisoformat(retrieved.replace("Z", "+00:00"))
    start = dt.datetime.fromisoformat(x_start.replace("Z", "+00:00"))
    x_end = min(timestamp((now - dt.timedelta(seconds=60)).isoformat()),
                timestamp((start + dt.timedelta(days=days)).isoformat()))
    token = os.environ.get("X_BEARER_TOKEN")
    gh_token = os.environ.get("FLOP_KNOWLEDGE_GITHUB_TOKEN")
    if args.offline:
        github, posts = [], []
        gh_status = {"history": {"status": "unavailable", "failure": "offline_mode",
                                  "source_url": GH, "retrieved_at": retrieved}}
        x_status = {"archive": {"status": "unavailable", "failure": "offline_mode",
                                "source_url": X, "retrieved_at": retrieved}}
    else:
        github, gh_status = collect_github(Client(gh_token), lower, retrieved)
        try:
            response = Client(limit=1).get(DOCS)
            gh_status["official_links"] = {"status": "complete", "source_url": DOCS,
                "retrieved_at": retrieved, "revision": hashlib.sha256(response.body).hexdigest()}
        except HTTPClientError as exc:
            gh_status["official_links"] = {"status": "unavailable", "source_url": DOCS,
                                          "retrieved_at": retrieved, **fail_type(exc)}
        enabled = os.environ.get("FLOP_X_ARCHIVE_ENABLED") == "true"
        if x_end > x_start:
            posts, x_status = collect_x(Client(token, seconds=90, limit=18), bool(token), enabled,
                                        x_start, x_end, retrieved)
            archive = x_status.get("outbound", {})
            if (token and enabled and not posts and archive.get("http_status") == 403
                    and archive.get("retry_after_seconds") is None):
                posts, x_status["recent_timeline"] = collect_x_recent(
                    Client(token, seconds=20, limit=2), retrieved)
        else:
            posts, x_status = [], {"archive": {"status": "unavailable", "failure": "window_not_ready",
                                                "source_url": X, "retrieved_at": retrieved}}
    snapshot = {"schema": "flop.evidence.snapshot.v2", "lower_bound": lower, "retrieved_at": retrieved,
                "x_window_start": x_start, "x_window_end": x_end,
                "x_window_complete": all(x_status.get(q, {}).get("status") == "complete" for q in QUERIES),
                "coverage": {"github_and_docs": gh_status, "x": x_status},
                "github": [row for row in github if seen.get((row["kind"], row["id"])) != row["revision"]],
                "x": posts, "x_conversations": groups(posts)}
    final = {".json": json.dumps(snapshot, indent=2, ensure_ascii=True) + "\n",
             ".md": markdown(snapshot)}
    # Defense in depth: never release output containing a configured credential.
    if any(secret and secret in data for secret in (token, gh_token) for data in final.values()):
        raise SystemExit("Snapshot withheld: credential matched output.")
    args.output.mkdir(parents=True, exist_ok=True)
    stamp = now.strftime("%Y-%m-%dT%H%M%SZ")
    for suffix, data in final.items():
        with (args.output / (stamp + suffix)).open("x", encoding="utf-8") as handle:
            handle.write(data)
    print(f"snapshot={stamp} github_leads={len(snapshot['github'])} x_leads={len(posts)}")


if __name__ == "__main__":
    main()
