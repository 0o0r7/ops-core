# T1 public security and credential migration: acceptance evidence

This record covers the T1 acceptance criteria in `docs/HANDOFF.md` for the
clean public repository. It contains Secret names and public run identifiers
only; no credential values or raw service responses.

| Check | Result | Evidence |
| --- | --- | --- |
| Clean public repository history | Pass | The public repository starts at `e5756310b88c86b05ed75feb56cd5c91dfdbc3f4`; the legacy history remains in `ops-core-private`. |
| Full-history secret scan | Pass | A fresh clone scanned with Gitleaks 8.24.3 using `git --log-opts='--all'` returned zero findings across six reachable commits. |
| Forbidden credential files in history | Pass | `git rev-list --all --objects` found zero `identity/*.pem`, `identity/*.enc`, or keystore paths. |
| Credential readiness on default branch | Pass | [Workflow run 49375048975](https://github.com/0o0r7/ops-core/actions/runs/49375048975) on `main` at `119bc7ba258f2300585c06b3c365e1ad682d26db` completed successfully. |
| Main branch CI after readiness merge | Pass | [CI run 49375017061](https://github.com/0o0r7/ops-core/actions/runs/49375017061) passed the secret scan, Python checks, and repository rules. |

The credential readiness run passed checkout, pinned dependency installation,
main DID and wallet verification, and the `always()` temporary-file cleanup.
The verification checks that the encrypted identity matches the public DID
document, the DID wallet seed matches its public key, and the derived SS58
address matches the address declared in the encrypted keystore. The workflow
prints only a pass/fail result. GitHub does not expose Secret values for this
record.

## Operational boundary

No public workflow currently runs faucet claims, wallet transactions, DID
posts, or x402 spending. The legacy operational code can emit raw service
responses and must be sanitized before any live public run. This T1 evidence
does not claim an end-to-end operational cycle; that is the T4 acceptance gate.
Proxy rotation and IP quota evasion are excluded by the public handoff rules.

T1 review should confirm the scan and credential evidence above, preserve the
private/public history boundary, and keep operational workflows disabled until
their output handling and rate-limit behavior meet the project standards.
