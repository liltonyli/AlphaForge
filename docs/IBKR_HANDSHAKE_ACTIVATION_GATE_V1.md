# IBKR Paper handshake activation gate V1

Development is OFFLINE ONLY. Independent Astra High acceptance is pending.
No real TWS connection or real human/account preflight was used in development.
Paper execution and all Live trading remain **NO-GO**. A real handshake still
requires separate per-attempt operator authorization after independent review.

Base: `8b11d79f13239c87f02ba5d5063fd5de55012075` (merged PR #47). Branch:
`feature/ibkr-paper-handshake-activation-gate-v1`. Worktree:
`/private/tmp/alphaforge-ibkr-activation-gate-v1`. PR #42–47's Collector, Runtime,
Wire, SDK decoder/encoder, Bridge, reducer and lease are reused. There is no
second acquisition/transport implementation or trading state machine.

## Entry point and scope

`tools/ibkr_handshake_once.py` delegates to `alphaforge.ibkr.activation_gate.main`.
Import is inert. There is no --yes, approved boolean, credential option, account
argument, environment authorization or saved approval-file input. The ordinary
Phase 1 CLI and project dependencies are unchanged. Earlier handshake documents
describe the historical absence of this entry point; this revision supplies it.

The production entry point requires isolated macOS Python 3.12.16, protobuf 7.36.2,
and explicit existing official SDK 1052.1 source. The same 235-file manifest/setup
hashes pinned by the prior SDK verifiers are checked. Provisioning copies only
verified Python bytes into a temporary import root and checks runtime version and
import origin. setup.py is hashed, never executed; nothing is installed. Existing
ibapi imports are rejected. A matching version label alone is insufficient.

SDK and environment integrity are checked before the authorization prompt. A real
controlling /dev/tty is required; redirected stdin cannot approve a run. TTY input
has echo disabled and restored on all exits. The operator first confirms the exact
pinned account through hidden input, then types the displayed one-attempt phrase
containing a random attempt ID and SHA256 of the exact intent. The intent binds
operation, full configuration, preflight evidence, pinned SDK hash, reserved lease
epoch and explicit UTC/monotonic expiry. A previous run's phrase cannot approve a
new intent, and an empty/boolean/mismatched/expired response grants nothing.

The intent is durably written before approval. Approval lasts at most 120 seconds
for human input; the existing receipt's shorter deadline is at most the configured
handshake duration (maximum ten seconds) and never extends that approval expiry.
Fresh preflight is rechecked after human input. The adapter is constructed only
then, so review time does not consume its acquisition clock. The original one-use
receipt binds one generation and the already reserved lease epoch. A small lease
acquisition seam transfers that same owned lease to the existing Runtime; it does
not release/reacquire ownership across the prompt. Existing non-launcher behavior
retains its default lease acquisition.

The existing handshake-only boundary permits protocol hello, startApi and physical
disconnect. It rejects summary, position, order, market-data and configuration
queries, order placement/cancellation/modification, automatic binding and whatIf.
Native initial callbacks never advance into data acquisition. A later data phase
requires separate implementation/authorization; there is no retry, reconnect or
Live fallback in this launcher.

## Operator preflight for a future authorized attempt

The operator must independently inspect the actual current Paper TWS session,
exact single DU/DUR account number (never the Paper Trading Username), actual TWS
build, enabled Read-Only API, disabled automatic
order binding, configured 127.0.0.1:7497 endpoint and selected nonzero clientId.
Check unrelated clients and master/automatic-order-download settings; the local
lease excludes cooperating AlphaForge processes only. Stop if any fact is unknown,
false, ambiguous or inconsistent. Do not disable Read-Only or submit an order as
a diagnostic. No credentials belong in the preflight.

Create the preflight JSON and evidence root privately outside every Git worktree:
parent/root directories must be owned by the current user with mode 0700; the
preflight must be a regular, single-link, non-symlink 0600 .json file, at most
16 KiB. A .env file is not accepted. Unknown/duplicate JSON keys are rejected.
Replace the placeholders below only for a future explicitly approved run:

```json
{
  "operation": "ibkr_paper_handshake_only",
  "host": "127.0.0.1",
  "port": 7497,
  "profile": "paper_tws",
  "account": "<EXACT_PINNED_PAPER_ACCOUNT>",
  "client_id": 5,
  "timeout_ns": 10000000000,
  "observed_at_utc": "<FRESH_UTC_ISO_TIMESTAMP>",
  "tws_build": "<ACTUAL_OPERATOR_CONFIRMED_BUILD>",
  "paper_session": "OPERATOR_ATTESTED",
  "readonly_api": "OPERATOR_ATTESTED",
  "automatic_binding_disabled": true,
  "client_id_checked": true
}
```

ClientId 5 is an example, not a reservation or authorization. The timestamp must
be explicit UTC, not future-dated and no more than five minutes old at admission
and after approval. OPERATOR_ATTESTED requires actual operator inspection; it is
not an automatic API verification state. UNKNOWN/BLOCKED settings fail admission.

Only after separate authorization and independent acceptance, a human terminal
could invoke the entry point using the existing locked project venv:

```sh
.venv/bin/python -I tools/ibkr_handshake_once.py \
  --preflight /private/path/preflight.json \
  --sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient' \
  --evidence-dir /private/path/evidence
```

This command is documentation, not authorization to run it in this development
task. The source path is explicit; there is no SDK discovery or credential loading.

## Evidence, failure and retained ownership

Each attempt creates an exclusive 0700 directory and exclusive 0600 intent,
approval, raw and result JSON files. Writes complete, fsync and never overwrite
existing files. The total journal is bounded to 16 MiB; existing callback/Wire
event, frame, queue, count and byte bounds remain active. Private raw evidence
contains original Wire bytes/times/sequences and frozen native callback sources.
It is sensitive, never printed and must remain outside Git with operator-managed
retention. SDK source provisioning has independent file/count/total-byte bounds.

Public output contains fixed redacted diagnostics: attempt ID, generation, lease
epoch, negotiated version, exact account MATCH/MISMATCH/UNKNOWN result, counts of
actual connection/close attempts and confirmations, callback count, wire digest,
closure/release status and reviewed problem codes. Account IDs, raw payloads,
preflight paths and arbitrary exception messages are not printed. MATCH only
compares acquired native account text with the pin; it does not authenticate Paper.

During SDK failure/interruption the existing close path is attempted, then raw
evidence/result are saved. Missing approval, validation or persistence failure
returns BLOCKED; absence of a record does not prove a connection never occurred.
A failed physical close produces INCOMPLETE, retains the adapter and lease strongly
in the process and blocks another run. The CLI remains alive for manual investigation
even if the terminal disappears. It does not automatically retry or force-unlock.
Explicit operator Ctrl+C termination lets the OS close process descriptors; a
crash/process exit cannot preserve a process-local flock. Such a run remains
INCOMPLETE and needs investigation plus fresh approval before any later attempt.

## Remaining real-runtime limits

TTY presence and a typed nonce are an operator-control boundary, not cryptographic
human identity or an OS sandbox against hostile same-user Python/PTY automation.
The pinned local environment and launcher are trusted. Operator-confirmed build,
Paper session and Read-Only settings are claims; a port, DU/DUR prefix, SDK handshake,
MATCH or OBSERVED result alone cannot authenticate Paper. Public Paper/Read-Only
states remain UNKNOWN, financial completeness and execution permission false.

Only reviewed NextValidId/ManagedAccounts/ErrorMessage protobuf/classic pairs are
supported by the [handshake adapter](IBKR_HANDSHAKE_ONLY_V1.md); missing fields,
inconsistent halves and all other protobuf callbacks still fail closed.
Unsupported automatic account/order callbacks, exact-account differences, missing nextValidId, delayed
callbacks and pending ingress at close can still prevent OBSERVED. Fake sockets
prove offline behavior only. Negotiated server version is bounded by SDK 100..226;
actual TWS compatibility and server-side causality remain unverified.

The SDK's presence-aware configuration readback requires server >=219, but
reqConfigProtoBuf is forbidden here. No configuration updates exist. Missing,
false or unsupported Read-Only evidence cannot elevate authority. There is no
account-wide financial/order exposure observation in this stage.

## Offline verification

The actual production SDK provisioner and launcher core are tested with controlled
fake peers, typed synthetic human input and fictional account evidence:

```sh
/usr/bin/sandbox-exec -f /private/tmp/alphaforge-ibkr-runtime-evidence/offline.sb \
  /usr/bin/env -i PATH=/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 \
  /Users/tonyli/Desktop/AlphaForge/AlphaForge/.venv/bin/python -I \
  tools/verify_ibkr_activation_gate.py \
  --sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient'
```

The existing external OS profile denies network and credential/keychain reads;
the verifier also denies Python socket audit events before imports. It never
invokes the real interactive launcher or connects to TWS. Final developer results
are in PROGRESS.md, separate from pending independent Astra High acceptance.
