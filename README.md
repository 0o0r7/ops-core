# ops-core

A small public source and CI starting point for FLOP testnet operations. The private repository retains operational modules until their credential and logging paths are ready for public review. This repository starts with a clean history and contains no private keys, encrypted wallet files, runtime logs, or operational state.

Coder agents working toward settled agent participation should follow [docs/CODER-ROADMAP.md](docs/CODER-ROADMAP.md) before changing spend, faucet, session, or settlement code. That file is a work order, not permission to sign.

## Checks

```sh
python -m compileall flopops/
gitleaks dir .
```

GitHub Actions runs the CI gate on pushes and pull requests. Operational workflows remain in the private source repository until their credentials have been moved to GitHub Secrets and their output has been reviewed for public visibility.

Never commit keys, wallet backups, keystores, passphrases, tokens, or raw API responses.

## Credential readiness

The manual `credential-readiness` workflow checks that the main DID's encrypted
identity and wallet keystore match the public DID document and the wallet address
declared inside the keystore. It makes no network calls or transactions, and
prints only a pass/fail result. Its inputs are three repository Actions Secrets:

| Secret | Value |
| --- | --- |
| `DID_PASSPHRASE` | Passphrase for the main DID identity and DID wallet keystore |
| `IDENTITY_PEM_MAIN` | Encrypted main DID PEM |
| `DID_WALLET_KEYSTORE_JSON` | Complete encrypted main DID wallet keystore JSON |

GitHub cannot display the value of an existing Secret for transfer from the
private repository. The operator must supply these values through the new
repository's Actions Secrets settings. The workflow writes temporary credential
files under the runner's temporary directory and removes them on exit and in an
`always()` cleanup step. The public repository must not contain copies of them.
