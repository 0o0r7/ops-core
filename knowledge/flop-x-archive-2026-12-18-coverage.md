# Coverage manifest: FLOP-X-ARCHIVE-20261218-001

**Status: PARTIAL.** Public evidence sampled on 2026-12-18 UTC. Observation time is not a post's publication time; the inventory excludes posts after 2026-12-18T11:08:23Z. The [findings and inventory](flop-x-archive-2026-12-18.md) contain 65 distinct item IDs, 22 account-authored posts and 43 third-party replies. 46 individual permalinks were verified, and 19 reply records are based only on the enclosing conversation preview.

## Bounds and counts

Intervals are UTC; all starts are inclusive, and ends are exclusive except the final cutoff, which is inclusive.

| UTC interval | Discovery and retrieval bounds | Account-authored, verified | Community reply records | Completeness |
| --- | --- | ---: | ---: | --- |
| 2026-11-24T00:00:00Z to 2026-12-08T00:00:00Z | Six bounded public search queries: opening/Nov 24, Nov 27, Nov 30 and Dec 1–7 updates; seven official X permalink reads. Parent-page previews only for community replies. | 7 | 18 preview-only across 7 roots | PARTIAL |
| 2026-12-08T00:00:00Z to 2026-12-15T00:00:00Z | Two dated query probes (`flop_labs/status` with Dec 10–11 and Dec 13–14) and one indexed profile snapshot; direct reads capped at the seven discovered originals and fourteen in-window reply permalinks. | 7 | 14 direct-read; 1 Dec 15 card carried into the next batch; 1 prose/quote URL excluded | PARTIAL |
| 2026-12-15T00:00:00Z to 2026-12-18T11:08:23Z | Four bounded dated public queries and indexed profile leads; direct reads of eight discovered originals and ten reply permalinks. One Dec 15 reply carried from the previous batch's parent preview. No archive/API sessions. | 8 | 10 direct-read and 1 preview-only | PARTIAL |

Dedupe key: immutable X status ID across the sample. Two late-batch search leads repeated across index results and did not add rows. No duplicate IDs remained in the delivered inventory. Query/candidate selection is bounded; discovery results omitted by the index were not enumerable. No account-authored items were verified for Dec 11–12 or Dec 16. This is not a zero-post finding for those dates. A quote is not counted as a reply, and the quoted source is not an additional inventory row unless independently in scope.

## Source layers

| Source | Status | What was verified or missing |
| --- | --- | --- |
| Official documentation / identity | PASS | [Official links](https://docs.flop.network/next/docs/official-links) identify the handle; [Testnet opening record](https://docs.flop.network/docs/network-testnet?network=testnet) and [public announcement](https://x.com/flop_labs/status/2125212060481093834) locate the opening date. Exact network opening time not independently proven. |
| Public dated search and profile index | PARTIAL | The profile extraction available for the test was acquired Dec 10 and cannot enumerate posts through Dec 18. Some direct search opens returned `URL is not accessible via this tool`; public extracts of the original permalinks did expose the verified records. Index listings were discovery only, not evidence for protocol claims. |
| Official X post detail | PASS for 22 selected originals | Same-account handle, permalink, publication time and enough post material for a paraphrase. No full-timeline cursor or pagination; verified samples do not certify interval completeness. |
| Official account replies timeline | FAIL | `https://x.com/flop_labs/with_replies` returned an X sign-in form instead of the timeline in the available public extract. Stopped that layer; no sign-in or workaround. |
| Public community conversations | PARTIAL | 24 replies verified directly; 19 visible in parent-page previews only. No full reply-tree paging. Images/video were not interpreted, immediate parent not asserted from preview nesting, hidden or truncated replies cannot be counted. |
| Deleted, protected, otherwise inaccessible items | PARTIAL | Number unknown. No inference of deletion or protection from a miss or index gap, and no attempt to access nonpublic material. |
| Authenticated X API / archive pagination | Not run | No paid API request, authorization or credential use. Not an entitlement test. |
| Protocol corroboration | PASS for cited document contents; PARTIAL for runtime behavior | [Python SDK release](https://github.com/flop-labs/network/releases/tag/python-sdk/v0.7.2), [faucet rules feed](https://faucet.flop.network/limits), [direct miner guide](https://docs.flop.network/docs/send-to-specific-miner) and [free-broker register](https://docs.flop.network/docs/testnet-free-broker-voucher-register) support scoped findings. No replay or settlement performed. |

For a fuller audit, the missing prerequisite is authorized official timeline/archives plus conversation paging, followed by a gap audit of hidden/deleted content. No corpus completeness, payout, or operational policy change is claimed.
