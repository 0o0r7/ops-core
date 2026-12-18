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

## Automated collection boundary

The collector uses bounded, read-only HTTPS requests. GitHub history is paged
from the configured lower bound (`FLOP_KNOWLEDGE_SINCE`, default
`2026-09-01T00:00:00Z`) and public issue comments are retained as leads with
their original URLs. X post history is collected only through the official X
API; without its bearer token the run records `unavailable` and does not scrape
or infer content from the public profile HTML. Retrieved text is never promoted
to a protocol claim automatically.

Research acceptance requires source URLs for claims, no fabricated quotations, explicit uncertainty for draft terms, and no credentials or private operator custody details.
