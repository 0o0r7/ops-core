# AGENTS.md — Binding rules for every agent working on this repo

Read `docs/STANDARDS.md` and the handoff package before any change. These rules
are enforced by `.github/workflows/ci-gate.yml`; violations block merge.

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

Workflow: each task = one PR → CI green + supervisor review → merge.
