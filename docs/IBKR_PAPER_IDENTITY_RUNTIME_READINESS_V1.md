# IBKR Paper Identity & Runtime Readiness V1

Status: **local offline implementation; independent Astra High security audit pending**.
Base: `4d177afde740e99617cde72576eeec9f8a8da646` (PR #61 merge).
Before implementation, GitHub `main`, local `main`, and `origin/main` matched this
Base. The exact merge's push-triggered [CI #113](https://github.com/liltonyli/AlphaForge/actions/runs/43711964672)
was completed successfully. No real runtime validation is authorized by this work.

**Paper Execution: NO-GO. Live Trading: NO-GO.**

## Scope and existing architecture

[`paper_readiness.py`](../src/alphaforge/ibkr/paper_readiness.py) is a deterministic,
side-effect-free assessment of explicitly supplied snapshots and clocks. Call
`assess_readiness(bundle, policy, context, configuration_schema=verified_schema)`.
It returns separate diagnostic outcomes; it cannot acquire evidence, read a
private reference, inspect processes/listeners, open sockets, obtain a lease,
issue approvals/permits, change configuration, retry, rearm, or trade.

The module reuses:

- `execution_evidence.Binding`, `Provenance`, `SourceKind`, `Environment`, and
  `AccountIdentity`. These retain the existing Execution Evidence Admission
  meaning: claims and observed equality are not authenticated admission.
- `supervised_exposure.ConfigurationClaim` and the complete
  `config_evidence.assess_configuration_evidence` raw payload/callback verifier,
  including official schema fingerprints, optional-field presence, duplicate
  rejection and existing source hash semantics. No caller-supplied H1 report is
  accepted in place of its sources.
- The exact `sdk_source` source/setup pins and trusted staged SDK 1052.1 types.
  Native tests use the existing `FakeSocket`, official decoder, `CallbackBridge`,
  `ConfigurationRecord` and `PrivateEvidence` storage rather than substitutes.
- The existing strict financial contract validator and fixed false authority
  pattern. No funding adapter or alternate financial model is introduced.

Handshake, Scoped Read-Only, Activation Gate, approvals, `LocalClientLease`,
Runtime/Wire/Collector, H1 Real Gate, private persistence and crash fences remain
unchanged. The new contract carries their account/client/session/owner/lease and
configuration scope as explicit data; it never consumes or refreshes an active
approval, invokes their launchers, or treats an acquisition-complete report as a
current-session receipt. `LocalClientLease` remains cooperative local ownership
only; it says nothing about other TWS clients or external orders. No new Broker
transport, SDK decoder, risk engine, ledger or execution state machine exists.

## Versioned evidence and trust contract

The sole selected semantics is `ibkr_paper_identity_runtime_readiness_v1`.
Schema version is exactly integer 1, with exact declared types and no extra
attributes. Boolean-like numbers and strings are rejected. Policy and all
observation bindings are checked again during assessment; frozen dataclasses
are not seals. Inputs are trusted Python data, not a sandbox for hostile Python.

| Record | Content and bounds |
| --- | --- |
| `RuntimeBinding` | Existing full `Binding` (exact account, session, nonzero clientId, owner/epoch, lease epoch, database/revision, policy version); TWS PID/uid/executable/start/instance/build; endpoint, generation, connection epoch, configuration version, SDK version/source/setup hashes and server version. |
| `ReadinessPolicy` | Intended runtime and Paper environment, explicit UTC and monotonic validity interval, maximum age greater than zero and at most 30 seconds. Policy validity cannot exceed that age. |
| `EvidenceStamp` | Existing private provenance/reference/hash and runtime binding, explicit trust class, acquisition/completion/expiry monotonic samples. UTC times remain in `Provenance`. |
| `ObservationRecord` | Exactly one operator, local process/listener/lease, or SDK account observation. At most six records; exactly one of each role is needed for consistency. Even identical duplicate roles deny. |
| `PrivateSource` | At most six explicitly supplied source copies, each at most 16 KiB; missing bytes remain missing. IDs and references must match and be unique. |
| `ConfigurationInput` | Existing claim, source records and requestId plus full stamp. Existing H1 bounds apply: at most two records for diagnostic rejection, one required response, 16 KiB payload and 64 KiB capture limits. |
| `AssessmentContext` | Explicit evaluation UTC/monotonic samples, caller-retained prior clock watermarks, bounded unique invalidations, prior-attempt and external-activity uncertainty. |

Ordinary private strings are nonempty bounded printable ASCII (at most 512
characters); existing H1 and Binding checks retain their stricter bounds.
Account pins are at most 32 characters. Process IDs/generation/clientId are
positive bounded integers. No account-prefix test establishes identity.
This profile retains `127.0.0.1:7497`, SDK 1052.1 and server 219–226 as scope
constraints, not proof of Paper or actual compatibility with a live process.

| Class | Supported interpretation | Explicitly unsupported inference |
| --- | --- | --- |
| A / `OPERATOR` | Operator's Paper environment, Read-Only API ON and automatic binding OFF claims; expected runtime/build/session pins. | Human identity, actual settings, Paper authentication or authority. |
| B / `LOCAL` | Supplied local process/listener scope and local lease-held observation; listener PID/endpoint must match. | Signed build authenticity, Broker login, exclusivity across clients or global recovery. |
| C / `SDK` | Supplied handshake/account observation, callback cardinality and raw H1 callback/payload correspondence. | Broker/source authenticity, independently authenticated account ownership or Paper identity. |
| D / `BROKER` | Explicitly represented but **no accepted authenticator exists in V1**. Assigning D to A/B/C is rejected. | Matching IDs, hashes, prefixes, ports, window titles or operator confirmation cannot create D. |

Runtime fields inside a stamp are binding metadata. They do not claim every
field was measurable by the record's observer: in particular, build/session pins
are not upgraded into OS-authenticated build/session facts. Local observations
are supplied, not measured by this module. An SDK account record remains a
caller-supplied projection, not a newly authenticated decoder receipt.

`SourceKind` remains separate from trust class. Accepted role labels are
OPERATOR_ATTESTED for A, LOCAL_PERSISTED for B and BROKER_OBSERVED for C. Explicit
SYNTHETIC fixtures may exercise any A/B/C role. Unsupported/misclassified labels
block. Real labels retain UNKNOWN provenance; matching synthetic evidence may
be CONSISTENT_UNVERIFIED but never establishes D. The provenance SDK version
must match the intended runtime even for the A/B records in this bundle.

`observation_source(record)` creates canonical private snapshot bytes containing
the typed observation and its complete stamp/binding. SHA256 fields are omitted
to avoid self-reference; redundant SDK identity provenance is represented once
and must equal outer provenance. Store the resulting hash in provenance, persist
using existing private storage, and supply the exact reopened bytes. The assessor
checks byte equality and hash equality. It does not open a path or certify that
the caller actually persisted/reopened it. Reference IDs are metadata, not access
capabilities. Coherently forged/relabelled input and supplied hashes cannot be
independently authenticated here. H1 keeps its existing native source hash, rather
than replacing it with this snapshot encoding.

## Outcome semantics and H1

The report exposes seven dimensions: environment consistency, Paper identity
confidence, session binding completeness, configuration consistency, source
provenance, evidence freshness and runtime operational readiness.

| Outcome | Meaning |
| --- | --- |
| `CONSISTENT_UNVERIFIED` | All required supplied observations for this dimension agree within the selected scope; authenticity is not established. |
| `UNKNOWN` | Required evidence, custody, watermark or independent verification is unavailable. |
| `BLOCKED` | Known mismatch, revocation, unsafe configuration, duplicate source, replay/staleness or unresolved activity. |
| `INVALID` | Malformed or unsupported input structure prevents a trustworthy interpretation. |

Internal assessment diagnostic precedence is INVALID, BLOCKED, UNKNOWN,
CONSISTENT_UNVERIFIED. Malformed assessment input marks every dimension INVALID.
A blocking/invalid finding prevents
runtime readiness. In V1, Paper identity and operational readiness have permanent
independent-authentication gaps: even a fully consistent synthetic bundle returns
UNKNOWN for both. There is no READY outcome or aggregate Boolean success.
`bool(report)` raises `TypeError`.

### PRR-01 report-contract remediation

The independently reported MEDIUM defect applies to rejected commit
`cd89ff0b5292c1ced36ce8ce1839a523596139aa`: a directly constructed empty report
incorrectly defaulted the five consistency dimensions to CONSISTENT_UNVERIFIED.
The original supplied reproduction was run before production changes and again
unchanged after remediation:

```python
from alphaforge.ibkr.paper_readiness import ReadinessReport

report = ReadinessReport(())
print(report.to_json())
```

| Public JSON dimension | Rejected candidate | Remediated contract |
| --- | --- | --- |
| environment_consistency | CONSISTENT_UNVERIFIED | UNKNOWN |
| session_binding_completeness | CONSISTENT_UNVERIFIED | UNKNOWN |
| configuration_consistency | CONSISTENT_UNVERIFIED | UNKNOWN |
| source_provenance | CONSISTENT_UNVERIFIED | UNKNOWN |
| evidence_freshness | CONSISTENT_UNVERIFIED | UNKNOWN |
| paper_identity_confidence | UNKNOWN | UNKNOWN |
| runtime_operational_readiness | UNKNOWN | UNKNOWN |

The empty report's findings remain empty and all five authority flags remain
false. Serialization does not invent findings. Partial reports likewise leave
unevaluated dimensions UNKNOWN. Both `outcome_for()` and `to_json()` validate the
exact report/finding types and fields on every read, including directly created,
mutated and subclassed objects. Structurally invalid reports reject reading or
serialization rather than leaking their contents.

Public reports require one finding per evaluated dimension. Duplicate or
conflicting dimension findings produce INVALID for that dimension and runtime;
no last-entry-wins behavior exists. A positive consistency finding must have
the explicit `required_checks_completed` code; inconsistent code/outcome pairs
and positive Paper/runtime findings are INVALID. Runtime also propagates an
INVALID or BLOCKED result from any other dimension for hand-built reports.

The assessor emits completion findings only after reaching its normal end of
all existing required checks, including missing-evidence checks, and only where
there is no conservative diagnostic. Exceptions cannot reach that completion
path. Internal checks can produce several diagnostics in a dimension; the public
summary selects an actual strongest finding with a deterministic code tie-break,
not a fabricated completion. The public report now carries one representative
diagnostic per dimension, not every internal diagnostic. All existing conservative
outcomes and legitimate fully checked consistency results are retained.

These are data-contract checks, not authentication of the caller or evidence
that arbitrary caller-constructed completion claims were actually evaluated.
Reports remain unverified summaries with no authority. Rejected Git history,
original reproduction, before/after logs and source hashes are preserved; see
PROGRESS for actual verification and pending targeted independent re-audit.

Only explicit present `maintainAndResubmitOrdersOnReconnect=false`, with valid
raw evidence and the complete H1 verifier, may satisfy the scoped configuration
observation prerequisite. It cannot authenticate Paper. True blocks, absent is
UNKNOWN, conflicting or corrupt captures deny, and real BROKER_OBSERVED false
retains the existing H1 provenance UNKNOWN. Operator Read-Only ON and automatic
binding OFF are also required observations; neither is independently verified.
Missing SDK schema cannot be replaced by a precomputed favorable report.

H1-RB-01 capture-loss/publication protections and H1-RG-01 final authorization
clock/binding guards are unchanged and regression-tested. This assessment adds
no real issuer and cannot make `_APPROVED_ISSUER` available.

Every report, including malformed-input diagnostics, permanently has:

```text
funding_admitted = false
execution_authorized = false
trading_authorized = false
authenticated = false
h1_admitted = false
```

Public JSON contains only the fixed version/semantics, dimension outcomes,
enumerated diagnostic codes and those false flags. It includes no account,
process/path, owner/session/lease IDs, hashes, references, raw values or exception
messages. Private inputs and reports suppress their data-bearing repr. Public
diagnostics are historical summaries, never reusable evidence or permits.

## Freshness, invalidation and recovery

All acquisition windows must belong to the selected policy interval's epoch;
completed samples cannot be later than evaluation. Evaluation must precede both
UTC and monotonic expiry, and source age must be strictly below max_age on both
clocks. UTC/monotonic elapsed discrepancies above 250 ms deny. That tolerance does
not extend expiry, admit future completion, or permit evaluation before issuance.
Missing prior clock watermarks are UNKNOWN; either rollback blocks.

Explicit invalidation records cover restart/process replacement, reconnect,
account/client change, session/generation change, lease/owner change, stale SDK
response, changed/unverifiable configuration, clock rollback/expiry, private
source loss/corruption, unresolved prior attempt and unknown external activity.
All invalidate runtime; process/session transitions additionally invalidate the
session and configuration observations. Independently, mismatched current stamps,
corrupt sources and unsafe settings deny even without an invalidation flag.

The caller must preserve lifecycle invalidations and watermarks using the
existing acquisition/recovery/fencing discipline. V1 has no event monitor or
second durable history ledger, and cannot detect omitted history, a process
change after the last observation, or a coherent rewrite of supplied evidence.
An explicit unresolved prior attempt blocks; missing attempt knowledge is
UNKNOWN. External Broker activity is never proven absent, even if a caller
asserts absence. No prior assessment can restore authorization: no authorization
is produced, no previous report is accepted as a source, and no retry/rearm or
fence-release API is implemented. Removing history from future input is not an
audited recovery procedure.

## Verification and remaining gates

The focused opt-in tool is
[`verify_ibkr_paper_readiness.py`](../tools/verify_ibkr_paper_readiness.py), with
[`test_ibkr_paper_readiness.py`](../tests/test_ibkr_paper_readiness.py). Ordinary
pytest explicitly skips native cases without supplied SDK fixtures; those skips
are not compatibility passes. The pinned tool stages the existing official
235-file/setup manifests and exercises all cases under OS denial, with no SDK
installation or network dependency. Actual results and retained local runner/log
locations are recorded in PROGRESS.

Offline verification establishes type/bound checks, equality/canonical source
checks, fictional lifecycle/clock invalidation, actual pinned decoder/schema
compatibility, redaction and authority isolation. It cannot establish actual TWS
process/build/listener/login, account ownership/Paper identity, true Read-Only or
H1 settings, external activity, source custody, continuous freshness, real
lease/session ownership, or successful current-environment operation.

Any future actual validation requires independent security acceptance and new,
explicit authorization specifying one exact account, process/build, loopback
endpoint, nonzero clientId, owner/lease/session/generation, SDK/server versions,
private evidence root, observation window, and allowed read-only operations.
The narrow H1 scope would be the existing single-use configuration readback:
handshake/startApi, one reqConfigProtoBuf, its matching response and bounded
cleanup; separately scoped local OS observations and private evidence access
must be authorized too. Review/deployment of the still-absent real issuer and
accepted source custody/identity method remain prerequisites. No new query,
reconnect, configuration write, order, external-client access or retry is implied.
This document and its reports do not authorize that future run.

Actual Paper authentication, remaining H1 operational gates, D2/D4, complete
liabilities, applicable fees, external orders and actual execution recovery
remain independent blockers. Risk, Kill Switch, Contract A/B and existing funding
admission are unchanged. No spending, push, PR or merge occurred in this module.
Independent Astra High security audit is the next handoff, not an asserted PASS.

**Paper Execution: NO-GO. Live Trading: NO-GO.**
