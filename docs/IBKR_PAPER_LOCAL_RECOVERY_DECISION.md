# Paper-only local pre-send recovery decision

Date: 2026-11-23. Baseline: main `8b5fab7dc6d23a321c26e94610e6d307c8582943`
(merged PR #83). Its tree matches reviewed PR head `33cd2bdd4547714b9e150bd99dbba235de52a79a`.

**GO for a default-disabled, separately identified recovery policy and complete
functional-successor implementation. NO authorization for actual closure,
connection, orders, deployment, TWS changes, spending or Live trading.**
Implementation delivery requires independent Astra High review and synthetic
acceptance. This document does not certify the present real Slot's eligibility.

The Owner supplied a summary of a previous chat-only Historical NOT_SENT Slot
Closure Decision Review. It was treated as an unverified lead, not an authenticated
audit artifact. The implementation decision independently checks the original Git
source, current state transitions, existing diagnosis and compatibility documents.
An independent Astra High decision reviewer also examined that causal argument;
this preliminary decision review is separate from implementation acceptance.

## Three distinct trust claims

| Layer | Accepted premise and check | What it does not establish |
| --- | --- | --- |
| Local execution | Honest Owner, reviewed isolated launcher/runtime, pinned SDK, faithful OS/SQLite; original code commits declaration before invoking order send | These hashes do not prove which bytes a compromised machine executed |
| Original evidence | Complete retained canonical history, prior preserved checksum, exact replay, Owner's personal knowledge of uninterrupted provenance/custody; cooperating writers use existing locks | Ordinary SHA-256 chains are consistency checks, not tamper-proof or independently authenticated evidence; wholesale rollback plus rewritten anchors is outside this trust model |
| Broker account | Fresh #83 account/positions/open-orders/capacity checks and honest current premises before a separately authorized successor | Account-global historical completeness and other clients/manual activity remain NOT_VERIFIED; current empty snapshots do not exclude historical or concurrent external activity |

This is a personal, supervised Paper functional experiment, not an adversarial
multi-user trading control. Unknown provenance cannot be replaced by willingness
to accept risk. If the Owner cannot personally confirm the historical facts, the
local policy remains blocked. No new Broker request can repair missing local
provenance merely by showing empty current orders.

## Original causal evidence and applicability

Original commit: `025cbb534304ad25c1a4bd7c25b5a8b7da356d65`.
Independently recomputed 147-file source inventory:
`d515156a42b4863144ce9ed533d39f8741150b742945a7b1931797b7dcc37063`.
Original documented checkout: `/private/tmp/alphaforge-spy-probe-owner-preflight-025cbb5`.
Its original path-plus-source deployment checksum independently recomputes to
`08f7fa93e84561dde1e36c6ee25e11dac41e3acafddb03ad3ae00791da8c5674`.
These exact pins are allowlisted; arbitrary 64-character hashes are insufficient.
Python 3.12.16, SDK 1052.1 and protobuf 7.36.2 provenance remain explicit Owner
facts, not facts reconstructed by the Slot checksum.

In that original source:

- `paper_buy_runtime.py:286` rejects AccountSummaryEnd without SettledCash.
  Callback failure is latched; `_pump` rejects even if an SDK layer returns after
  reporting an error. Acquisition `_wait` at line 626 must finish before review,
  final approval and dispatch at lines 659–671.
- `paper_buy.py:263–273` commits `send_declaration`, POTENTIALLY_SENT and consumed
  approval before calling send. SQLite append commits journal/checkpoint together
  with synchronous FULL. There is no failure branch that restores NOT_SENT.
- `wire_transport.py:378–396` records write_begin before physical send and retains
  incomplete outcomes. This trace is memory-resident until final persistence;
  its absence alone is not proof. Durable declaration is the conservative boundary.
- Teardown stops the Slot, closes the boundary and persists final capture. Missing
  native.sqlite3 alone proves nothing: an attempted send without confirmed permId
  can also leave no native database.

Existing diagnosis/compatibility documents report NOT_SENT/CONFLICT, one BROKER
acquisition-failure entry, 26 wire records/42 callbacks, no approval/order ID/
declaration/order write, and successful exact fixed-SDK replay. They report prior
read-only inspections, not new observations in this task. The real Slot was not
read here. Event counts alone are never eligibility criteria.

The new verifier requires the original strict header and exact deployment pins,
Paper identity and SPY functional scope, original reservation/initial state,
exactly the supported acquisition-failure entry, no approval/order/declaration,
complete wire/callback correspondence, exact request bytes, no partial/unpaired
writes or unconsumed ingress, and the exact missing-SettledCash failure. Any native
artifact/sidecar, conflicting evidence, unknown outcome, unsupported failure,
missing data or provenance uncertainty blocks. No generic exception classifier
turns arbitrary NOT_SENT/CONFLICT into eligible recovery.
The retained teardown bound must not be in the future at assessment/approval;
replay also rejects a closure timestamp earlier than that bound. Internal clock
ordering alone is not sufficient to accept a future-dated historical capture.

## Separate policy, separate authority

Policy: `paper-local-presend-recovery-v1`. The old Broker-history policy remains
default and still requires its original full-history review. No fallback occurs.
The new policy does not assert that its evidence passes that old policy.

Use only the existing source-pinned `tools/ibkr_paper_buy_workflow.py` entry.
The new selector `--paper-local-presend-recovery` is accepted only together with
`--assess-presend` or `--resolve-presend` and `--original-slot-sha256`. The latter
must come from a preserved prior inspection. It is not an approval and must not
be generated from today's candidate merely to pass the check. No real action
command or approved source digest is supplied by this development decision.

Assessment has no authority. Closure holds the existing canonical Slot lock and
original client lease, validates the prior bytes and full replay, displays the
exact evidence/policy/premises, and requires fresh controlling-TTY consent.
After consent it rechecks source, lease, bytes and replay before one atomic append.
The original header, identity, event prefix and file remain. Only the old unused
reservation is released; its identity and authorizations remain retired. Duplicate
closure is rejected and cannot release again. Recovery replay grants no execution.

A later invocation must explicitly select #83's `paper-functional-acceptance-v1`,
obtain fresh terms/connection/premises consent and claim exactly one new identity
in the same canonical journal. The allowed financial profile is bound into the
claim and checked again against the successor header during replay. Strict,
unknown and Live profiles cannot inherit local-recovery eligibility. The existing
standalone fresh-Slot entry still cannot bypass the occupied canonical file.

The successor retains #83 identity, empty complete current positions/open orders,
native capacity, USD 2,000 planning ceiling, quote, XNYS session, Risk/Stop,
source/lease, final exact order approval and per-physical-write checks. A failed
claimed successor remains consumed; this policy does not recursively recover it.
Declaration-only, partial writes and UNKNOWN remain blocked with reservations.
The shared successor persistence adapter also fences itself before every durable
append and clears that fence only after its in-memory state/prefix advance. A
commit-return exception or bookkeeping interruption cannot append stale cleanup
over a committed declaration. This closes an inherited evidence-consistency
failure exposed by the new synthetic boundary tests.

## Additional risks accepted only within this policy

Removing the requirement for account-global zero-activity historical reports
removes that additional corroboration. An undisclosed historical external order,
later correction or current external activity can exist; fresh current snapshots
and honest premises reduce exposure uncertainty but do not eliminate it. Local
leases cannot exclude remote clients. Incorrect historical custody statements,
whole-history replacement with matching rewritten checksums, a compromised
runtime, or storage that violates durability can invalidate local non-send.
The policy makes these limitations explicit instead of calling a hash chain an
immutable proof. Any known contradiction keeps blocking; uncertainty about an
essential local premise is not an accepted waiver.

The functional profile also retains settlement/financing NOT_VERIFIED and false
strict_contract_pass; its fee reserve is a planning amount, not a guaranteed fee
cap. Original Broker-history status remains NOT_VERIFIED in recovery. This policy
is prohibited for Live trading and does not authorize general financial recovery,
multiple automatic attempts, automatic exit, new clients or a replacement Slot.

## Acceptance obligations

Synthetic tests must exercise successful closure through the actual launcher and
fresh functional successor, plus declined/interrupted/expired approvals; wrong
source/deployment/account/profile/anchor; unsupported errors; declaration and
partial-write rejection; incomplete evidence and native conflicts; replacement
during review; closure and successor crash-before/after-commit; concurrent owners;
duplicate recovery/claims; immutable historical prefix; and replay downgrade
attacks. Existing strict and #83 physical-write/Risk tests must remain passing.
Tests never use real state or infer real Broker success. Actual results and
independent review scope are recorded separately before PR delivery.
