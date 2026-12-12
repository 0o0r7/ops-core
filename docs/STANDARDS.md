# Engineering Standards — ops-core (binding, CI-enforced)

## Layout
- `flopops/` — Python ops engine. Stdlib + pinned deps only.
- `state/`, `test-results/` — runtime outputs. Nothing else writes state.
- `knowledge/` — daily knowledge stack; every fact carries a reference URL.
- `web/` — React/Vite dashboard, builds with `pnpm build`, deploys to Pages.

## Security
- Secrets (passphrases, PEM private keys, tokens) exist ONLY as GitHub Secrets.
- CI: gitleaks on every push; presence of `identity/*.pem` fails the build.
- Full git history must be secret-free before the repo goes public
  (checked with gitleaks on a fresh clone after history rewrite).

## Reliability / behavior
- All HTTP through the shared helper with explicit timeouts.
- Faucet/chain interactions: low volume, jittered timing via `flopops/humanize.py`,
  honor Retry-After, cooldowns and daily caps. No retry storms; on repeated
  hard-fails the window exits early and defers to the next window.
- Workflows: `timeout-minutes` + `concurrency: cancel-in-progress` mandatory;
  private-repo Actions minutes are scarce — keep runs short.

## Code style
- Python: same style as `flopops/` (stdlib logging, plain functions, no
  frameworks). TypeScript in `web/`: prettier config from the cockpit repo.
- Every module self-contained; new features are new modules, not edits sprawled
  across existing ones. Daily incremental work must not break other modules —
  CI green is the gate.

## Process
- One task = one PR = one acceptance criterion (see handoff package §3).
- Commit convention: `<module>: <change>`.
- Supervisor (AI reviewer) merges only after CI + acceptance pass.
