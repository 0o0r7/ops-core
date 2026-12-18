# X access and public-data collection research

Research date: 2026-12-18 UTC

## Official X API findings

| Finding | Evidence | Consequence |
| --- | --- | --- |
| A normal X login can be used to sign in to the Developer Console and create an app after accepting the Developer Agreement and completing the developer profile. | [Developer portal getting started](https://docs.x.com/fundamentals/developer-portal#getting-started), [creating an app](https://docs.x.com/fundamentals/developer-apps#creating-an-app) | A paid X subscription is not stated as a prerequisite for creating a developer account/app. Approval, policy acceptance, and availability are still controlled by X. |
| App-only reads use a Bearer Token; user-context reads use OAuth 2.0 Authorization Code with PKCE. | [Authentication overview](https://docs.x.com/fundamentals/authentication/overview.md), [X MCP authentication](https://docs.x.com/tools/mcp.md) | Use a read-only OAuth/Bearer credential. Never use a browser session cookie or extracted web token. |
| Current X API access is pay-per-use, with credits and per-resource pricing; the Developer Console shows current rates. | [X API pricing](https://docs.x.com/x-api/getting-started/pricing.md) | API access may be available to a normal account but full historical collection can incur cost. Current pricing must be checked in the console before enabling automation. |
| Post reads are billed per resource, and pay-per-use plans have a 3-million-post monthly cap; enterprise is the stated route for higher volume. | [X API pricing](https://docs.x.com/x-api/getting-started/pricing.md) | A 12-hour collector should use cursors, deduplication, and a narrow query. It should not fetch the entire network. |
| X provides a hosted MCP server at `https://api.x.com/mcp`, with post lookup, full-archive search, user lookup, timelines, mentions, trends, and news. | [Official X MCP documentation](https://docs.x.com/tools/mcp.md) | This is the best third-party-free integration path when the client supports MCP OAuth. It still requires creating an X app and authorizing it. |
| The hosted X MCP has no dynamic client registration; the operator must create an app and provide its OAuth 2.0 Client ID. Native OAuth uses PKCE and `offline.access` for refresh. | [Official X MCP setup](https://docs.x.com/tools/mcp.md) | A normal account can use this if Developer Console access is granted. It does not remove the app requirement. |
| X documents an optional open-source `xurl mcp` local bridge for clients without native MCP OAuth. It performs OAuth 2.0 PKCE and refreshes tokens locally. | [Official X MCP documentation](https://docs.x.com/tools/mcp.md), [xdevplatform/xurl](https://github.com/xdevplatform/xurl) | This is safer than copying cookies: the browser login is an OAuth consent flow and the bridge stores refreshable OAuth credentials locally. Do not put the refresh token in public repo state. |
| Official docs say OAuth 1.0a is disabled for newly created apps; new apps use OAuth 2.0. | [Authentication overview](https://docs.x.com/fundamentals/authentication/overview.md) | Do not design around legacy API keys or scraped session tokens. |

## Third-party and MCP options

### Recommended

1. **Hosted X MCP** — `https://api.x.com/mcp`. First-party, OAuth-discoverable, and supports full-archive search where the account/app entitlement allows it. This is suitable for interactive research and can use the user's X account permissions.
2. **xurl MCP bridge** — official open-source bridge from `xdevplatform`. It handles OAuth PKCE locally and forwards requests to the official X API. This is suitable when the client cannot complete remote MCP OAuth.
3. **Direct official API from the existing GitHub Actions collector** — use an app-only Bearer Token as `X_BEARER_TOKEN` for public reads. This is suitable for scheduled, read-only snapshots but is subject to API pricing, caps, and entitlement.

### Unofficial options found, not approved for scheduled collection

GitHub search returns repositories such as `EnesCinr/twitter-mcp`, `adhikasp/mcp-twikit`, `nirholas/XActions`, and `gkydev/twitter-mcp-server`. They are community projects, not X-controlled services. Several use browser automation, unofficial endpoints, or cookie/session authentication. They introduce account-lock, credential-exfiltration, terms-of-service, and reproducibility risks. They must not be used as a way around Developer Console/API access.

Commercial scrapers and proxy-backed services may expose public X content, but they do not create an official entitlement for the account and may have their own policy, licensing, retention, and cost risks. They are unsuitable as the default source for an evidence corpus unless legal and vendor review is completed.

## Answer to the ordinary-account question

The official documentation describes signing in to `console.x.com` with an X account, accepting the Developer Agreement, completing a profile, and creating an app. It does not say that an X Premium subscription is required. Therefore an ordinary account may be eligible to create a developer account/app, but X can require approval, restrict access, or require credits for API use. The definitive check is whether the account can complete the Developer Console onboarding and create an app; a normal web login alone is not evidence of API entitlement.

## Recommended implementation decision

Keep the repository collector on the official API path. Add `X_BEARER_TOKEN` only as an Actions Secret after the owner verifies the Developer Console terms and billing limits. Prefer the hosted X MCP or `xurl mcp` for interactive investigation. Do not extract browser cookies, session tokens, or internal bearer values through DevTools. If the account cannot create an app, record X as unavailable and continue with the official GitHub history collector; do not substitute cookie scraping.

## Operator decision

The scheduled path uses only the official API with a budget opt-in. Hosted MCP
and xurl are operator-invoked, read-only tools. The two documented public-read
fallbacks are manual secondary evidence only; see [operator setup](README.md#operator-setup-and-limitations).
No credential, paid pilot, or live X entitlement was verified in this change.
