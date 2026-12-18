# FLOP Testnet X evidence inventory

**Task:** FLOP-X-ARCHIVE-20261218-001  
**Event cutoff:** 2026-12-18T11:08:23Z  
**Overall coverage:** PARTIAL. This is a bounded recovery from public sources, not a complete archive. No protocol, faucet, spending or workflow settings were changed.

## Identity and opening date

FLOP Labs' [official links directory](https://docs.flop.network/next/docs/official-links) identifies [@flop_labs](https://x.com/flop_labs) as its primary X account. The [official Testnet opening record](https://docs.flop.network/docs/network-testnet?network=testnet) says Testnet went live on **2026-11-24**, with six founding validators and an unscored opening. The [public Testnet site](https://flop.finance/testnet/) and [launch announcement](https://x.com/flop_labs/status/2125212060481093834) corroborate that phase. No exact first finalized block time was established. The review starts at 00:00 UTC on Nov 24 to include the full launch day. September 1 was a repository search lower bound, not the public Testnet launch.

## Findings and operational boundaries

| Topic | What the sources support | What this does not establish |
|---|---|---|
| Launch, scoring and vouchers | The chain opened unscored Nov 24. The [Nov 30 announcement](https://x.com/flop_labs/status/2127304220538003732) reports activation of voucher earning, and the [faucet rules feed](https://faucet.flop.network/limits) names finalized block 448897 as the first eligible block. [Free-broker accounting](https://docs.flop.network/docs/testnet-free-broker-voucher-register) distinguishes named voucher types and excludes free callers from personal vouchers. | Holdings, sponsored inference and a voucher count are not evidence of mainnet entitlement. No conversion terms are inferred. |
| Faucet eligibility | The official feed and [direct miner guide](https://docs.flop.network/docs/send-to-specific-miner) corroborate a 24-hour Agent cooldown and a 0.425 FLOP finalized minerPaid threshold for refill. Under the guide's stated 85/15 example, settling 0.50 FLOP pays the miner 0.425 FLOP. Dec 15 and 17 snapshots showed different starter amounts; timestamp the field rather than hard-coding it. | Seeing an open queue, locking escrow or having a balance is not eligibility or a confirmed grant. Recheck the live limits and prior activity before any decision. |
| Runtime and fees | [Dec 8](https://x.com/flop_labs/status/2130278695617331645) and [Dec 17](https://x.com/flop_labs/status/2133386013850619904) are separate fee/runtime updates. The signed [Python SDK v0.7.2 release](https://github.com/flop-labs/network/releases/tag/python-sdk/v0.7.2) lists 1014057 alongside 1014049. | Relative fee reductions describe the announcement's comparison, not a guaranteed fee quote, current runtime, or successful payment. Verify the finalized runtime and fee on the intended execution path. |
| Inference settlement | [FLOP Chat](https://chat.flop.network/guide#receipts) documents wallet-paid receipts linking to the compute channel. The [Dec 17 voucher update](https://x.com/flop_labs/status/2133513533510037603) describes Agent and miner fee vouchers as bounded by amounts actually paid; the Dec 9 recalculation announcement is earlier context. | A receipt link, escrow amount, finalized miner payment, qualifying refill spend and a minted voucher are separate evidence. [Issue #3904](https://github.com/flop-labs/network/issues/3904) is a participant report, not a policy or independently replayed chain result. |
| Miner capacity and endpoint admission | The [official direct miner guide](https://docs.flop.network/docs/send-to-specific-miner) distinguishes a gateway model listing, a fresh signed offer, an authorized reachable HTTPS endpoint, a signed endpoint ad for directory-supplied endpoints, live proof, calibration and capacity. A capacity hint is time-bound. | No candidate's capacity or admission was verified here. A catalog entry or an offer alone cannot authorize an open; recheck current admission and budget before considering a live session. |

Treat announcements as statements attributable to the account, not proof that any particular request settled. No recommendation here authorizes a claim, signing, or spend.

## Evidence convention

PASS is per account-authored permalink verified on its public original page; it never grades the surrounding timeline. PASS in the reply table verifies an individual public permalink, not the truth of the report. PARTIAL in the reply table means the item and enclosing conversation were visible but the independent permalink, full text or immediate parent was not always confirmed. UTC timestamps use the status ID's creation time, cross-checking the visible date/minute on source pages where available; they are publication metadata, not on-chain timestamps. Root post IDs equal their own conversation IDs; a reply's listed root is not necessarily its immediate parent. Public posts are paraphrased, not copied. See the [coverage manifest](flop-x-archive-2026-12-18-coverage.md).

## A. Account-authored posts

Each row is a top-level post by **@flop_labs (official)**. No account-authored replies were verified in the bounded collection; the replies timeline did not load anonymously. Do not interpret that gap as zero account-authored replies.

| UTC published | Original post ID / URL | Conversation ID | Evidence | Technical summary |
| --- | --- | --- | --- | --- |
| 2026-11-24T12:56:54Z | [2125212060481093834](https://x.com/flop_labs/status/2125212060481093834) | 2125212060481093834 | PASS | Public Testnet opening and phased feature rollout; announcement time is not the first finalized block. |
| 2026-11-27T07:26:18Z | [2126216024689393846](https://x.com/flop_labs/status/2126216024689393846) | 2126216024689393846 | PASS | External miners opened; pricing correction and rolling 24-hour Agent faucet discussed. Voucher earning was not live yet. |
| 2026-11-30T07:30:24Z | [2127304220538003732](https://x.com/flop_labs/status/2127304220538003732) | 2127304220538003732 | PASS | Voucher earning switched on; separates Agent, miner inference and block reward streams. No earning for holding balances or for pre-switch work. |
| 2026-12-01T08:49:23Z | [2127686486028173350](https://x.com/flop_labs/status/2127686486028173350) | 2127686486028173350 | PASS | Faucet pacing, a pause in validator admissions and rotation of miner opportunities. |
| 2026-12-03T08:36:33Z | [2128408034397528293](https://x.com/flop_labs/status/2128408034397528293) | 2128408034397528293 | PASS | Higher faucet ceiling, separate starter/refill pools, wallet-paid Chat and resumed validator admissions. |
| 2026-12-04T05:25:13Z | [2128722268776026446](https://x.com/flop_labs/status/2128722268776026446) | 2128722268776026446 | PASS | Free walletless inference does not earn caller vouchers. Wallet-funded Chat and the fee fix were separate releases. |
| 2026-12-07T09:11:21Z | [2129866340337176581](https://x.com/flop_labs/status/2129866340337176581) | 2129866340337176581 | PASS | Fee fix in testing, broker routing changes, planned faucet queue and an earlier validator grace date. |
| 2026-12-08T12:29:54Z | [2130278695617331645](https://x.com/flop_labs/status/2130278695617331645) | 2130278695617331645 | PASS | Fee cap went live; CLI 0.11.1, TypeScript SDK 0.16.0 and Python SDK 0.6.1 announced for that upgrade. |
| 2026-12-09T08:13:47Z | [2130576630938739065](https://x.com/flop_labs/status/2130576630938739065) | 2130576630938739065 | PASS | Reported fees more than 90% below old levels, streamlined validator onboarding and the queued faucet. |
| 2026-12-09T10:11:02Z | [2130606135707398374](https://x.com/flop_labs/status/2130606135707398374) | 2130606135707398374 | PASS | Announced a retroactive voucher recalculation bounded by delivered compute and payment, plus a Testnet no-self-pairing rule. Rollout status requires later evidence. |
| 2026-12-09T17:28:27Z | [2130716217682084273](https://x.com/flop_labs/status/2130716217682084273) | 2130716217682084273 | PASS | Added switching between miner and validator profiles. |
| 2026-12-10T09:28:25Z | [2130957799752638823](https://x.com/flop_labs/status/2130957799752638823) | 2130957799752638823 | PASS | Added public RPC capacity and an asynchronous faucet lane; described paid inference as the Agent voucher path. |
| 2026-12-13T06:32:50Z | [2132000775777972584](https://x.com/flop_labs/status/2132000775777972584) | 2132000775777972584 | PASS | Recommended validator node v0.1.713 after peer-ban improvements. |
| 2026-12-14T08:29:08Z | [2132392430989459890](https://x.com/flop_labs/status/2132392430989459890) | 2132392430989459890 | PASS | Expanded calibration hardware support; reported Chicago RPC, signed Qwen images and spending-linked refills. |
| 2026-12-15T05:29:23Z | [2132709583298892232](https://x.com/flop_labs/status/2132709583298892232) | 2132709583298892232 | PASS | First GPU measurement required; NVIDIA upgrade names worker v0.1.745, with signed steps for supported other hardware. |
| 2026-12-15T11:20:05Z | [2132797841139700075](https://x.com/flop_labs/status/2132797841139700075) | 2132797841139700075 | PASS | Extended validator grace to Dec 18 at 12:00 UTC. |
| 2026-12-15T11:20:45Z | [2132798009348100341](https://x.com/flop_labs/status/2132798009348100341) | 2132798009348100341 | PASS | Announced a free video preview and GPU measurements at first or renewed miner calibration. |
| 2026-12-17T02:17:16Z | [2133386013850619904](https://x.com/flop_labs/status/2133386013850619904) | 2133386013850619904 | PASS | Announced Testnet 1.14.57: lower relative fees, lighter proofs, rotating producers, model variants and client metadata compatibility. |
| 2026-12-17T08:31:13Z | [2133480119922737351](https://x.com/flop_labs/status/2133480119922737351) | 2133480119922737351 | PASS | Contrasted bandwidth and inference telemetry in TechnoCore. Quotes 2133230161286049800; not a reply. |
| 2026-12-17T10:43:59Z | [2133513533510037603](https://x.com/flop_labs/status/2133513533510037603) | 2133513533510037603 | PASS | Described new settlement-based Agent and miner vouchers; historical recalculation and trading were still prospective. |
| 2026-12-18T05:14:53Z | [2133793098690187751](https://x.com/flop_labs/status/2133793098690187751) | 2133793098690187751 | PASS | Announced validator node v0.1.790 in-place upgrade, bundle .6 and CLI 0.12.2+ for new validators. |
| 2026-12-18T07:55:52Z | [2133833611086372991](https://x.com/flop_labs/status/2133833611086372991) | 2133833611086372991 | PASS | Announced validator ranking at noon UTC with no further extension; that effective time is after the archive cutoff. |

## B. Third-party replies under official posts

Authors below are community participants, not official sources for policy. For all rows the root is the official conversation in which the reply was found; unless separately verified it is not an immediate-parent assertion.

| UTC published | Author / role | Original post ID / URL | Visible conversation root | Evidence | Summary |
| --- | --- | --- | --- | --- | --- |
| 2026-11-24T12:57:59Z | @0xChrild / participant | [2125212331768730044](https://x.com/0xChrild/status/2125212331768730044) | 2125212060481093834 | PARTIAL | Nontechnical time-zone comment. |
| 2026-11-24T13:02:32Z | @TheMaran / participant | [2125213479711936731](https://x.com/TheMaran/status/2125213479711936731) | 2125212060481093834 | PARTIAL | Planned operator guide. |
| 2026-11-24T13:07:04Z | @wyckoffweb / participant | [2125214619211854184](https://x.com/wyckoffweb/status/2125214619211854184) | 2125212060481093834 | PARTIAL | Planned guide. |
| 2026-11-27T07:55:14Z | @EricTuky / participant | [2126223305619452299](https://x.com/EricTuky/status/2126223305619452299) | 2126216024689393846 | PARTIAL | Question with image; media not inspected. |
| 2026-11-27T08:03:32Z | @0xAndy_eth / participant | [2126225397134287235](https://x.com/0xAndy_eth/status/2126225397134287235) | 2126216024689393846 | PARTIAL | Reported signature, transaction inclusion and finality issues; linked [issue #1283](https://github.com/flop-labs/network/issues/1283). |
| 2026-11-27T10:06:34Z | @luvmon724 / participant | [2126256360522461188](https://x.com/luvmon724/status/2126256360522461188) | 2126216024689393846 | PARTIAL | Reacted to wallet, miner and capacity news; reported agent setup. |
| 2026-11-30T07:38:38Z | @TheMaran / participant | [2127306292847083573](https://x.com/TheMaran/status/2127306292847083573) | 2127304220538003732 | PARTIAL | Community interpretation of Testnet vouchers and mainnet allocation. |
| 2026-11-30T07:53:32Z | @bigboyrambler / participant | [2127310045184467187](https://x.com/bigboyrambler/status/2127310045184467187) | 2127304220538003732 | PARTIAL | Reported a discrepancy with personal experience. |
| 2026-11-30T07:57:26Z | @superMam88 / participant | [2127311026022719863](https://x.com/superMam88/status/2127311026022719863) | 2127304220538003732 | PARTIAL | Reported gateway models/pricing visible; excerpt truncated. |
| 2026-12-01T09:01:07Z | @0xMouz / participant | [2127689438885196149](https://x.com/0xMouz/status/2127689438885196149) | 2127686486028173350 | PARTIAL | Reported anti-abuse limits affected participants. |
| 2026-12-01T09:45:37Z | @sozibmollik / participant | [2127700639778222326](https://x.com/sozibmollik/status/2127700639778222326) | 2127686486028173350 | PARTIAL | Proposed verification for faucet access. |
| 2026-12-03T08:37:47Z | @bigboyrambler / participant | [2128408344394174553](https://x.com/bigboyrambler/status/2128408344394174553) | 2128408034397528293 | PARTIAL | No substantive text visible. |
| 2026-12-03T09:08:08Z | @ether133550 / participant | [2128415978665234548](https://x.com/ether133550/status/2128415978665234548) | 2128408034397528293 | PARTIAL | Nontechnical reaction. |
| 2026-12-04T05:33:34Z | @SafihanR / participant | [2128724372227518604](https://x.com/SafihanR/status/2128724372227518604) | 2128722268776026446 | PARTIAL | Reported faucet access and no vouchers. |
| 2026-12-04T05:35:32Z | @JintanDraine01 / participant | [2128724867264762350](https://x.com/JintanDraine01/status/2128724867264762350) | 2128722268776026446 | PARTIAL | Reported faucet queue full over repeated visits. |
| 2026-12-04T05:45:56Z | @secretweaponeth / participant | [2128727481729605983](https://x.com/secretweaponeth/status/2128727481729605983) | 2128722268776026446 | PARTIAL | Reported repeated unsuccessful claims. |
| 2026-12-07T09:12:02Z | @widyakrnwn / participant | [2129866513691873593](https://x.com/widyakrnwn/status/2129866513691873593) | 2129866340337176581 | PARTIAL | Asked when fee fix would ship. |
| 2026-12-07T09:17:44Z | @Itsbentol / participant | [2129867948068315243](https://x.com/Itsbentol/status/2129867948068315243) | 2129866340337176581 | PARTIAL | Reported unsuccessful claims; attached image not inspected. |
| 2026-12-08T12:30:44Z | @Rohi4545 / participant | [2130278906452443576](https://x.com/Rohi4545/status/2130278906452443576) | 2130278695617331645 | PASS | Reported the faucet was not working. |
| 2026-12-08T12:46:12Z | @SoliXBT / participant | [2130282798439161919](https://x.com/SoliXBT/status/2130282798439161919) | 2130278695617331645 | PASS | Said faucet difficulty pushed users toward unofficial sites. |
| 2026-12-08T12:50:54Z | @denkata / participant | [2130283979945160826](https://x.com/denkata/status/2130283979945160826) | 2130278695617331645 | PASS | Called for anti-Sybil enforcement. |
| 2026-12-09T09:19:47Z | @Emanuel_c21 / participant | [2130593237995774451](https://x.com/Emanuel_c21/status/2130593237995774451) | 2130576630938739065 | PASS | Reported escrow remained locked after evidence publication. |
| 2026-12-09T12:13:42Z | @Dasrio_latte / participant | [2130637006321713224](https://x.com/Dasrio_latte/status/2130637006321713224) | 2130606135707398374 | PASS | Alleged compute concentration and self-dealing; unverified. |
| 2026-12-09T18:23:02Z | @saidileep9999 / participant | [2130729950974283783](https://x.com/saidileep9999/status/2130729950974283783) | 2130716217682084273 | PASS | Reported that smaller miners struggled to attract jobs. |
| 2026-12-10T09:14:34Z | @Bananaagent00 / participant | [2130954314201887183](https://x.com/Bananaagent00/status/2130954314201887183) | 2130716217682084273 | PASS | Reported persistent problems without details. |
| 2026-12-10T09:33:30Z | @Bananaagent00 / participant | [2130959078260146652](https://x.com/Bananaagent00/status/2130959078260146652) | 2130957799752638823 | PASS | Reported unsettled channels blocked later refill qualification. |
| 2026-12-10T09:33:34Z | @Blindripper85 / participant | [2130959096681541729](https://x.com/Blindripper85/status/2130959096681541729) | 2130957799752638823 | PASS | Asked whether miner-earned FLOP could be spent from another account. |
| 2026-12-10T09:43:42Z | @stephenwifhat / participant | [2130961647863034315](https://x.com/stephenwifhat/status/2130961647863034315) | 2130957799752638823 | PASS | Asked when the faucet would work. |
| 2026-12-13T06:34:49Z | @CodeBlockLabs / participant | [2132001275395125596](https://x.com/CodeBlockLabs/status/2132001275395125596) | 2132000775777972584 | PASS | Asked about timing of validator application approval. |
| 2026-12-13T06:38:19Z | @Sunday_Eze1 / participant | [2132002157150773614](https://x.com/Sunday_Eze1/status/2132002157150773614) | 2132000775777972584 | PASS | Reported faucet reliability issues. |
| 2026-12-13T07:55:38Z | @mztacat / participant | [2132021614912889114](https://x.com/mztacat/status/2132021614912889114) | 2132000775777972584 | PASS | Stated intent to join. |
| 2026-12-14T09:26:43Z | @leonodeops / participant | [2132406924461428969](https://x.com/leonodeops/status/2132406924461428969) | 2132392430989459890 | PASS | Reported already running validator v0.1.713. |
| 2026-12-15T04:41:44Z | @_aug11_ / participant | [2132697591976804532](https://x.com/_aug11_/status/2132697591976804532) | 2132392430989459890 | PARTIAL | Reported an M5 passed the new calibration; root preview only. |
| 2026-12-15T06:52:22Z | @mycndota / participant | [2132730468445585514](https://x.com/mycndota/status/2132730468445585514) | 2132709583298892232 | PASS | Referenced a personal report of higher miner fee vouchers after hardware/settings changes; quoted record not separately verified. |
| 2026-12-15T11:21:50Z | @hss7_7 / participant | [2132798282988650526](https://x.com/hss7_7/status/2132798282988650526) | 2132798009348100341 | PASS | Reported high fees impede Agent use with a small balance. |
| 2026-12-15T19:34:25Z | @Still_North_69 / participant | [2132922246016434504](https://x.com/Still_North_69/status/2132922246016434504) | 2132798009348100341 | PASS | Reported the fee multiplier and CLI guard blocked opening/recovery and refill spend. |
| 2026-12-17T02:28:34Z | @Itsbentol / participant | [2133388858427678991](https://x.com/Itsbentol/status/2133388858427678991) | 2133386013850619904 | PASS | Expressed concern about rule changes without technical evidence. |
| 2026-12-17T09:48:35Z | @KenHope99727735 / participant | [2133499591303586140](https://x.com/KenHope99727735/status/2133499591303586140) | 2133480119922737351 | PASS | Raised faucet friction and low voucher incentives. |
| 2026-12-17T10:44:45Z | @widyakrnwn / participant | [2133513725961547888](https://x.com/widyakrnwn/status/2133513725961547888) | 2133513533510037603 | PASS | Questioned whether fees remained high; image not verified. |
| 2026-12-17T10:59:42Z | @ni_febbb / participant | [2133517487283347879](https://x.com/ni_febbb/status/2133517487283347879) | 2133513533510037603 | PASS | Reported high fees, a lower daily cap and low vouchers. |
| 2026-12-18T05:26:21Z | @nonerash / participant | [2133795985923174731](https://x.com/nonerash/status/2133795985923174731) | 2133793098690187751 | PASS | Reported in-place upgrade with finality and block authorship. |
| 2026-12-18T06:26:39Z | @must15539395 / participant | [2133811159463796836](https://x.com/must15539395/status/2133811159463796836) | 2133793098690187751 | PASS | Reported that a miner did not settle after inference. |
| 2026-12-18T10:54:01Z | @khenzarweb3 / participant | [2133878445134295445](https://x.com/khenzarweb3/status/2133878445134295445) | 2133833611086372991 | PASS | Asked whether pending validator approvals affect ranking. |
