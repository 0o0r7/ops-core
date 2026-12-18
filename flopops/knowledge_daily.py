"""Collect public FLOP source updates without inventing claims."""

import datetime as dt
import hashlib
import html
import json
import os
import re
import sys
import urllib.parse
from pathlib import Path

try:
    from .http_helper import HTTPClientError, request
except ImportError:  # Running this module directly from its file path.
    from http_helper import HTTPClientError, request

SOURCES = [
    ("Official documentation", "https://docs.flop.network/docs/official-links", "docs"),
    ("Official GitHub releases", "https://api.github.com/repos/flop-labs/network/releases?per_page=5", "github"),
    ("Official FLOP X account", "https://x.com/flop_labs", "x"),
    # Publisher-linked identity lead only; not a FLOP-controlled channel.
    ("Arthur Hayes X identity lead (publisher-linked)", "https://x.com/CryptoHayes", "x"),
]
UA = "ops-core-knowledge-daily/1.0 (+https://github.com/0o0r7/ops-core)"
GITHUB_API = "https://api.github.com"
SINCE = os.environ.get("FLOP_KNOWLEDGE_SINCE", "2026-09-01T00:00:00Z")


def get(url):
    response = request(url, headers={"User-Agent": UA, "Accept": "application/json,text/html"},
                       timeout=20, max_response_bytes=2_000_000)
    return response.body.decode("utf-8", "replace")


def get_json(url):
    return json.loads(get(url))


def paged_json(url, *, since=None, pages=50):
    """Fetch bounded GitHub pages in ascending page order, without retries."""
    rows = []
    for page in range(1, pages + 1):
        params = {"per_page": "100", "page": str(page)}
        if since:
            params["since"] = since
        target = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        batch = get_json(target)
        if not isinstance(batch, list):
            break
        rows.extend(batch)
        if len(batch) < 100:
            break
    return rows


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()[:16]


def collect(source):
    title, url, kind = source
    try:
        body = get(url)
        if kind == "github":
            data = json.loads(body)
            items = [f"- [{html.escape(x.get('name') or x.get('tag_name') or 'Release')}]({x['html_url']}) — published {x.get('published_at') or 'date unavailable'} (source revision `{x.get('id')}`)." for x in data if x.get("html_url")]
            return title, url, digest(body), items or ["- No releases returned by the official API."]
        if kind == "docs":
            clean = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body))
            page_title = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
            summary = html.unescape(page_title.group(1)).strip() if page_title else "Official links page retrieved; no title metadata."
            return title, url, digest(body), [f"- Retrieved official page metadata: {summary}. No protocol claims were inferred from page contents."]
        # X page text is treated as source metadata only; no claims are extracted from markup.
        clean = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body))
        return title, url, digest(body), [f"- Public account page retrieved ({len(clean)} normalized characters); review posts manually before recording claims."]
    except HTTPClientError as exc:
        reason = exc.status or exc.reason
        if exc.retry_after_seconds is not None:
            reason = f"{reason}; Retry-After={exc.retry_after_seconds}s"
        return title, url, None, [f"- Source unavailable during this run ({reason}); no claims recorded."]


def collect_github_history():
    """Record public development history and issue conversations as evidence leads."""
    repo = "flop-labs/network"
    out = ["## Official GitHub development history", f"Source: {GITHUB_API}/repos/{repo}",
           f"History lower bound: `{SINCE}`", ""]
    try:
        releases = paged_json(f"{GITHUB_API}/repos/{repo}/releases", pages=50)
        issues = paged_json(f"{GITHUB_API}/repos/{repo}/issues", since=SINCE, pages=50)
        commits = paged_json(f"{GITHUB_API}/repos/{repo}/commits", since=SINCE, pages=50)
        out.append(f"- Retrieved {len(releases)} public releases, {len(issues)} issues/PRs updated since the lower bound, and {len(commits)} commits. All are leads until reviewed.")
        for item in releases:
            if item.get("html_url"):
                out.append(f"- Release [{item.get('tag_name') or item.get('name')}]({item['html_url']}) — published {item.get('published_at') or 'unknown'}; revision `{item.get('target_commitish') or item.get('id')}`.")
        for item in issues:
            if not item.get("html_url"):
                continue
            kind = "PR" if item.get("pull_request") else "Issue"
            out.append(f"- {kind} [{item.get('number')}: {item.get('title','').strip()}]({item['html_url']}) — updated {item.get('updated_at')}; state `{item.get('state')}`.")
            comments_url = item.get("comments_url")
            if comments_url and item.get("comments", 0):
                comments = paged_json(comments_url, pages=20)
                out.append(f"  - Conversation records: {len(comments)} public comments retrieved; inspect the linked thread before treating any proposal as a rule.")
                for comment in comments:
                    if comment.get("html_url"):
                        text = re.sub(r"\s+", " ", comment.get("body") or "").strip()
                        excerpt = text[:280] + ("…" if len(text) > 280 else "")
                        out.append(f"    - [{comment.get('created_at','unknown')}]({comment['html_url']}) `{comment.get('user',{}).get('login','unknown')}` — {excerpt}")
        return out
    except (HTTPClientError, ValueError, TypeError, KeyError) as exc:
        return out + [f"- GitHub history unavailable during this run ({getattr(exc, 'reason', 'source_error')}); no claims recorded."]


def collect_x_history():
    """Use the official X API when configured; never infer history from markup."""
    token = os.environ.get("X_BEARER_TOKEN")
    url = "https://api.x.com/2/users/by/username/flop_labs"
    if not token:
        return ["## Official FLOP X account", f"Source: {url}", "",
                "- `unavailable`: X_BEARER_TOKEN is not configured. The public profile page is lead-only; no post or reply claims were extracted."]
    try:
        headers = {"Authorization": f"Bearer {token}", "User-Agent": UA}
        user = request(url, headers=headers, timeout=20, max_response_bytes=128_000)
        uid = json.loads(user.body).get("data", {}).get("id")
        if not uid:
            raise ValueError("x_user_missing")
        query = urllib.parse.urlencode({"query": "from:flop_labs OR to:flop_labs", "tweet.fields": "created_at,conversation_id,referenced_tweets,public_metrics", "max_results": "100", "start_time": SINCE, "expansions": "author_id"})
        endpoint = "https://api.x.com/2/tweets/search/all?" + query
        tweets = []
        pages = 0
        while endpoint and pages < 50:
            response = request(endpoint, headers=headers, timeout=20, max_response_bytes=2_000_000)
            data = json.loads(response.body)
            tweets.extend(data.get("data", []))
            token_next = data.get("meta", {}).get("next_token")
            endpoint = ("https://api.x.com/2/tweets/search/all?" + query
                        + "&next_token=" + urllib.parse.quote(token_next, safe="")) if token_next else None
            pages += 1
        lines = ["## Official FLOP X account", f"Source: https://x.com/flop_labs", f"History lower bound: `{SINCE}`", "", f"- Retrieved {len(tweets)} public posts and directed replies through the official X API (`search/all`, pages={pages})."]
        for tweet in tweets:
            text = re.sub(r"\s+", " ", tweet.get("text", "")).strip()
            lines.append(f"- `{tweet.get('created_at','unknown')}` `{tweet.get('id')}` — {text[:500]}")
        return lines
    except (HTTPClientError, ValueError, TypeError, KeyError):
        return ["## Official FLOP X account", "Source: https://x.com/flop_labs", "", "- `unavailable`: official X API request failed; no claims recorded."]
    except Exception:
        reason = "source_error"
        return title, url, None, [f"- Source unavailable during this run ({reason}); no claims recorded."]


def main():
    now = dt.datetime.now(dt.timezone.utc)
    today = now.strftime("%Y-%m-%dT%H%MZ")
    out = Path("knowledge/daily")
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"{today}.md"
    previous = sorted(out.glob("*.md"))
    seen = set()
    for path in previous:
        try:
            seen.update(re.findall(r"source-revision: `([a-f0-9]+)`", path.read_text()))
        except OSError:
            continue
    sections = [f"# FLOP source update — {today} UTC", "", "Automated source discovery only. Retrieved text is not treated as an approved protocol claim; human review is required before policy changes.", ""]
    for src in SOURCES:
        title, url, revision, items = collect(src)
        sections += [f"## {title}", f"Source: {url}"]
        if revision:
            sections += [f"Source revision: `{revision}`"]
            if revision in seen:
                sections += ["", "No new source revision since prior daily files.", ""]
                continue
        sections += [""] + items + [""]
    sections += collect_github_history() + [""]
    sections += collect_x_history() + [""]
    content = "\n".join(sections).rstrip() + "\n"
    if target.exists() and target.read_text() == content:
        print(f"unchanged: {target}")
        return
    target.write_text(content)
    print(f"wrote {target}; sources={len(SOURCES)}")


if __name__ == "__main__":
    main()
