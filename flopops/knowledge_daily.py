"""Collect public FLOP source updates without inventing claims."""

import datetime as dt
import hashlib
import html
import json
import re
import sys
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


def get(url):
    response = request(url, headers={"User-Agent": UA, "Accept": "application/json,text/html"},
                       timeout=20, max_response_bytes=2_000_000)
    return response.body.decode("utf-8", "replace")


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
    except Exception:
        reason = "source_error"
        return title, url, None, [f"- Source unavailable during this run ({reason}); no claims recorded."]


def main():
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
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
    content = "\n".join(sections).rstrip() + "\n"
    if target.exists() and target.read_text() == content:
        print(f"unchanged: {target}")
        return
    target.write_text(content)
    print(f"wrote {target}; sources={len(SOURCES)}")


if __name__ == "__main__":
    main()
