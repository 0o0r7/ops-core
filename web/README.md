# FLOP Participation Cockpit

This directory contains the source-only web application imported from the private `flop-participation-cockpit` project. The upstream Git history is not included.

The application is an operations control plane with a read-only FLOP/FlopKit adapter. It must not be deployed publicly with operator identity data or production credentials. Review `../AGENTS.md` and `../knowledge/README.md` before changing protocol behavior.

## Build

```sh
pnpm install --frozen-lockfile
pnpm build
```

No `.env` files, local identity material, database credentials, or OAuth values are included in this repository. Configure deployment secrets only through the approved private deployment environment.
