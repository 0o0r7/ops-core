# AGENTS.md — Binding rules for every agent working on this repo

Read `docs/STANDARDS.md` and the handoff package before any change. These rules
are enforced by `.github/workflows/ci-gate.yml`; violations block merge.

Before any spend, faucet, session, or settlement change, read
`docs/CODER-ROADMAP.md`. It is the work order for settled agent participation.
It does not authorize a signature by itself.

1. Nothing secret in the tree — passphrases/PEMs only via GitHub Secrets.
2. No plaintext private keys committed (CI runs gitleaks).
3. Timing jitter only via `flopops/humanize.py` (randomized, human-like, low
   volume). Never bypass rate limits; always honor Retry-After / cooldowns.
4. Network calls use the shared HTTP helper with timeouts.
5. State files only in `state/` (main) or `test-results/` (test-dids).
6. Workflows must set `timeout-minutes` and `concurrency: cancel-in-progress`.
7. Commits: `<module>: <change>`.
8. Compliance: this automation stays strictly within faucet/network rules —
   no anti-abuse circumvention of any kind.

A stable, operator-controlled egress proxy may serve the single registered DID
when selected before a claim window. Keep that route fixed throughout the
window and obey the faucet's address, IP, and IP-range limits. If the route
receives a quota rejection, 429/1015, cooldown, or Retry-After, stop the claim
window and record the result. Do not select another exit IP to continue the
same window or recover a rejected request. The number of wallets does not
remove the faucet's independent IP limits.

Workflow: each task = one PR → CI green + supervisor review → merge.

## Cockpit safety rules

- Keep the operator application private and mobile-friendly in its intended deployment. Do not equate this public source repository with a public production deployment.
- Preserve a read-only fallback. Never implement multi-DID splitting, spam, faucet farming, self-dealing, fabricated eligibility scoring, or signed writes without an explicit user confirmation and a narrowly defined policy.
- Keep Devnet, unscored Testnet, and scored Testnet distinct. Verify protocol behavior against current official sources before changing adapters. Record dated claims, conflicts, source revisions, network, confidence, and implementation consequences in `knowledge/`.
- Never treat public room traffic, social activity, an SDK catalog, or unscored work as proof of eligibility or a reward. Only make eligibility claims supported by an official source.
- Never commit or print private keys, seeds, passphrases, database URLs, OAuth secrets, or environment values. Store only public DID metadata; ownership requires a verified challenge signature.
- Signed operations require an explicit narrow policy covering network identity, action, signer, budget, rate/concurrency limit, stop condition, audit evidence, and recovery. Preserve a safe read-only mode.
- Repository code and documentation stay in English; do not copy private operator-specific custody notes into this public repository.
