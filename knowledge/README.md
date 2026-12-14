# FLOP evidence stack

This corpus tracks public, source-backed FLOP protocol and participation claims. It distinguishes Devnet, unscored Testnet, and scored Testnet, and does not infer eligibility or rewards from activity that official sources do not define.

## Files

- `sources.json`: canonical public source inventory, provenance, review status, and refresh cadence.
- `claims.md`: dated claims with evidence, uncertainty, conflicts, and implementation consequences.
- `media-review.md`: public media leads and review state. A listing is not a reviewed recording.

Every new claim must include a stable source URL, publication or event date when available, retrieval date, exact section or timestamp/commit, network and phase, status, confidence, superseding evidence, and an implementation implication. Preserve contradictions and use short paraphrases instead of copying transcripts.

## Review workflow

1. Verify project-controlled identities and endpoints through official links.
2. Prefer official specifications, operator docs, announcements, releases, and issues. Treat interviews as evidence of statements or intent, not automatically ratified protocol rules.
3. Record source URLs and revision identifiers. Mark inaccessible recordings and pages as pending; do not invent facts or timestamps.
4. Reconcile claims against current documentation and finalized chain events. Keep draft terms and uncertainty explicit.
5. Require human review before a source change alters operational policy. Never silently enable signing, spending, or deployment when a source changes.

Research acceptance requires source URLs for claims, no fabricated quotations, explicit uncertainty for draft terms, and no credentials or private operator custody details.
