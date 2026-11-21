# Offline pre-send resolution candidate V1

Historical scope note: the separately reviewed increment is described in
[IBKR_PAPER_BUY_OWNER_WORKFLOW_V1.md](IBKR_PAPER_BUY_OWNER_WORKFLOW_V1.md).
The original candidate contract and audit below are retained; they do not by
themselves accept or authorize the later launcher/successor integration.

This is a candidate library, not an activated resolution service. No real Slot,
native journal, private Proposal/Evidence, Broker or TWS was accessed or changed
during development. There is no command-line entry, deployment, real resolution,
new order, cancellation, Live access, automatic retry or automatic successor.
Existing `ibkr_paper_buy_once.py` continues refusing **every** existing Slot.
Zero spending is authorized. Development and research capital remain separate.

## Supported legacy failure

`assess_presend` acquires the existing StateStore lifetime file lock and original
client lease. An active cooperating issuer or another resolver blocks inspection.
The canonical Slot must remain at its original path, with its original header
and journal. No delete, rename, reset, migration or replacement operation exists.
StateStore checks its schema, journal hash chain, materialization and checkpoint;
the shared Slot replay checks journal-to-checkpoint projection.

The narrow eligible shape is one legacy V1 BROKER acquisition-failure record:
NOT_SENT/CONFLICT, approval never prepared or consumed, no order ID, no Broker
acknowledgment, no send declaration, and original principal/fee reservations.
Its sole diagnostic must be `buy_receive_validation_failed`, with complete raw
wire and callback captures reproducing missing SettledCash at AccountSummaryEnd.
UNKNOWN, POTENTIALLY_SENT, PREPARED, any native file/lock/sidecar, order/fill
evidence, other diagnostics, unconsumed ingress, or inconsistent history blocks.

Replay uses the supplied pinned official SDK 1052.1 without constructing a
transport, connecting a client or starting a reader. It parses every inbound
length-framed byte, requires an entire handshake and supported server version,
and replays all packets with the original request-completion windows. Each
callback's complete encoded source, packet/message identity, sequence and
monotonic acquisition time must match. The complete handshake must follow the
API hello write and precede startApi. connectAck cannot predate completed startApi;
every application callback must be no earlier than acquisition of its own
packet's final wire fragment. Initialization callbacks must complete before the
account-summary request begins; both account and next-order-ID initialization
must be present. Subsequent callbacks cannot precede completion of all five
acquisition requests. These checks also cover callbacks captured before the
expected summary failure. Wire monotonic timestamps must be nonnegative.
The last callback must be the one
connectionClosed callback. Missing records and leftover framing/packets reject.
The first and last callback timestamps remain retained, not renewed by replay.

Every write_begin must pair with one complete outbound receipt with full byte
count. The complete write inventory is API hello, startApi, account summary,
positions, all-open-orders, contract details and market data, in that order.
The official encoders regenerate those exact request bytes from the original
Proposal/client binding; labels or hashes alone are insufficient. Partial writes,
unpaired receipts, changed payloads, duplicate operations and placeOrder reject.
Both Classic and Protobuf callback sources are exercised with synthetic data.

This supports qualifying **old** V1 captures, without fabricating a retrospective
seal or modifying them. It does not establish that the actual historical Slot
qualifies: this implementation never inspected that Slot. Local completeness
still rests on the reviewed acquisition source and trusted single-owner process;
matching bytes do not authenticate Broker identity or hostile local evidence.

## Historical Broker evidence and Owner review

A current empty open-orders snapshot is never accepted as historical evidence.
The separate `HistoryReview` requires original historical orders and executions
documents, all pages, exact account, all clients and manual activity, all order
states, corrections/allocations, and continuous coverage beginning no later than
Slot creation and ending **after** the final teardown callback. The teardown UTC
bound uses the retained wire UTC/monotonic anchor plus the final callback delta,
rounded upward. Original bytes, page-number inventory, source hashes, exact
coverage, review time and zero-row transcription are retained in the resolution.
Missing pages, duplicates, changed sources, wrong account, filters, current-only
scope, observed order/execution rows or insufficient coverage block.

The manifest format `owner-broker-history-review-v1` is explicitly a human review
transcription. It is **not** represented as an IBKR export format. The software
does not parse arbitrary original reports or independently authenticate their
contents/completeness. The Owner must personally compare every original page and
explicitly affirm every `HISTORY_PREMISES` statement. Hashes bind reviewed bytes;
they are not evidence that those bytes came from IBKR. Accordingly the result is
`ELIGIBLE_UNDER_OWNER_HISTORY_REVIEW`, with `broker_history_verified=false` and
`execution_authorized=false`, never an unconditional no-order proof. If this
explicit human adjudication trust boundary is unacceptable, resolution must
remain BLOCKED until an independently reviewed historical evidence adapter exists.

No UI or file-import mechanism authenticates this human action in the candidate.
The library follows the existing trusted local Python model; arbitrary Python
can manufacture dataclasses and is not an authenticated operator. A future real
resolution integration must independently review the exact deployment and
controlling-terminal approval path. There is no real resolution authority in this
software-development task, and no such integration was enabled.

## Append-only closure and successor state

`close_presend` revalidates evidence and both leases, then requires a fresh,
short-lived `CLOSE_PRESEND` approval over the exact candidate content, with its own
nonce. A normal BUY approval is a different type and purpose and cannot be
replayed. One StateStore transaction appends a RECOVERY resolution and updates
the checkpoint: the original identity is permanently CLOSED_PRESEND, its approval
is consumed, and its principal/fee reservations are released exactly once. The
original header, original reservation amounts and original entries survive.
Repeated identical closure returns ALREADY_CLOSED without another append or
release; conflicting repeats reject. A crash before commit retains reservations;
after commit recovery observes the entire closure. No unknown outcome releases.

`claim_successor` reserves one new session/key identity in the **same original
Slot**, for the same account/client. It requires a different approval nonce,
purpose `CLAIM_SUCCESSOR`, exact new Proposal, and approval issued after closure.
The claim is durable and single-use; no second claim, old identity, old approval
or repeat is accepted. This is a reservation of eligibility, not reservation of
cash or authority to issue an order. Recovery still reports execution disabled.
The old launcher retains its exists gate. No new launcher is supplied; a future
reviewed launcher must consume the same durable claim and acquire fresh financial
evidence and exact runtime consent. It cannot create a different Slot to bypass
the original journal. An interrupted claimed successor remains claimed and
requires a separately reviewed resolution, never automatic rearm.

StateStore locks are cooperative and local, not account-global or cross-host
fencing. Existing source/deployment selection and owner exclusivity assumptions
remain. Neither closed state nor a successor claim solves SettledCash acquisition,
settlement, fees, permissions, D2/D4 proof or the original execution constraints.

## Verification

Only fictional private temporary Slots, fictional history bytes, FakeSocket and
the pinned SDK were used. The verifier installs a Python socket audit denial and
was run inside the existing macOS deny-network sandbox. Synthetic coverage
includes complete legacy replay, changed/missing wire/callback sources, partial
writes, order/fill IDs, history scope/page/coverage failures, active locks, native
evidence, replayed approvals, two concurrent resolvers, and child-process exits
before/after the resolution transaction. Actual results and remaining external
acceptance requirements are recorded in `PROGRESS.md`. Independent review is
separate from the implementation checks and grants no Owner runtime permission.
