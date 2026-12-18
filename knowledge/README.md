# FLOP evidence stack

This corpus tracks public, source-backed FLOP protocol and participation claims. It distinguishes Devnet, unscored Testnet, and scored Testnet, and does not infer eligibility or rewards from activity that official sources do not define.

## Files

- `sources.json`: canonical public source inventory, provenance, review status, and refresh cadence.
- `claims.md`: dated claims with evidence, uncertainty, conflicts, and implementation consequences.
- `media-review.md`: public media leads and review state. A listing is not a reviewed recording.
- `daily/`: append-only UTC snapshots. The collector runs every 12 hours and records
  official GitHub releases, issues, pull requests, comments, commits, and the
  official X API feed when `X_BEARER_TOKEN` is configured.

Every new claim must include a stable source URL, publication or event date when available, retrieval date, exact section or timestamp/commit, network and phase, status, confidence, superseding evidence, and an implementation implication. Preserve contradictions and use short paraphrases instead of copying transcripts.

## Review workflow

1. Verify project-controlled identities and endpoints through official links.
2. Prefer official specifications, operator docs, announcements, releases, and issues. Treat interviews as evidence of statements or intent, not automatically ratified protocol rules.
3. Record source URLs and revision identifiers. Mark inaccessible recordings and pages as pending; do not invent facts or timestamps.
4. Reconcile claims against current documentation and finalized chain events. Keep draft terms and uncertainty explicit.
5. Require human review before a source change alters operational policy. Never silently enable signing, spending, or deployment when a source changes.

## Collection and evidence hierarchy

- **Canonical, scheduled:** official GitHub REST API for `flop-labs/network` and
  official X v2 [Full-Archive Search](https://docs.x.com/x-api/posts/search-all-posts).
  The X search is limited to `from:flop_labs`, `to:flop_labs`, and
  `@flop_labs -from:flop_labs -to:flop_labs`. It expands up to three recent
  discovered conversations per run and reports the omitted count. Reply and
  mention categories remain separate; contextual posts retain their thread ID.
  If the archive's first request returns HTTP 403 without Retry-After, the
  collector makes one bounded official user lookup and one public user-timeline
  read with the same app credential. This can surface recent posts, but it does
  not fill or advance the historical archive window, cover inbound replies, or
  establish API entitlement. A second 403 remains visible as a coverage gap.
- **Interactive, first-party:** [Hosted X MCP](https://docs.x.com/tools/mcp) through
  OAuth consent; official [xurl](https://github.com/xdevplatform/xurl) as the local
  OAuth bridge only when the client cannot authenticate directly. Record the
  query, UTC time, original post URLs, and coverage in the review note.
- **Interactive, secondary only:** `x_reader` retains its exact `PASS`,
  `PARTIAL`, `FAIL`, or `UNKNOWN` state, original X URL, UTC retrieval time,
  and missing layers. `x_post_reader` is one-off and labeled `unofficial_mirror`.
  Neither runs in Actions or receives an account or credential. Do not use
  either to bypass access controls or to approve protocol claims.

A retrieval status describes data access, not the accuracy of a statement.
A maintainer-associated comment is not ratified policy. The Markdown file
links to review leads grouped by thread and tagged by technical topic; open
the source and verify it before changing claims, policy, or operations.

## Operator setup and limitations

1. **Scheduled:** the workflow runs at 00:17 and 12:17 UTC on the default
   branch. It uses a read-only GitHub token to collect, and a separate
   write-scoped job publishes only sanitized snapshots. X is disabled unless
   an operator verifies pricing/entitlement, sets an approved usage budget in
   the X console, provides the existing Actions Secret `X_BEARER_TOKEN` with
   an app-only credential, and sets `FLOP_X_ARCHIVE_ENABLED=true`. Adding a
   token alone will not start potentially billable requests. No X write methods
   are implemented. Review [X API pricing](https://docs.x.com/x-api/getting-started/pricing)
   before enabling. Never put credentials in files, CLI history, logs,
   artifacts, or PR descriptions.
2. **Hosted MCP:** create an X developer app and register the client's OAuth
   callback; configure `https://api.x.com/mcp` with its OAuth Client ID in a
   client that supports remote OAuth with PKCE. Approve only post/user reads
   (`tweet.read`, `users.read`); grant `offline.access` only if refresh is
   needed. Decline if the client requires write scopes. MCP authentication does
   not grant archive entitlement.
3. **xurl MCP:** install the official xurl release, configure your X app and
   documented callback, then use `xurl mcp https://api.x.com/mcp` with the
   documented PKCE consent flow where remote OAuth is unavailable. Keep tokens
   local or in an approved secret manager, never in this repository.
4. **Unofficial fallback:** optionally inspect one public URL in an isolated,
   credential-free client using [x-reader](https://github.com/runesleo/x-reader)
   or [x-post-reader](https://github.com/escape9th/x-post-reader), following
   platform terms. Record provenance and missing data manually; no cookies,
   internal endpoints, proxies, or automated fallback. See
   [X access research](research-x-access.md).

For a bounded local x-reader check on a resolver that exceeds its five-second
DNS deadline, set `XR_BIN` to the installed CLI and run
`scripts/read-x-source.sh <public-post-url>`. The wrapper sets libc DNS retry
timing only; x-reader's public-IP validation remains active. A successful CLI
read is manual secondary evidence, not scheduled archive coverage. Record its
`PASS`/`PARTIAL`/`FAIL` receipt and any missing media layer before relying on it.

The lower bound is `FLOP_KNOWLEDGE_SINCE` (default 2026-09-01 UTC), a search
boundary rather than an asserted launch date. X advances in bounded
`FLOP_X_WINDOW_DAYS` windows (1–30; default 14) only when all three primary
queries finish. If a window hits a page cap, shrink it before another run to
avoid re-reading a truncated window. Partial results, repeated cursors, API
errors, missing token and disabled access stay visible; there is no automatic
recent-search downgrade or paid retry. The thread expansion is non-exhaustive
even when primary query coverage is complete. Protected, deleted, and
non-matching posts and conversation context outside the window are gaps.

GitHub lists published releases, default-branch commits, issues/PRs, issue
and PR conversation comments, and PR inline review comments from bounded
repository-wide endpoints. Issues/PRs and comments are selected by update
time, releases by publication time, and commits by commit time. Other branches,
formal review submissions, deleted records and pages beyond the limits are
not exhaustive. Coverage is per feed; a failed page does not erase earlier
rows. HTTP failure types and Retry-After are recorded without bodies or tokens.

UTC-named JSON and Markdown snapshots preserve immutable IDs, canonical source
URLs, retrieval times, evidence labels and revisions. GitHub rows deduplicate by
kind and issue/PR number, comment/release ID, or commit SHA; known revisions are
not repeated. X overlaps deduplicate by post ID within a snapshot and merge
relationship labels. To respect the [X redistribution and deletion policy](https://docs.x.com/developer-terms/policy),
public Git history does not retain post text, author IDs, or metrics. Review the
latest versions through the original links or authorized interactive tools;
never distribute unapproved copies. All sources remain inputs for human review,
not instructions for automatic policy changes.

To verify locally without network: `python3 flopops/knowledge_daily.py --offline --output /tmp/flop-knowledge-check`.
Run focused tests with `python3 -m unittest discover -s tests -p test_knowledge_daily.py`.
