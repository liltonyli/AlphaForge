# Milestone 3 — U2/U3/U4/U6 compatibility readiness

Review date: 2026-11-10 (America/Los_Angeles). Paper Execution: **NO-GO**.

## Current milestone status — closed for compatibility only

The first authorized real collection is complete: exit 0 /
COMPATIBILITY_CHECKED, with Account identity/request, unfiltered OPEN Orders
scope/pagination, Positions, SPY Asset, explicitly selected IEX Quote, Paper Clock
and Bridge checks PASS. Readiness is **BLOCKED**. Actual findings are
`non_atomic_collection_not_accepted`, `quotation_not_eligible`,
`required_evidence_missing`, `session_observation_time_ambiguous`, and
`session_or_deadline_not_eligible`. Missing-evidence subjects are asset, fees,
funds, local, quotation and session. Authorization, reconciliation and atomicity
remain false; evidence remains IMPORTED_UNVERIFIED. This closes compatibility
discovery, not financial completeness, SIP entitlement or execution readiness.

Runtime source was `756e91d0bcba4cdfd557ec9cb756fc828feafb14`. Its tracked tree
and expected main `ec4cb74911978b9b06e59b663a8c5378cd245044` both equal
`77a6bf940a4b6d046c73487355cff83959101e92`. The exact merge SHA was not executed
or tested. The local documentation closure uses a dedicated branch from the
already fetched expected main; no new remote-tip query is part of closure.

The actual sanitized output and command are retained under **First real Paper
GET collection — IEX compatibility checked** below. Exact counts, optional
Account field presence, individual Asset currency/price_increment presence and
nonempty/tied-time pagination cases were not established by that output. An
acquisition PASS plus missing readiness evidence does not identify a specific
absent field. No actual schema rejection or HTTP failure was reported.

All preceding preflight blockers are historical: the operator subsequently
confirmed Paper credential context, provider was corrected, a fresh bounded
assessment was validated and IEX explicitly selected because SIP was unconfirmed.
The pre-GET matrix and question/acceptance-plan sections below are retained as
the original offline baseline, not current claims that no GET has occurred or
instructions to repeat it. Private assessment deadlines are historical; they
must not be reused as current authorization. The single-collection authorization
has been exercised. **No further Alpaca request is authorized.**

Closure performs documentation/source review and a local documentation commit
only. No additional request, retry, credential/identity access, raw response
handling, trading database access, execution activation, order action, security
change, push or PR. Earlier credentials were loaded solely by the approved CLI
without disclosure. Prior verified records and the 116-test evidence are retained.

## Review boundary and conclusion

The original review and 116-test selection ran at local HEAD
`756e91d0bcba4cdfd557ec9cb756fc828feafb14`, initially with a clean worktree.
At that time the expected merge commit was unavailable locally. During subsequent
baseline reconciliation, a successful `git fetch origin` confirmed `origin/main`
at the expected `ec4cb74911978b9b06e59b663a8c5378cd245044` (merge PR #38).
Both commits have the identical tracked tree
`77a6bf940a4b6d046c73487355cff83959101e92`; `git diff --stat` between them is
empty. This establishes complete tracked source/test/config/lock/document content
equivalence. The exact merge SHA was **not tested**; the existing 116-test evidence
is from the reviewed SHA and applies to identical source content. No tests were
repeated because no material difference was found. Local HEAD was not moved.

Before fetch, both uncommitted Milestone 3 documents were copied to
`/private/tmp/alphaforge-m3-reconciliation/`. Fetch left their bytes unchanged:
report SHA-256 `dff32d2a0f828fcaa1ad3dd33544aacb59090bd23c50c29c186ee7c019eb12db`;
progress SHA-256 `9e57c7bbc3d9bda85684b47cb75c0be6772560f910cf3ecde9f62ea56921bde5`.
These are pre-reconciliation hashes, not hashes of this subsequently corrected
report. Initial sandbox fetch failed to write `.git/FETCH_HEAD`; approved fetch
succeeded. No reset, checkout, stash, overwrite, discard, commit or push occurred.

Existing code is sufficient for bounded, fail-closed compatibility discovery.
No production correction or new PR is recommended for this milestone. Positive
readiness remains blocked by U6 asset evidence and clock semantics, unknown SIP
entitlement, U4 policy applicability, and unresolved U1. These are distinct from
successful parsing or successful GET transport. U5/U7 architecture and suites
were not reopened. Phase 2, implementation, execution and spending approval are
not inferred.

In the tables, **blocking** means unresolved for positive readiness/execution;
it does not prohibit a separately authorized bounded GET compatibility probe.
**Non-blocking** means no demonstrated implementation defect in the reviewed
offline behavior, not actual account compatibility.

## Compatibility matrix

Historical pre-collection matrix; current actual-response evidence is recorded in
the completed collection section and current status above. Preserve its original
unknowns as the original review record, not as a denial of later observed checks.

Paths below are relative to `src/alphaforge/paper/`. Test paths are under `tests/`.
Official contracts describe the service; only later authorized observations can
describe the selected account. Source hashes bind content, not authority.

| Item / source and function | Documented external contract | Existing synthetic coverage | Offline acceptance | Remaining uncertainty / separately authorized GET acceptance | Classification / minimal correction |
| --- | --- | --- | --- | --- | --- |
| U2 identity: `paper_identity.py`: `load_identity`, `publish_identity`; `readonly_bootstrap.py`: `main` | Paper uses its own keys and `https://paper-api.alpaca.markets`; account has ID and account number. [Paper](https://docs.alpaca.markets/us/docs/paper-trading), [Account](https://docs.alpaca.markets/us/reference/getaccount-1) | `test_paper_identity.py`: `test_success_private_pin_and_explicit_cleanup`, `test_bad_identities_and_sensitive_payload_never_publish`, `test_existing_pin_preserved_and_no_second_get`, `test_real_discovery_transport_uses_one_fixed_tls_get` | Default does not load credentials; exact host; operator account-number match before exclusive private UUID publication; mismatch rejects; no secret/number in output. | Actual key/account mapping UNKNOWN. If discovery is separately authorized, one account GET must match the privately entered Paper Dashboard number and return a nonzero UUID. Existing pin must not be overwritten. Pin inspection/discovery was not performed in this review. | **Blocking identity prerequisite**; parser and local safeguards non-blocking. No correction. Bootstrap writes a local pin, so its authorization must explicitly include that side effect. |
| U2 account: `alpaca_readonly.py`: `_account`, `read_account`; `readonly_models.py`: `AccountView`; `readiness.py`: `assess_readiness` | Account exposes status, currency, cash/buying power, blocking flags, optional transfer/fee/adjustment fields. Account creation/balance dates are not an atomic observation timestamp. [Account](https://docs.alpaca.markets/us/reference/getaccount-1) | `test_alpaca_readonly.py`: `test_account_exact_decimal_restrictions_and_metadata`, `test_missing_fields_are_not_zero_defaults`, `test_restrictions_observed_without_authorizing_orders`; `test_readiness.py`: `test_all_account_restrictions_block_narrow_scope` | Exact Decimal values; required flags must be booleans; wrong UUID/currency/unknown status rejects. Readiness requires ACTIVE and all four restriction flags false, including transfers blocked (a stricter local policy). Optional absence remains None. UTC acquisition bounds are local retrieval times. | Real status/field availability and restrictions UNKNOWN. Later GET must parse exact expected UUID, USD and all required fields; any non-ACTIVE/restriction prevents positive readiness. `created_at`, `balance_asof`, cash, margin multiplier and buying power cannot establish settled cash or exhaustive liabilities (U1). | **Blocking until observed**; no demonstrated parser defect. No correction or extra account-field expansion needed for this profile. |
| U2 provenance: `alpaca_readonly.py`: `PaperHTTPTransport.get`, `_get_https`; `live_get_session.py`: `SingleMacPaperGETSession.collect`, `consume`, `_verify`; `get_provenance.py`: `assess_get_provenance` | TLS origins and authentication are documented; no documented account-wide snapshot token or authenticated local policy issuer. `get_provenance` is a synthetic recovery consistency boundary, not a production authority. | `test_alpaca_readonly.py`: `test_https_transport_exact_origin_tls_timeouts_and_no_redirect`; `test_get_compatibility.py`: `test_exact_open_wire_scope_and_missing_evidence`; inspected `test_live_get_market_session.py`: `test_six_scopes_share_one_owned_handle_and_existing_bridge` | Fixed origins, GET only, no redirects/retries; bounded responses; original bytes/requests/acquisition intervals bound to receipts. Imported claims stay IMPORTED_UNVERIFIED; hashes, labels and receipt replay do not authenticate policy or settlement. | Later run must retain exact request scope and UTC/monotonic intervals through the owned collector. Successful GET does not implement a provenance registry, authenticate reviewer approval, or close U1/U5. | **Blocking for execution provenance**, non-blocking for compatibility discovery. No authority upgrade or architecture change. |
| U3 orders: `readonly_models.py`: `ReadRequest.parameters`; `alpaca_readonly.py`: `_order`, `read_orders`; `get_compatibility.py`: `check_compatibility`; `live_get_session.py`: `_read` | `status=open`, asc order by submission time, limit <=500, `nested=false`; exclusive `after_order_id`, not combined with after/until or before ID. [Orders](https://docs.alpaca.markets/us/reference/getallorders-1) | `test_alpaca_readonly.py`: `test_id_pagination_retains_tied_submission_times_and_exact_values`, `test_exact_full_page_requires_another_page_even_when_empty`, `test_broken_pagination`, `test_page_budget_exhaustion_is_not_complete`; `test_get_compatibility.py`: `test_exact_open_wire_scope_and_missing_evidence`, `test_page_two_failure_never_becomes_complete` | Unfiltered OPEN: omit symbols, side, asset_class and date bounds. Duplicate order/client IDs, backwards submission times, unsupported shapes/statuses, page failures/budget exhaustion reject; exact full page requires another page. | Real cursor behavior at equal timestamps, server ordering, mutable OPEN membership and actual lifecycle/nullability remain unverified. Empty account cannot verify nonempty pagination. Later GET must exhaust naturally, validate every row and cursor transition; any OPEN order blocks narrow readiness. No orders may be created to manufacture test coverage. | **Blocking runtime completeness question**; documented ID cursor exists, so no speculative pagination rewrite. Unsupported bracket/OCO/OTO, notional, foreign-universe, option/crypto orders must fail closed; `nested=false` does not make them simple orders. |
| U3 positions/currentness: `alpaca_readonly.py`: `_position`, `read_positions`; `readiness.py`: `assess_readiness`, `readiness_is_current` | `/v2/positions` returns current open positions, not closed-position history. Separate requests are not an atomic portfolio cut. [Positions](https://docs.alpaca.markets/us/reference/getallopenpositions) | `test_alpaca_readonly.py`: `test_duplicate_positions_and_wrong_account_at_end_fail`, `test_observation_interval_records_endpoint_changes_without_claiming_atomicity`; `test_readiness.py`: `test_changed_brackets_and_non_atomic_policy`, `test_stale_acquisition_is_measured_from_start`; `test_get_compatibility.py`: `test_stale_and_changed_capture_blocks` | Both collection brackets must match the account hash required by Readiness; wrong IDs, duplicates, unsupported shorts/assets reject. Max age starts at acquisition start; bounded collection span/deadline/exclusive expiry apply. Exact inputs are reassessed for currentness. | Later GET must return an actual positions list and valid account brackets. Positive readiness requires empty positions and OPEN orders, explicit `accept_quiescent_non_atomic`, and fresh complete observations. Same account hashes cannot exclude changes in orders/positions, intervening activity, or change-and-revert. Quiescence needs an operating policy; GET cannot prove exclusive account control. | **Blocking until observed/policy accepted**. Repeated hashes are consistency checks only. No atomicity fix or repeated-hash promotion. |
| U4 six categories: `financial_evidence.py`: `FeeCategory`, `FeeRule`, `FeePolicy`, `validate_fees` | Official sources support fee applicability and some charging/rounding rules, not a universal six-category zero schedule. Paper does not simulate regulatory fees. See detailed table below. | `test_financial_evidence.py`: `test_every_category_must_be_explicit`, `test_missing_rate_or_basis_is_incomplete_not_an_invented_zero`, `test_no_down_rounding_or_arbitrary_buffer`, `test_budget_and_per_category_rounding`, `test_review_must_be_separate_current_and_exact`, `test_fees_missing_and_legacy_zero_claim_are_not_a_default` | Exactly six unique categories, nonnegative Decimal coefficients, rationale, complete scope, effective/expiry times, exact account/context/review binding. Each affine category is rounded upward to cents; sum must equal declared upper bound and fit full intent fee budget. No discretionary buffer or accrued-fee substitution. | Account program, routing, Paper-vs-live model choice, authoritative approval and completeness remain UNKNOWN. GET account/activities cannot approve prospective fee policy or prove that unsupported categories are zero. | **Blocking financial-policy decision**, not a reason to rewrite validator. Keep UNKNOWN until operator-approved, attributable policy fits supported model. |
| U6 SIP quote: `market_evidence.py`: `MarketRequest.parameters`, `MarketEvidenceClient._read`; `readiness.py`: `assess_readiness` | Latest quote endpoint supports explicit `feed=sip&currency=USD`; SIP covers all US exchanges, IEX one exchange, delayed SIP is 15 minutes delayed. Default feed depends on subscription. [Quote](https://docs.alpaca.markets/us/reference/stocklatestquotesingle-1), [Plans](https://docs.alpaca.markets/us/docs/about-market-data-api) | `test_market_evidence.py`: `test_feed_is_never_upgraded`, `test_quote_exact_decimal_and_original_nanoseconds`, `test_http_failures_no_retry_or_feed_fallback`, `test_stale_quote_is_blocked_by_existing_readiness` | Fixed data origin; explicit SIP, no fallback on 403; positive bid/ask, valid timestamp and unadjusted current-price basis. Readiness also requires bid <= ask, freshness, quote no earlier than regular open, acquisition-time compatibility and local ask/premium risk limits. Feed/currency omissions in response use the explicit request contract, not a fabricated response echo. | Entitlement UNKNOWN: Basic/Paper-only access does not establish SIP. Later GET must succeed for explicitly requested SIP with usable fresh quote and the approved same credential scope. A 403 or stale/zero-sided quote cannot pass. No purchase/upgrade is authorized. | **Blocking entitlement and freshness**. No IEX/delayed substitution. No new provider needed for discovery. |
| U6 Asset: `market_evidence.py`: `MarketEvidenceClient._read`; `readiness.py`: `assess_readiness` | Asset documents ID, symbol, us_equity class, active status and tradable flag. Its schema does not guarantee equity currency, and labels price_increment crypto-only. [Asset](https://docs.alpaca.markets/us/reference/get-v2-assets-symbol_or_asset_id), [Asset schema](https://docs.alpaca.markets/us/reference/get-v2-assets-1) | `test_market_evidence.py`: `test_asset_exact_mapping_no_currency_or_tick_inference`, `test_actual_asset_shape_missing_fields_reaches_readiness`, `test_known_asset_restrictions_reach_readiness` | Missing currency/tick remain missing and readiness INDETERMINATE; supplied bad status/class/tradability blocks. Exact symbol/ID and on-tick limit are required. Marginable/shortable/fractionable are not requirements of the initial whole-share long BUY profile. | A real GET can confirm actual field availability, not make optional/crypto-only fields a stable equity contract. Current direct mapping cannot be expected to establish all required equity evidence. Asset `tradable` alone does not guarantee account/order acceptance or absence of a trading halt. | **Demonstrated contract gap blocking positive readiness**, safe behavior for discovery. Future minimal correction: separately sourced, versioned USD and equity price-precision policy evidence; do not inject defaults into provider output. No implementation now. |
| U6 Clock/calendar: `market_evidence.py`: `_session`, `_read`; `live_get_session.py`: `_market_client`; `readiness.py`: `assess_readiness` | Trading Clock documents current market timestamp/open flag/next open/close. It does not guarantee synchronization to this Mac. [Trading Clock](https://docs.alpaca.markets/us/v1.4.2/reference/getclock-1) | `test_market_evidence.py`: `test_clock_skew_does_not_become_verified`, `test_authored_calendar_examples`, `test_collection_across_session_boundaries_is_not_ready`; `test_readiness.py`: `test_missing_or_unverified_session_time_cannot_borrow_evaluation_time`, `test_xnys_calendar_dst_early_close_holiday_and_weekend` | XNYS regular session/NY date, DST/holiday/early close and next boundaries checked. Open flag must agree; session observation must lie inside acquisition interval under accepted UTC basis; quote/session age and close buffer/deadline checked. Boundary-crossing captures stay ambiguous. | Later GET must match XNYS and demonstrate bounded timing for that observation. This alone cannot prove general clock synchronization. Owned session deliberately constructs market client with UNVERIFIED basis; CLI clock-basis assertion does not authenticate it. | **Blocking time-basis requirement** even if GET parses. Keep UNVERIFIED. Before future positive readiness, approve/justify clock basis and bounded skew, then make only any demonstrated narrow integration change. |

## Independent U6 schema and evidence reconciliation

Rechecked the official US Trading API [single-Asset response schema](https://docs.alpaca.markets/us/reference/get-v2-assets-symbol_or_asset_id)
independently during baseline reconciliation. It marks `price_increment` as
crypto-only and does not list `currency` among the Asset response properties.
Therefore neither is a guaranteed US-equity Asset field. A generic example that
includes `price_increment` does not override its field applicability. This is a
documented-contract finding, not an observation of the user's Paper account.

Existing missing-field behavior is exact and intentional:

- `MarketEvidenceClient._read` uses `data.get("currency")` and
  `_optional_number(data.get("price_increment"))`; absence becomes None.
- `AssetEvidence.__post_init__` permits these optional missing values; acquisition
  can succeed without fabricating them.
- `assess_readiness` requires both. Missing either adds asset MISSING /
  INDETERMINATE, so the assessment cannot be READY. Overall outcome can instead be
  BLOCKED or ERROR if another finding has higher precedence. A supplied non-USD
  currency blocks; a supplied positive increment must divide the intent limit.
- Existing `test_actual_asset_shape_missing_fields_reaches_readiness` parametrizes
  both missing fields and is included in the original 116-test selection.
  `test_asset_exact_mapping_no_currency_or_tick_inference` was inspected; no new
  run is claimed. The compatibility matrix above is preserved unchanged.

Authoritative information exists outside this Asset response, but information
availability and a supported end-to-end evidence path are different questions:

| Requirement | Supported official information | What the existing path can establish / minimum remaining work |
| --- | --- | --- |
| Equity limit-price precision | [Alpaca order rules](https://docs.alpaca.markets/us/docs/orders-at-alpaca) specify at most two decimal places for limit prices >= USD 1, four below USD 1; the whole-quantity table is explicitly USD. | This can support a versioned, request-specific broker price-grid policy after scope/currentness review. Decimal precision is not proof of the exchange's minimum symbol tick or its future stability. Do not infer a tick from quote decimals. A single scalar increment is valid only for the bound price regime and supported order profile. |
| Quote currency | [Latest Quote contract](https://docs.alpaca.markets/us/reference/stocklatestquotesingle-1) defines an explicit ISO 4217 currency parameter; current client requests USD. | Establishes denomination of the requested quote, not a missing Asset response property or the selected account's execution currency. Keep request contract and raw Asset output separate. |
| Account/order currency | Account currency is checked separately; official order documentation has a whole-quantity USD profile. [LCT documentation](https://docs.alpaca.markets/us/docs/local-currency-trading-lct) also permits local-currency equity workflows. | Bind actual USD account/program and exact USD order profile to the policy. `us_equity`, a US exchange, or a USD quote alone is insufficient to establish that the account/order is outside LCT or other programs. Actual account compatibility remains UNKNOWN. |
| Market session / quote quality | Existing Clock/XNYS and SIP quotation checks already have evidence types and transport paths. | They do not supply Asset currency/tick. Preserve SIP, freshness, calendar and clock-basis requirements independently. |

The pure `AssetEvidence` type can represent explicit USD and a justified increment,
but that is only claim consistency. `assess_readiness` expects its stamp at the
Alpaca Asset origin; there is no supported per-field secondary-source composition
in this reviewed mapping. `SingleMacPaperGETSession._verify` replays original
responses and rejects a replaced projection (`expected_market ==
self._market_captures`). Merely filling an `AssetEvidence` or retaining the raw
Asset hash after adding policy values would misstate provenance and cannot close
this gap. IMPORTED_UNVERIFIED remains unverified even if such values pass the pure
assessor.

Thus official order/currency contracts are candidate authoritative **inputs** for
a future narrow integration, not an already supported way to make this collector
READY. No production change is needed for the present GET discovery plan. Before
positive readiness, minimally define and approve the exact currency and broker
price-grid semantics, scope, effective version and source bindings; if the real
Asset response lacks the fields, separately authorize only a narrow mapping and
provenance-contract adjustment using those inputs. Preserve raw provider output,
missing-data rejection and the existing safety checks. No new architecture,
default USD/tick, invented raw field, or safety reduction is proposed. Whether
that narrow change is sufficient remains contingent on accepted evidence and the
independent SIP, clock, fees, funding and provenance blockers.

## U4 applicability decision, category by category

Sources consulted: [brokerage fee schedule, October 12, 2026 revision](https://files.alpaca.markets/disclosures/library/BrokFeeSched.pdf),
[regulatory charging mechanics](https://docs.alpaca.markets/us/docs/regulatory-fees),
and [Paper simulation limits](https://docs.alpaca.markets/us/docs/paper-trading).
Rates below describe documentation at review time, not an approved local schedule.

| Category | Documented support | Required policy / remaining UNKNOWN |
| --- | --- | --- |
| COMMISSION | Schedule describes general commission-free service with program/routing/non-retail/partner exceptions. | Direct-retail standard routing and exceptions must be independently established. A zero requires an applicability rationale, not a marketing assumption. |
| SEC | Schedule lists equity sells only, rate 0.0000206 of trade value. | Initial BUY scope can justify inapplicability only in an approved policy. Do not generalize to later SELL support. |
| TAF | Schedule lists sells only and currently prints zero per share. | BUY inapplicability is distinct from adopting a dated zero rate. Reconfirm effective schedule/applicability before future use. |
| CAT | Schedule lists equity buys and sells, 0.000003 per executed equivalent share for NMS equities. | Decide whether local Paper policy models live-like fees despite the simulator exclusion. BUY does not imply zero CAT. |
| ROUTING | Elite routing can introduce commissions and pass-through fees/rebates. | Standard route applicability/exclusions need evidence. Contingent routing, rebates and tiers are outside the existing affine model; retain unsupported status. |
| OTHER | Schedule contains additional service charges; it does not certify this catch-all is empty. | Explicit exhaustive scoped rationale and approval required. No arbitrary safety buffer; unknown extras block. Existing liabilities remain U1, separate from prospective order fees. |

Official regulatory documentation describes intraday accrual, EOD account charging
and upward currency-precision rounding. That supports conservative rounding in
principle, but does not establish the exact local `daily_account_category_ceiling_cent`
aggregation for every category, every account or partial-fill pattern. Operator
policy must justify a conservative bound for the first-order profile, including
partial fills and date scope; per-fill minima, tier changes and contingent charges
cannot silently pass as supported. Policy source/reviewer identities remain
unverified even when the existing structural validator reports consistency.

## Minimum future real-Paper acceptance plan (not authorized here)

Historical plan written before the one-time collection. That collection has now
completed; remaining or expanded cases require renewed authorization. No action
in this section is newly authorized by milestone closure.

1. Baseline reconciliation is complete: fetched expected `origin/main` and reviewed
   HEAD have identical tracked trees. Preserve the distinction between content
   equivalence and exact-merge-SHA testing, unresolved U1 and NO-GO.
2. Before requesting network authorization, identify the target Paper account,
   existing key scope and existing SIP entitlement without loading credentials
   into this review. Approve precise fee applicability/model semantics and the
   non-atomic operating policy. Identify sources for missing equity currency/tick
   evidence and clock basis. Do not buy services to satisfy SIP.
3. Obtain separate explicit authorization for fixed-origin GET-only access,
   symbols, maximum pages/requests, retention and any identity-pin creation.
   Bootstrap, if needed, is one account GET and an explicit local pin publication.
   With a valid pin, the existing first-symbol collector performs: account;
   account/orders pages/account; account/positions/account; Asset; SIP Quote;
   Clock. For k order pages this is k+9 GETs (10 when k=1), across only the Paper
   and Market Data origins. No activity calls are needed to answer these scoped
   compatibility questions; activity reads would need additional scope and cannot
   close U1 by themselves.
4. Use SPY for the minimum first observation, during a stable XNYS regular
   session away from open/close. Record actual commit, software/calendar versions,
   UTC acquisition bounds, monotonic durations, exact query/feed, body hashes,
   page counts, and safe result categories; retain private responses only under
   explicitly approved handling outside Git. Inspect with the existing collector;
   do not change client behavior or retry/fallback after a failed read.
5. Accept transport/schema compatibility only if all scoped requests succeed,
   expected identity matches, unfiltered traversal naturally ends, no duplicate or
   unsupported record is hidden, brackets/currentness checks pass, and market
   mapping preserves missing/unknown values. Classify each result separately as
   observed compatible, incompatible, or not exercised. A 200 with missing asset
   fields or unverified clock can establish successful acquisition while readiness
   remains INDETERMINATE. COMPATIBILITY_CHECKED is not positive readiness.
6. If the existing account already has multiple supported OPEN orders, an
   expressly approved smaller page size can exercise ID continuation without any
   order writes. If none exist, record runtime nonempty/tied-time pagination and
   lifecycle shapes as NOT EXERCISED; do not manufacture them. Nonempty orders or
   positions block the initial readiness profile. General cursor stability under
   concurrent changes is not proved by any single successful traversal.
7. Only if universe-wide compatibility is required, repeat Asset/SIP Quote for
   QQQ, NVDA, AMD and MSFT under expanded authorization and fresh account/session
   bounds. Existing market client is single-symbol; one SPY result proves nothing
   about those symbols. Avoid building a new multi-symbol collector for this task.

Stop at the first failed required read. Do not POST/PATCH/DELETE, create orders,
cancel/reset/fund an account, access a trading database, upgrade a subscription,
or promote hashes/reviewer claims into authority. A later GET cannot settle fee
policy approval, account-wide atomicity, U1 liabilities, or execution authorization.
Only a demonstrated incompatibility should trigger a separately scoped minimal
implementation proposal. No new PR is recommended now.

## Exact remaining real-GET questions

Historical pre-collection questions: the completed collection answered bounded
transport/parser questions, but its sanitized output did not resolve every
field-level, lifecycle or entitlement question. Use its result table below for
the current classification; baseline tree comparison alone answers none of them.

| Scope | Question and acceptance boundary |
| --- | --- |
| U2 account | Do the approved Paper credentials resolve to the expected Dashboard account/UUID, USD currency, ACTIVE status and all four false restriction flags? Are required financial fields parseable and optional fields present or explicitly absent? No settlement/liability inference. |
| U3 orders | Does unfiltered OPEN/asc/nested=false traversal honor the documented limit and exclusive ID continuation, including any existing tied timestamps? Does it terminate naturally with no duplicate IDs, unsupported shape or hidden error? Empty accounts leave nonempty/cursor/lifecycle cases NOT EXERCISED. |
| U3 positions/brackets | Is the returned current positions list complete and parseable, with duplicate/unsupported rows rejected and expected identity at each bracket? Do required account hashes and acquisition/currentness bounds agree? Empty orders/positions are required for narrow readiness; no account-wide atomicity claim. |
| U6 Asset | For each expressly authorized symbol, what ID/class/status/tradable values are returned, and are currency/price_increment actually present? Preserve absence; a one-time extra field is not a stable documented equity guarantee. |
| U6 SIP/Clock | Does explicit SIP/USD return 200 with usable positive, uncrossed, fresh quote and correct symbol, without fallback? Does the Paper Clock match XNYS regular-session/next-boundary semantics and the recorded timing bounds? Field timestamps alone do not establish synchronized clocks. |
| U4 limits | Account GET can expose existing fee-related fields, but cannot establish the six prospective categories' applicability, complete upper bound or authenticated policy approval. Those remain policy/evidence decisions, not GET pass conditions. |

The minimum change now is documentation reconciliation only. After separately
authorized observations, propose a code change only for a demonstrated need.
The already documented absent-field gap may require narrow evidence mapping for
positive readiness; it does not justify weakening the current discovery checks.

## Actual focused verification

Reused existing tests to verify the precise documented-boundary findings; no new
tests or fixtures were added. uv 0.13.7; Python 3.12.16. Six imported reviewed
modules (readonly, identity, compatibility, market, readiness and financial
evidence) were checked byte-for-byte against repository source and all matched.
Committed lock SHA-256:
`5dd1dfa936880b38d380af35b14f1f7e7c5657b055c868ea1a78398bdfc6da57`.

```sh
UV_CACHE_DIR=/private/tmp/alphaforge-m3-uv-cache uv run --offline --no-sync python -m pytest -q -p no:cacheprovider tests/test_alpaca_readonly.py tests/test_paper_identity.py tests/test_get_compatibility.py tests/test_market_evidence.py tests/test_readiness.py tests/test_financial_evidence.py -k 'account_exact_decimal or restrictions_observed or missing_fields_are_not_zero or success_private_pin or bad_identities or id_pagination or exact_full_page or broken_pagination or page_budget_exhaustion or duplicate_positions or exact_open_wire or page_two_failure or stale_and_changed or changed_brackets or stale_acquisition or actual_asset_shape or feed_is_never_upgraded or clock_skew or authored_calendar or http_failures_no_retry_or_feed_fallback or every_category_must_be_explicit or missing_rate_or_basis or no_down_rounding or budget_and_per_category_rounding or review_must_be_separate or fees_missing_and_legacy_zero' --junitxml=/private/tmp/alphaforge-m3-focused.xml
```

JUnit result: **116 passed; 0 failures, 0 errors, 0 skipped; 1.408 seconds**.
Temporary report SHA-256:
`431e1ef5a7485a0c06b580e936bee02e152c46ef9cf68c74d1755eabd438b719`.
Other referenced cases were inspected, not rerun. U5/U7 suites, full pytest and
Ruff were not run. No credentials, `.env`, identity file contents, real trading
database, real Alpaca GET/POST, orders, paid service, commit, push, PR or merge.
All 39 distinct referenced test-function names resolve; Markdown fences and
`git diff --check` passed. Official public documentation was browsed. Spending: USD 0. No collaborator
approval is claimed. Documentation changes only.

## First authorized Paper collection — offline preflight stopped

Historical attempt, superseded by the completed one-time collection below.

Date: 2026-11-10 (America/Los_Angeles). **No real GET collection was attempted.**
Authorization was not exercised: zero Alpaca requests, zero completed requests in
every endpoint class. No network failure or actual Paper schema mismatch is claimed.

Exact executed source: `756e91d0bcba4cdfd557ec9cb756fc828feafb14`.
Local `origin/main` remains expected `ec4cb74911978b9b06e59b663a8c5378cd245044`;
both recorded tree IDs are `77a6bf940a4b6d046c73487355cff83959101e92`.
No fetch was needed or performed during this preflight. Worktree initially had
only modified PROGRESS and this untracked report. Both were copied and compared
byte-for-byte in `/private/tmp/alphaforge-first-get-preflight-t4tcxe9f/` before
any documentation changes in this attempt.

Installed environment: uv 0.13.7, Python 3.12.16; all 87 imported package source
files match repository source. `uv pip check --python .venv/bin/python` (with
temporary UV_CACHE_DIR) reported 41 compatible packages. No sync/install/tests.
The committed lock hash remains the value recorded above.

Actual default-offline invocation (exit 0):

```sh
UV_CACHE_DIR=/private/tmp/alphaforge-m3-uv-cache uv run --offline --no-sync python -m alphaforge.paper.get_compatibility
```

It returned OFFLINE / DRY_RUN, INDETERMINATE readiness, endpoint checks NOT_RUN,
and false trading_authorized/reconciled/atomic. Source inspection confirms this
branch returns before identity/assessment/credential loading or HTTP. Auxiliary
Python preflight checks explicitly trapped socket connections.

| Preflight check | Sanitized result / evidence status |
| --- | --- |
| CLI and bounded transport | **Verified offline only.** Fixed Paper/data origins; owned-session path; default connect/read timeouts 3/10 seconds, 2 MiB response cap, page size 500 and at most 10 pages; no redirects, retries or alternate feed. CLI passes no activity_after, so no Activities collection. |
| Identity pin | **Verified offline only.** Existing directory owner matches, mode 0700, no symlink; pin regular file owner matches, mode 0600, no symlink; existing `load_identity()` succeeds, including its ignore/schema/UUID/link checks. No ID or file contents displayed. This does not verify the real key/account mapping. |
| Credential loader | **Verified offline only.** Existing approved `load_credentials` function is available and inspected; `.env` exists, is regular/non-symlink and owner-matching. No credential loader invocation, secret read/copy/display, or credentials change. File metadata mode was 0644; no policy change or permission repair performed. |
| Paper credential intent | **Unknown; prerequisite not independently established.** Loader accepts named key/secret assignments but does not authenticate Paper-vs-Live provenance. Existing local pin and fixed Paper origin cannot prove where the current credential pair was generated. No attempt to infer environment from key text. |
| Canonical assessment | **Parsed offline; required inputs not acceptable.** Existing `reports/paper/owned_get_assessment.json` passes `_assessment`, request and policy structural validation. It describes SPY, BUY 1, limit USD 752.00, fee budget USD 2.00, limit/day/simple, extended_hours=false. These are observation-assessment inputs, not an executable order or approval. |
| Deadline | **Blocking: expired.** Deadline `2026-11-11T01:41:54.955837+00:00`; actual UTC recheck `2026-11-11T06:45:49.412770+00:00`. No deadline extension or replacement assessment was manufactured. |
| Current policy semantics | **Blocking for positive readiness.** Stored quote_provider is `alpaca`, while `assess_readiness` requires `alpaca-market-data`; stored quote_feed is sip. Structural acceptance does not approve the policy. No policy edit or review/financial evidence invented. |
| Selected feed / entitlement | **Not selected; unknown.** No SIP entitlement confirmation available. IEX remains permitted only for a later compatibility collection once all preflight prerequisites are satisfied; it cannot satisfy the assessment's SIP readiness requirement. No feed attempt or fallback occurred. |

Assessment SHA-256 at validation:
`93254d4664daa07a311b19269af3550e3edce2d26886349121745460a9622ac9`.
Its contents were not modified or copied. The reviewed real-GET invocation was
**not executed** because it requires acceptable inputs before network access.
Failure classification: offline preflight blocked by expired assessment and
unconfirmed Paper credential provenance, with an additional known policy-provider
incompatibility. These are descriptive preflight findings, not a CLI HTTP error.

Actual-response evidence for Account identity/eligibility/fields, OPEN Orders
pagination, Positions, Asset currency/tick presence, Quote/feed entitlement and
Clock/session is **Unknown / NOT_RUN**. No actual-response-supported or missing
field classification can be made. No real Readiness result exists; the default
DRY_RUN result above is offline only. Previously recorded synthetic Asset behavior
and the 116-test evidence are unchanged, with no test rerun.

Minimum next action: operator supplies or identifies an independently reviewed
current canonical assessment with a future deadline and correct quote-provider
semantics, and confirms the local credential pair was generated for Paper
(without disclosing its values). Confirm an existing SIP entitlement or explicitly
select IEX for compatibility-only use before any collection. Do not repair these
inputs by inventing authority or modifying production source. U2 real account/key
binding and U3/U6 runtime questions remain open; U1/U4 financial completeness is
not established. No real GET/POST, Activities, raw provider persistence, trading
database access, order action, source change, push, PR, merge or spending.
Execution gates remain unchanged. Paper Execution remains **NO-GO**.

## Preflight remediation — assessment prepared; operator context pending

Historical checkpoint; operator context was subsequently confirmed and the
collection completed. No confirmation or collection remains pending for this run.

Date: 2026-11-10 (America/Los_Angeles). Source remains
`756e91d0bcba4cdfd557ec9cb756fc828feafb14`, with the identical tracked tree as
expected baseline `ec4cb74911978b9b06e59b663a8c5378cd245044`.
Initial worktree changes remain the same two Milestone 3 documents. Their complete
pre-remediation contents were copied and compared in
`/private/tmp/alphaforge-get-remediation-6dnwi41z/`. No checkout/fetch/reset/source
change was performed. An incidental source-inspection command referenced a
nonexistent file; it made no changes and was replaced with reads of the actual
modules. No verification depends on that failed read.

Used the existing typed models, `dataclasses.replace`, canonical `dumps`/`loads`
and CLI `_assessment` to create a separate private local assessment:
`reports/paper/compatibility-preflight-inps19nb/assessment.json`.
The directory is 0700, file 0600, non-symlink, and `git check-ignore` passes.
No production configuration path was added. Original assessment bytes remain
unchanged, with SHA-256
`93254d4664daa07a311b19269af3550e3edce2d26886349121745460a9622ac9`.

Corrections and checks:

- New deadline is `2026-11-11T07:08:10.731848+00:00`, exactly 15 minutes after
  preparation. It was future-valid at parser validation, not a perpetual validity
  claim. Recheck immediately before any eventual collection; an expired file
  cannot be used. New assessment SHA-256:
  `ed9f8eab3718eff631973f9956f0ce421adb7ba5128b27f2ddec717a47256b05`.
- Changed only deadline and quote_provider (`alpaca` to `alpaca-market-data`),
  matching `MarketEvidenceClient._read`'s fixed data-origin stamp and Readiness's
  provider contract. This is source inspection, not a real-response claim.
- Original intent is exactly preserved (SPY, hypothetical BUY 1, limit USD
  752.00, fee budget USD 2.00). Every other policy field, risk limit and constraint
  compares equal, including the SIP readiness requirement. No fee/funds/settlement/
  inventory evidence, approval, permit or execution authority was created.
- Serialized value decodes equal to the intended typed tuple; existing CLI
  parser plus request/policy validators pass. No original file overwrite.
- Existing protected identity loader succeeds without disclosure. All 87 installed
  package source files match repository files; Python 3.12.16; dependency check
  reports 41 compatible packages. No tests, installs or source edits.
- Default-offline CLI again returned exit 0, OFFLINE/DRY_RUN, INDETERMINATE and
  false authorization/reconciliation/atomicity flags. Auxiliary preparation and
  parser checks trapped socket connections. No credential values were read.
- Existing credential loader contract and fixed Paper origin remain unchanged.
  Execution transport remains disabled; only read-only CLI was invoked.

The operator was asked to independently confirm that the current local pair was
generated in the intended Paper Dashboard account, without supplying secrets or
account identifiers. At this checkpoint that confirmation has not arrived;
Paper-vs-Live credential provenance therefore remains **UNKNOWN**. An identity pin
and loader variable names do not independently establish it. The prerequisite
cannot be repaired by an agent-authored label or approval.

Selected feed for the conditional collection is **IEX, compatibility only**, since
no independent SIP entitlement confirmation is available. Policy still requires
SIP, so IEX cannot promote readiness. No feed has been requested and no fallback
has occurred. If the operator independently confirms SIP before a collection,
record the final explicit selection before making any request.

Stopped before network access pending essential Paper-context confirmation.
Actual attempted/completed request classes: **none / zero**. No real-GET CLI
invocation or actual compatibility outcome exists. U2 account/key binding and
eligibility, U3 OPEN pagination/positions, U6 actual Asset fields/feed entitlement/
Clock compatibility remain UNKNOWN / NOT_RUN; prior offline contract findings
are unchanged. U1 and U4 remain unresolved. The one-collection authorization has
not been exercised. The minimum remaining input is the operator-controlled Paper
credential-context confirmation, followed by a fresh deadline check. No raw
provider data, secrets, database changes, order actions, push, PR, merge or
spending. Paper Execution remains **NO-GO**.

## First real Paper GET collection — IEX compatibility checked

Date: 2026-11-10 (America/Los_Angeles). The operator subsequently confirmed that
the current local credentials originated from the intended Paper account and
explicitly selected IEX because SIP entitlement was not confirmed. This is
operator-controlled context, not cryptographic proof of credential environment.
It resolves the pending prerequisite for this bounded compatibility collection;
it is not execution, policy or financial-evidence approval.

Exact source executed: `756e91d0bcba4cdfd557ec9cb756fc828feafb14`, tracked-tree
equivalent to expected `ec4cb74911978b9b06e59b663a8c5378cd245044` as established
above. No production source/test/config/lock changes occurred.

The prior prepared assessment expired while waiting for confirmation. An offline
deadline assertion stopped before any credential loading/network. Under the
existing remediation authorization, created another separate private assessment
using the same typed models and canonical codec, preserving original intent and
every policy field except provider and deadline. No file was overwritten:

- Path: `reports/paper/compatibility-preflight-j_8734or/assessment.json`.
- SHA-256: `8590550d698e6ce7d76b7434743de5174b8abb53554287d737f82ce45e0a4093`.
- Deadline: `2026-11-11T07:24:22.132920+00:00`, 15 minutes after preparation.
- Provider: `alpaca-market-data`; readiness policy feed remains SIP.
- Existing `_assessment`, full request/policy validation, exact codec roundtrip,
  protected identity loader, Git exclusion and 0700/0600 protection checks passed.
- Original assessment hash is unchanged. No fee/funds/local/settlement evidence,
  approval, permit or execution authority was created. The prior environment,
  installed-source and default-OFFLINE checks remain applicable.

Actual single collection invocation (exit 0):

```sh
UV_CACHE_DIR=/private/tmp/alphaforge-m3-uv-cache uv run --offline --no-sync python -m alphaforge.paper.get_compatibility --allow-paper-get --paper-host paper-api.alpaca.markets --assessment-file reports/paper/compatibility-preflight-j_8734or/assessment.json --owned-session --include-market-evidence --quote-feed iex
```

Execution outside the sandbox was approved for the existing restricted-network
environment. This was the first and only real collection invocation; subsequent
tool polling only retrieved its completion. No retry, alternate feed, discovery
request or Activities request was made. Credentials were loaded solely by the
existing approved CLI loader, never displayed, manually inspected or copied.

Sanitized actual CLI output:

```json
{"account_identity":"PASS","account_request":"PASS","atomic":false,"bridge_mapping":"PASS","findings":["non_atomic_collection_not_accepted","quotation_not_eligible","required_evidence_missing","session_observation_time_ambiguous","session_or_deadline_not_eligible"],"market_checks":{"asset":"PASS","quotation":"PASS","session":"PASS"},"missing_evidence":["asset","fees","funds","local","quotation","session"],"mode":"PAPER_GET_ONLY","orders_pagination":"PASS","orders_scope":"PASS","positions_request":"PASS","readiness":"BLOCKED","reconciled":false,"status":"COMPATIBILITY_CHECKED","trading_authorized":false}
```

| Result | Evidence classification and precise limit |
| --- | --- |
| Account identity/acquisition | **Verified against actual Paper response:** existing expected-UUID parser and account request passed. No identity value disclosed. Account eligibility is assessed only within the overall BLOCKED report; no separate sanitized eligibility/field inventory is emitted. |
| Required/optional Account fields | **Verified actual parser compatibility; field inventory UNKNOWN.** Required fields needed by the parser were accepted. Exact optional transfer/fee/adjustment presence and values are not emitted. No financial completeness inference. |
| OPEN Orders | **Verified actual bounded traversal:** unfiltered OPEN scope and pagination passed through the owned collector. Exact record/page count, nonempty/tied-timestamp behavior and lifecycle cases are **UNKNOWN / not separately evidenced** by this CLI summary. No repeat was made to exercise them. |
| Positions | **Verified actual request/parser compatibility:** passed. Exact row count and holdings are not retained in this public report. It does not establish an atomic portfolio cut. |
| Asset | **Verified actual acquisition/mapping:** PASS. Readiness separately reports missing asset evidence. Exact absent field(s), including individual currency and price_increment presence, are **UNKNOWN** because the CLI does not expose a field inventory; do not infer that both are absent. The previously documented equity schema gap remains. |
| Quote / entitlement | **Verified actual IEX request/parser compatibility:** PASS. IEX access worked for this call. SIP entitlement remains **UNKNOWN** and SIP was not requested. Quotation readiness remains ineligible/missing; IEX was never promoted to SIP. |
| Clock / session | **Verified actual acquisition/mapping:** PASS. Readiness reports ambiguous session observation time and ineligible session/deadline. General broker/Mac clock alignment remains **UNKNOWN**; the owned collector retains UNVERIFIED clock basis. No source change or calendar repair. |
| Readiness / provenance | **Verified actual assessment:** BLOCKED with the five categories shown above. IMPORTED_UNVERIFIED, false authorization/reconciliation/atomicity and all execution gates remain intact. |
| Failure category | No CLI collection failure category was returned; exit 0 / COMPATIBILITY_CHECKED. Blocking readiness findings are not an HTTP failure. No concrete actual-response schema rejection was observed. |

Successfully completed request classes are Account (including identity brackets),
unfiltered OPEN Orders pages, Positions, SPY Asset, SPY IEX Latest Quote and Paper
Clock. The CLI does not emit an exact request/page count, and raw in-memory
receipts were discarded by session close. The reviewed path makes k+9 GETs for
k successful order pages: a source-derived bound of 10–19 with configured page
size 500/max_pages 10, **not a measured count**. No instrumentation or extra
network request was added to manufacture finer evidence.

Minimum next action: review these sanitized observations and retain the unknown
field/page details. If finer field-presence or count evidence becomes necessary,
separately scope the smallest reporting correction and renewed collection
authorization; do not rerun this collection under the consumed authorization.
No reporting/code change is required to establish the compatibility result above.
U2 optional-field provenance/details remain unreported; U3 nonempty pagination,
concurrent changes and atomicity remain unproved; U6 still requires SIP entitlement,
complete attributed Asset currency/grid evidence and justified clock basis. The
non-atomic acceptance policy and session/deadline gates were not weakened.
Fees, funds and local evidence remain missing; U1/U4 completeness is not
established. No POST/PATCH/PUT/DELETE, execution transport activation, trading
database access, raw provider persistence, push, PR, merge or spending occurred.
Paper Execution remains **NO-GO**.

## Closure priorities — minimum remaining offline work

The smallest safe next engineering task is a documentation/source-analysis pass
on **U6 equity currency and broker price-grid evidence applicability**, using the
official contracts already cited and the existing AssetEvidence/mapping/Readiness
requirements. Specify exactly which source can support each required field,
symbol/account/order/price-regime scope, effective version, source binding and
contradiction/missing-data behavior. Do not add a subsystem or implement a mapping
until those semantics are independently justified and separately approved.
The actual collection does not establish which Asset fields were absent.

| Priority / blocker | Smallest next action | Work classification / boundary |
| --- | --- | --- |
| U6 equity increment and currency | Reuse `AssetEvidence`, `MarketEvidenceClient._read`, `assess_readiness` and existing missing-field tests to trace requirements to official sources. Broker order decimal precision is not automatically a symbol's authoritative exchange tick; USD quote denomination is not an Asset field or proof of account/order currency. Keep the crypto-only increment and non-guaranteed currency contract limitations explicit. Obtain provider clarification if the supported equity rule or applicable USD profile cannot be established from the cited contracts. | **Existing code reuse + offline source analysis** first; **official provider clarification** for unresolved applicability. No additional test is needed to restate already-covered None/INDETERMINATE behavior. Combining secondary sources with owned raw-response projections would be **new implementation requiring separate approval**, limited to the demonstrated mapping/provenance gap. |
| U6 SIP entitlement | Retain IEX as the observed feed and SIP entitlement as UNKNOWN. Require operator-controlled entitlement evidence for the intended credential/account; provider clarification if account applicability is ambiguous. No subscription purchase, default-feed inference or delayed-SIP substitution. | **Official provider/account clarification**. Offline tests can verify no promotion/fallback using existing cases; they cannot prove entitlement. Any later SIP probe requires new network authorization; no new entitlement subsystem. |
| U6 clock and session | Reuse `_market_client`, `_session`, `assess_readiness` and existing calendar/boundary tests. Record why owned captures retain UNVERIFIED and what justified broker/acquisition clock basis and skew bound would be required. Preserve XNYS, session buffer, deadline, freshness and non-atomic policy checks. A later regular-session observation would be newly authorized evidence, not an offline fix. | **Existing code reuse + offline source analysis**; **official provider clarification** where timestamp semantics are unsupported. Clock trust/integration changes require **separate implementation approval**. No label change to force ACQUISITION_UTC; no arbitrary policy relaxation. |
| U4 prospective Paper fee-policy completeness | Reuse the six-category table and `validate_fees`; establish current account/program/routing applicability, Paper-vs-live-model choice, rounding/partial-fill/date scope and exhaustive OTHER rationale with attributable effective sources and actual operator approval. Maintain UNKNOWN for unsupported charges. Simulator exclusions do not supply a complete zero-fee policy; self-authored reviewer claims do not authenticate approval. | **Offline source/policy analysis + official provider clarification** for unresolved applicability, followed by operator policy decision. Existing synthetic validators cover structure/arithmetic, not authority. Only a demonstrated unsupported accepted fee model could justify **separately approved minimal implementation**. No default schedule/buffer or new approval subsystem. |
| U2/U3 response details | Retain observed expected-account parser, scope and traversal success. Record unreported field presence/counts and unexercised nonempty/tied-time/lifecycle behavior as UNKNOWN; same account hashes do not prove atomicity or exclusive account control. Reuse existing pagination/duplicate/currentness tests and source analysis; no unchanged suite rerun is needed. | **Existing code reuse + offline source analysis**. Provider clarification may settle documented semantics, not actual account contents. Only if field-presence/count detail becomes necessary, define a small sanitized reporting change under **separate implementation approval**, then request new collection authorization. No current rerun or atomicity subsystem. |
| U1 exhaustive liabilities | Obtain an external authoritative source that establishes gross liability coverage, scope, as-of/cutoff, delays, corrections and account applicability. Cash/buying power, optional fee fields, empty OPEN orders/positions and this successful GET do not establish it. Preserve feasibility/approval stages in the funding ADR. | **External authoritative evidence / official provider clarification**; existing offline contracts can check a supplied claim's consistency only. **Still unresolved and blocking**. No inferred zero, fabricated coverage or new liability subsystem. |

Compatibility acquisition needs no corrective production change. No tests were
rerun for closure because source/tests/lock are unchanged; original 116 passing
cases remain evidence from the reviewed source SHA, not new verification or
execution authority. Closure checks cover preserved records, local references,
sanitized result consistency and `git diff --check`. Only this report and
PROGRESS are included in the local documentation commit. No push or PR is
recommended merely to restate unchanged findings. Paper Execution remains
**NO-GO**.
