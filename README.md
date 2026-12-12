# ops-core

A small public source and CI starting point for FLOP testnet operations. The private repository retains operational modules until their credential and logging paths are ready for public review. This repository starts with a clean history and contains no private keys, encrypted wallet files, runtime logs, or operational state.

## Checks

```sh
python -m compileall flopops/
gitleaks dir .
```

GitHub Actions runs the CI gate on pushes and pull requests. Operational workflows remain in the private source repository until their credentials have been moved to GitHub Secrets and their output has been reviewed for public visibility.

Never commit keys, wallet backups, keystores, passphrases, tokens, or raw API responses.
