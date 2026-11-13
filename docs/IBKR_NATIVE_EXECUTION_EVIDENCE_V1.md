# IBKR native execution evidence V1 (offline only)

Base: `460f2086f03363be91969ccc4c4ab2dcd1d1f7d7`.
PR #53's main push CI run 43419435779 completed successfully before work began:
Tests and Ruff and Frontend verification both passed. No code was changed until
this precondition and the exact fetched main were verified.

## Scope and reuse

This extends the existing CallbackBridge, bootstrap pairing checks and
observations Reducer. It is an explicit offline evidence mode, enabled only by
nonempty `Policy.native_orders`. The default is empty; Collector configuration,
Runtime, Wire, real launchers and outbound allowlists are unchanged. No method
that sends a broker request, order or cancellation is added.

`NativeOrderIdentity` pins account/clientId/orderId/permId/conId/symbol. It accepts
explicit orderId=0 and signed-64-bit positive permId, while clientId and conId are
positive. Missing protobuf IDs never inherit SDK defaults. The pin is a supplied
offline expectation, not an order allocator, ownership proof, lease or permit.
Only the existing US stock/ETF universe, STK/USD and supported non-option
execution metadata are admitted to the evidence projection.

`NativeExecution`, `NativeCommission`, `NativeExecutionEnd` and
`NativeStatusIdentity` enter the existing Event/replay/reduce path. Snapshot
retains distinct execution/commission observations and end markers. It never
computes financial totals, books cash/shares, releases reservations, advances an
order lifecycle or imports a new account baseline. Native facts are not cast to
FakeObservation: the existing fake-only durable codecs, idempotency, SQLite,
Risk, Kill Switch, ledger, Contract A/B and admission contracts are unchanged.
There is deliberately no new database, execution core or durable ingestion
profile. Existing durable crash/idempotency regressions remain applicable.

## Native identity and source semantics

- Execution identity is execId plus its exact pinned order identity. Repeating
  the same observation does not append another distinct execution. A different
  reqId for the same execution is query provenance, not a new fill.
- Conflicting observations under the same execId, conflicting fee amounts,
  incompatible order identities and inconsistent order sides quarantine the
  evidence prefix. Nothing silently overwrites the retained original source.
- `orderStatus` contributes only identity corroboration in native mode. Its
  filled/remaining/average price fields stay in private source and never create
  execution or commission facts. Read-only mode retains its original behavior.
- Fees link by exact execId. Before a matching fee is observed, `fee_for()`
  returns None. Explicit supported zero is distinguishable from missing.
  Fees received first remain orphan observations until an execution matches.
  Missing fees/orphans keep the report INCOMPLETE; there is no timeout-to-zero.
- Native arrival sequence and packet identity are retained. Exchange execution
  time remains its original string; local receipt time remains separate. Native
  float hex representation and Decimal quantity representation survive capture.
  Broker time, cumQty and avgPrice are not used to fabricate a gap-free ledger.
- A revision suffix other than `.01`, malformed/uncertain execId relationships,
  or another execId in the same last-period family quarantine the entire prefix.
  Both original and correction evidence remain; no replacement, addition or
  financial correction is attempted. Pending price revision, model allocation,
  liquidation, economic-value rules, option lifecycle, unsupported currencies,
  rebates and unsupported source fields fail closed.

## SDK 1052.1 compatibility and packet validation

The opt-in bootstrap catalog adds executionDetailsProtoBuf (211),
executionDetailsEndProtoBuf (255) and commissionAndFeesReportProtoBuf (259), paired
with the Classic callbacks in the same packet. Every consumed identity, execution
value, fee amount/currency and supported metadata field requires native presence,
including explicit zero/false/empty values. Unknown protobuf fields, wrong types,
missing/duplicate halves or representations that disagree quarantine the prefix.
Only one Classic projection enters the Reducer per dual-dispatched packet.

The official 1052.1 End callback incorrectly uses the parameter name
`executionDetailsProto` and the ExecutionDetails annotation, while its decoder
dispatches ExecutionDetailsEnd. The compatibility check validates that precise
quirk and uses the wrapper's imported End generated type and descriptor. It does
not infer an absent reqId. This is narrow pinned-version support, not a generic
annotation or presence bypass.

The SDK's OptionExerciseType enum is retained as inert type/name/value data in
native mode. It is never imported or reconstructed on replay. STK protobuf may
leave strike at SDK UNSET_DOUBLE; that sentinel remains in the source, not zero
or a price. Required conId/security/currency/execution/fee fields still require
presence. Default read-only source encoding does not enable this enum extension.

Native callbacks require a matching packet envelope. While any packet is active,
no native consistent report is exposed. `_end_packet(validated=True)` is required
after full decoding/validation; an omitted/false validation latches quarantine.
The reviewed complete-Classic-consumption decoder is reused by the SDK verifier.
An SDK callback before a trailing-field error cannot certify its packet. These
are trusted caller validation boundaries, not proof of broker origin or write
causality. No ingress/request authorization window is synthesized for this mode.

## Reports and limits

`CallbackBridge.native_observation()` is a view of the same captured prefix and
Reducer result. Outcomes are INCOMPLETE, QUARANTINED or CONSISTENT_UNVERIFIED.
The ordinary Observation never reports scoped COMPLETE in native mode.
`execution_authorized=false` and `stream_complete=false` are permanent, and
Boolean use raises. End markers cannot prove fee finality or execution-history
coverage. Disconnect, stale generation, clock/byte/record bounds and evidence
loss prevent consistent reporting. Limits are the existing Bridge limits.

Public JSON contains only fixed status/flags and observation counts. If no
valid snapshot is available, counts are null, not zero. Account IDs, execIds,
order references, native times, source bytes and amounts remain private. Retained
callback bytes preserve the SDK source projection, including protobuf presence;
external Wire evidence remains the source of original transport packet bytes.
No private evidence file is read or populated by the native bridge itself.

## Verification and remaining limitations

`tests/test_ibkr_native_execution.py` uses only fictional SDK-shaped fixtures.
`tools/verify_ibkr_native_execution.py --sdk-source <official-pythonclient>` runs
under `python -I`, uses the existing pinned 235-file stage_sdk manifest, and
denies real socket operations via audit hook. Existing FakeSocket delivers
fragmented fictional ingress; it sends no bytes and opens no connection. The
reviewed quiet decoder suppresses SDK raw-field logging. Existing scoped,
bootstrap, callback, runtime and H1/H2 remediation SDK verifiers check regressions.
Actual counts and full-suite results are recorded in PROGRESS.md and delivery.

No authenticated Paper identity, funding admission, execution authorization,
fee finality, settlement, cross-day recovery or financial completeness is
established. This milestone does not connect native evidence to SQLite booking,
FakeObservation or a permit issuer. Source labels and replayed local consistency
are not independent broker authentication. Paper Execution and Live Trading
remain **NO-GO**, pending separate design, implementation, audit and authorization.
