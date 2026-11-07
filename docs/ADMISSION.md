# Phase 2D-D: read-only historical evidence inspection

This framework inspects captured Alpaca verification packages. It neither approves
historical execution nor constructs executable data. No engine, ledger, strategy,
position sizing, order lifecycle, risk limit, data ingestion or existing trust
contract is modified. No HTTP request or credential-file access is needed.

## Architecture and authority

| Existing component | Responsibility and reuse |
| --- | --- |
| `Evidence` | Source/dataset identity, UTC acquisition and original content hash; not source authentication |
| `ExecutionContract` | Declared raw USD/as-traded conventions, execution-frame hashes and source consistency |
| `ActionSchedule` | Explicit complete coverage, event identity, share-unit and economic-date checks |
| `IndicatorData` | Separate series with causal availability and fixed-unit conventions |
| `CorporateData` | Combines those existing contracts; does not grant execution permission |
| `BacktestEngine.run` / historical `run_research` | Authoritative fail-closed historical preflight, even for caller-built contracts |
| `run_synthetic` / `run_synthetic_research` | Separate explicitly illustrative APIs; source labels never authenticate observations |
| Phase 2D-B verifier | Captured SPY SIP/raw bars, daily-bucket status, normalized Parquet and provenance |
| Phase 2D-C verifier | Raw corporate-action pages, normalized records, issuer comparison and provenance |
| Hardened publisher | Inventory/hashes and final COMPLETE/FAILED marker; PENDING is not publication |
| New `verification.admission` | Read-only structural inspection with typed decisions, not a second authorization mechanism |

The adapter reuses the existing bounded numeric/duplicate-key JSON primitives,
XNYS calendar, price normalization/validation, and corporate-action normalization
and issuer comparisons. It does not use credential loaders, clients or transports.
It returns no DataFrame, `DataSource`, `ExecutionContract`, `ActionSchedule` or
`CorporateData`, and is not imported by the historical engine or research runner.
If a later phase needs those interfaces changed, independent design approval is
required; a new decision label cannot change the existing guard.

## Decision contract and use

| Status | Meaning |
| --- | --- |
| `REJECTED` | Missing, unfinished, failed, unsafe, malformed or internally inconsistent evidence; no admitted use |
| `RESEARCH_ONLY` | Internally consistent captured observations for descriptive inspection/comparison, with explicit limitations; no historical strategy execution, causal event scheduling or performance claims |
| `EXECUTION_VERIFIED` | Reserved for a future authorized design. Construction/replacement of a decision with this status raises ValueError in Phase 2D-D |

`execution_eligible` is always false. `historical_availability` and
`vendor_authenticity` are always UNVERIFIED. A manually constructed decision or
edited report has no authority over the unchanged historical preflight.

```python
from pathlib import Path
from alphaforge.verification.admission import (
    EvidenceKind,
    InspectionRequest,
    inspect_evidence,
)

request = InspectionRequest(
    EvidenceKind.PRICES,
    "SPY",
    "2026-06-01",
    "2026-06-06",
    # Optionally pin a manifest digest previously recorded in a separate context:
    # expected_manifest_sha256="<64 lowercase hex characters>",
)
decision = inspect_evidence(Path("reports/alpaca-validation/run-<32 hex characters>"), request)
description = decision.to_dict()  # In memory only; this API never publishes files.
assert not decision.execution_eligible
```

Requests use canonical ISO bounds `[start, end_exclusive)` and the initial US
equity/ETF universe. Current format support follows the existing prototypes:
SPY 1Day/SIP/raw price requests up to 31 days, and NVDA/MSFT action process-date
queries up to 124 inclusive dates. Other symbols/providers are rejected rather
than relabeled or generalized without evidence. The outer request cap is 366
days; upstream prototype bounds still apply.

Each frozen decision contains machine-readable `Reason` codes, limitations, the
exact request, fixed provider/endpoint identifiers, content-bound dataset identity,
artifact/digest references, UTC evaluation/publication/acquisition times and
validated observed sessions or event dates. The dataset ID hashes the request
and the captured artifact references. It is not a vendor dataset version or a
source-authenticity certificate. Rejected decisions retain only references/time
fields obtained before failure; absent/unvalidated times remain null/empty. No
price, timestamp or missing hash is fabricated to fill the record.

Inject `evaluated_at_utc` for deterministic comparisons. For unchanged input bytes
and the same evaluation time, decisions and their JSON representation are equal.
The original report creation timestamp can precede a network acquisition: the
final manifest publication timestamp bounds the completed inspection. None of
these timestamps establishes historical availability to a strategy.

## Validation layers

1. Require a physical `run-<32 hex>` directory and COMPLETE.json. Reject PENDING,
   FAILED, missing final markers and ambiguous combinations. Check manifest run
   identity, status, UTC time, exact inventory and all artifact SHA-256 digests.
   COMPLETE describes artifact publication, not verification of market truth.
2. Reject traversal, absolute/noncanonical artifact names, unexpected files,
   directories, symbolic links including ancestor links, and nonregular files.
   Reads use O_NOFOLLOW/O_NONBLOCK, bounded file sizes (2 MiB) and at most ten
   raw pages. Work from captured bytes in memory, not paths embedded in Parquet.
3. Existing unversioned manifests/reports are the explicitly supported legacy v1
   shape. Version 1 may be stated explicitly; other versions, duplicate JSON
   names, malformed numbers, nonfinite values and unknown report fields fail
   closed. Existing files are never edited to add a version or missing fields.
4. Verify source/endpoint, conventions, query bounds, token chain, page counts,
   acquisition chronology, attempt counts, Git/source identity format and
   software versions. Corporate online, injected and offline provenance modes
   stay distinct. The shared helper hashes alpaca.py; the corporate sidecar
   separately hashes corporate_actions.py, so those hashes need not be equal.
5. For prices, rebuild the complete requested session frame from raw responses,
   check timestamps at New York midnight, OHLC and exact integer volume, and
   compare normalized Parquet values/dtypes and the reported validation results.
   Missing, extra, unsorted or duplicate observations are rejected without repair.
6. Recompute XNYS scheduled close and next New York midnight for the final daily
   bucket, including early closes/DST. Acquisition must follow the claimed
   check time, which must follow both boundaries. Vendor finalization must still
   be explicitly unverified and final completeness false; contradictory claims
   are rejected. Missing legacy daily-completion metadata is rejected.
7. For actions, rebuild raw event identities, normalize again and recompute issuer
   comparisons. Reject duplicate identities/economic events, missing currency,
   invalid/reversed factors, contradictory dates, unsupported terms or divergence
   in normalized records/comparison outcomes. Provider facts never replace issuer
   evidence. Markdown is a human display artifact, hashed but never an authority
   for machine comparisons; decisions use reconstructed records and JSON.

Evidence comparisons preserve JSON types: strings, numbers, booleans, null,
arrays and objects are distinct. Exact numeric equivalents such as `1`, `1.0`
and `1e0` compare equally, including signed zero; a string such as `"0.75"`
never equals numeric `0.75`. Bounded int/Decimal values use context-independent
coefficient/exponent encoding without binary float conversion. Unsupported types,
nonfinite numbers and values outside the existing parser's precision/exponent
bounds fail closed. This internal comparison encoding does not rewrite evidence,
hashes, timestamps or the existing dataset identity format.

An optional previously retained manifest pin detects changes even if an editor
recomputes every artifact hash and rewrites otherwise plausible Git metadata.
Without an independent anchor, a fully self-consistent fabricated or revised
package cannot be distinguished from original bytes. At most it can receive
unverified RESEARCH_ONLY structural status. A newly computed pin authenticates
nothing. Hashes, mode labels, HTTPS URLs and HTTP 200 never prove vendor truth.

## Temporal and corporate-action limitations

Action requests match inclusive **provider process_date** bounds by translating
the request's exclusive end to the preceding civil date. This is not a declaration,
ex-date, payment-date or complete economic-action search. Only the selected target
event must have its economic ex-date within the request. Other returned records
retain their actual dates, possibly outside that economic interval, and receive
no issuer dates from the target quarter. No observation sessions or zero-event
attestation are inferred from an action query; `observed_sessions` stays empty.

`EventTiming` keeps provider processing, economic ex-date, provider record/payable,
issuer announcement/record/distribution and first new-unit trading date separate.
Absent issuer facts stay absent, including an announcement date not present in
the existing NVDA facts table. The first independently verifiable availability
timestamp is always null. An economic/effective date cannot become `known_at`, and
even an issuer announcement date alone is not a verified publication timestamp.
No fixed-unit indicator or causal execution schedule is generated.

Known evidence gaps remain:

- NVDA record-date differences, after-close distribution versus payable/trading
  dates, due-bill rights/transfers, and price/share-unit compatibility.
- MSFT provider currency missing from the captured record, declaration missing
  from the API schema, gross versus net amounts, withholding and account payment.
- Complete action coverage (including no-event intervals), historical first
  availability, vendor corrections and original execution-price authentication.
- The SPY vendor-volume discrepancy, including the documented June 1, 2026
  108,407-share difference. No source is normalized to agree with another.

Synthetic complete-field action examples can be structurally consistent while
declaration/PIT/coverage are unavailable, hence descriptive RESEARCH_ONLY. The
actually captured NVDA and MSFT FAILED packages remain REJECTED. Older captured
price evidence lacking finality metadata remains REJECTED; no live refresh or
retrospective metadata repair is performed in this phase.

## Security and test boundary

The adapter does not persist anything and copies no provider text, headers,
pagination tokens, filesystem paths or exception payloads into decisions. Only
validated dates/UUIDs, fixed codes/source identifiers and digests are returned.
Existing credential detection and guarded publication are unchanged. A caller
choosing to publish a decision later must use an independently reviewed safe
writer; no new publication path or relaxed COMPLETE semantics is introduced.

Static path/ancestor checks and no-follow leaf opens defend ordinary untrusted
packages; they do not authenticate a hostile concurrently mutating filesystem or
in-process Python code. File/row/page limits are format bounds, not a claim to
sandbox arbitrary native-code Parquet exploits. Keep original evidence and pins
in independently controlled storage for stronger reproducibility.

Offline tests use authored prices/events and captured responses from mocked
transports. They assert status and exact values, tamper with files and recompute
hashes, exercise independent manifest pins, check read-only byte preservation,
and attempt historical execution with decisions, forged source labels and
hand-built existing contracts. No test or decision enables historical execution.
