# Offline H1 TWS configuration evidence compatibility V1

Status: **offline compatibility only; actual H1 execution admission unresolved**.
Base: `5446ac81c22674da02d63de13f475c5208b1c5e0`.
Paper Execution and Live Trading remain **NO-GO**.

## Interfaces and reuse

[config_evidence.py](../src/alphaforge/ibkr/config_evidence.py) adds:

- `configuration_schema(wrapper_type, sdk_version=...)`: extracts the generated
  ConfigResponse type from the official EWrapper callback annotation. It checks
  SDK 1052.1, application schema version 1, callback signature and exact SHA256
  fingerprints of ConfigResponse.proto, ApiConfig.proto and ApiSettingsConfig.proto.
- `ConfigurationRecord`: the original bounded Protobuf payload plus an unchanged
  Callback Bridge `Capture`. These are supplied sources, not a network receipt.
- `configuration_source_sha256(records)`: exact source and capture-metadata content
  binding, not provenance authentication or an acquisition seal.
- `assess_configuration_evidence(records, claim, expected, schema,
  evaluated_at=...)`: deterministic claim assessment, with `ConfigurationExpectation`
  and the existing M1 `ConfigurationClaim`/IBKR Binding and Provenance types.

The implementation reuses [Callback Bridge](IBKR_CALLBACK_BRIDGE_V1.md) Capture,
source encoding/decoding and `ProtobufEvidence`, existing graph validation and
consistency outcomes, and canonical content hashing. It does not duplicate SDK
parsing, Collector, reducer or transport. Parsing uses the supplied official
generated type's FromString; compatibility tests additionally route the original
payload through the actual official Decoder and unchanged Bridge wrapper.
ConfigResponse has only a Protobuf callback, without a Classic callback pair.
The existing Bridge snapshot still classifies this callback as unsupported;
its raw capture can be examined by this separate offline validator without
promoting the snapshot to COMPLETE or changing the production callback inventory.

No SDK is imported by the validator. Generated types are trusted supplied Python,
not a same-user security sandbox. Use existing `sdk_source.stage_sdk` to verify
all 235 source hashes, setup hash, Python 3.12.16, SDK 1052.1 and protobuf 7.36.2
before supplying the real types. Descriptor equality alone does not authenticate
source origin against hostile in-process Python.

## Exact native contract

The pinned SDK maps IN.CONFIG_RESPONSE=110 to `configResponseProtoBuf`; its
Protobuf Wire message ID is 310. Required fields are:

| Path | Schema detail | Required behavior |
| --- | --- | --- |
| ConfigResponse.reqId | Optional int32, field 1 | Explicit presence and exact expected request ID; a match is correlation consistency, not proof that a request was sent. |
| ConfigResponse.api | Optional message, field 4 | Must be present. |
| api.settings | Optional message, field 2 | Must be present. |
| settings.maintainAndResubmitOrdersOnReconnect | Optional bool, field 31 | Explicit presence and exact Boolean type. The absent getter false is never interpreted as disabled. |

The generated Python type's module is `ConfigResponse_pb2`, despite importing it
through ibapi.protobuf. Missing required fields are INDETERMINATE; explicit false
may be CONSISTENT_UNVERIFIED, while true or a contradictory setting claim BLOCKS.
Only claimed server versions 219..226 and SDK 1052.1 are supported. Unsupported
SDK/server versions BLOCK; wrong schema/type or malformed payload is rejected.
This does not verify negotiated runtime compatibility with a real TWS server.

The source payload must equal both the frozen callback's Protobuf bytes and the
deterministic reserialization after unknown fields are discarded. Unknown fields,
duplicate scalar encodings, conflicting merged submessages and noncanonical
encodings therefore fail closed. No hand-written Protobuf decoder is introduced.
This deliberately narrow canonical-form requirement may reject legitimate
noncanonical TWS output; actual compatibility is unverified, never silently
normalized into success. Other known configuration fields are retained in the
source but not interpreted as permissions, Read-Only status or financial facts.

Exactly one response is supported: even identical duplicate responses BLOCK.
Capture sequence/packet identity, Wire ID, generation and explicit local receive
interval must be consistent. Original source is not rewritten. Payloads are at
most 16 KiB, encoded captures 64 KiB each, and at most two records may be examined
to diagnose duplication; excess inputs reject without truncating into success.

## Time, binding and result isolation

Caller expectations bind exact account/session/clientId/owner/epoch/lease/database/
revision, TWS instance/build/endpoint, server version, generation, request ID and
configuration version. Provenance binds source content, original UTC acquisition
interval, verification time and exclusive expiry. Maximum source age is explicitly
selected, greater than zero and at most five minutes; equality at age/expiry denies.
Future/reversed/non-UTC metadata rejects. Stale evidence, mismatch, revocation,
restart, reconnect or relevant configuration change invalidates consistency.

All metadata is supplied, not acquired. Only explicitly synthetic provenance can
reach CONSISTENT_UNVERIFIED in this offline profile; Broker labels are not upgraded
into authenticated evidence. Matching bytes, request IDs, pins and field values
cannot establish the current TWS instance, account ownership, Paper identity,
human identity or the absence of outside activity. Coherent fabricated captures
and metadata remain outside these consistency checks' guarantees.

Every report permanently exposes `funding_admitted=false`,
`execution_authorized=false`, `trading_authorized=false`, `authenticated=false`
and `h1_admitted=false`. Boolean conversion rejects. Public JSON contains fixed
redacted diagnostics, not identity, source payloads or an admission token. No
adapter converts this report into M1 evidence, financial admission or a permit.

`reqConfigProtoBuf` is not added to any production outbound allowlist.
`updateConfigProtoBuf`, configuration writes and Read-Only setting changes remain
forbidden. There is no new client, launcher, query, connection or execution path.
[Scoped Acquisition](IBKR_SCOPED_REMEDIATION_V1.md), Wire, SDK boundaries, Callback
Bridge, M1, funding, Risk, Kill Switch and all execution flags remain unchanged.

## Synthetic verification

Ordinary pytest runs metadata/isolation tests without discovering vendor source;
53 SDK-specific cases explicitly skip unless the verified opt-in fixtures exist.
The following opt-in command executes all 73 focused cases, with the actual pinned
SDK decoder/schema, existing FakeSocket, SDK framing reader and Wire message
extractor. No EClient or real Wire connection is constructed, and no outbound
method is invoked. Python socket audit events are denied before imports; this command also
applies OS network denial:

```sh
/usr/bin/sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  /Users/tonyli/Desktop/AlphaForge/AlphaForge/.venv/bin/python -I \
  tools/verify_ibkr_config_evidence.py \
  --sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient'
```

The path is the explicit official software source, not private account evidence.
No SDK installation, vendor copy in Git or dependency/lockfile change is required.
Actual results and affected regression scope are recorded in PROGRESS.md; SDK
schema success is not real-runtime validation or independent acceptance.

## Future separately authorized read-only query prerequisites

Here “GET-only” means the TWS API's read-only `reqConfigProtoBuf`, not an HTTP GET
endpoint or a new HTTP transport. It is **not enabled by this implementation**.
Before proposing an actual readback:

1. Obtain independent audit acceptance of this offline revision and a separately
   reviewed acquisition design; obtain explicit operator authorization for that
   bounded read-only attempt and any scoped Wire/launcher changes.
2. Independently establish the current Paper account/session and exact TWS
   instance/build/settings, supported SDK/server, client lease/ownership and
   operator intent. Preserve Read-Only API and disabled automatic binding; do not
   infer Paper identity from ports/prefixes or change settings to diagnose them.
3. Specify exactly one correlated request and bounded response/acquisition window,
   original physical payload and Bridge capture provenance, UTC/monotonic clock
   relation, currentness/revocation and invalidation after restart/reconnect/change.
   Verify canonical compatibility on the actual session without assuming it.
4. Audit the narrowly scoped outbound method/message gate, callback ownership,
   error/timeout/duplicate handling and physical disconnect/fencing. No automatic
   retry, reconnect, configuration write, order request or Live fallback.
5. Independently review and retain authentic current-session evidence before any
   later H1 execution admission. A successful readback alone still cannot satisfy
   D2/D4, complete liabilities/fees, ownership or execution/recovery requirements.

No such acquisition approval, implementation or current-session proof is claimed.
Disabling automatic resubmission does not cancel previously accepted orders;
unknown order state still requires separately authorized reconciliation and
conservative reservation retention. The
[Supervised ADR H1 gate](ADR_IBKR_SUPERVISED_PAPER_EXPOSURE_V1.md) and
[Funding Decision ADR](ADR_IBKR_PAPER_FUNDING_DECISION_GATE.md) remain in force.

Official references supporting the existing semantics and SDK method names:
[ApiSettingsConfig](https://www.interactivebrokers.com/docs/tws-api/protobuf/api-settings-config)
and [Setting Management](https://www.interactivebrokers.com/docs/tws-api/doc/setting-management).
This milestone verifies pinned local SDK facts, not a new financial feasibility
study or actual Broker state. Paper Execution and Live Trading remain **NO-GO**.
