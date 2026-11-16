# Offline supervised order lifecycle V1

Status: synthetic implementation for independent review, not security acceptance.
Funding Admission: **NO-GO**. Paper Execution: **NO-GO**. Live Trading: **NO-GO**.
The Supervised Exposure ADR remains **PROPOSED / NOT ACCEPTED**. D2/D4 positive
funding admission and independent proof remain unavailable. This module creates
no accepted financial profile and changes no existing financial contract.

## Verified starting point and integration gaps

Base: `1b247b2776ca70f776ab4579122034f2fbe04486`. Before implementation, GitHub
main matched that SHA, PR #64 was merged to it, and post-merge push CI run
[43808922212](https://github.com/liltonyli/AlphaForge/actions/runs/43808922212)
completed successfully, including Tests and Ruff job `133105972005`.
The independent branch is `feature/ibkr-supervised-order-lifecycle-v1` at
`/private/tmp/alphaforge-ibkr-supervised-order-lifecycle-v1`.

Inspection found these existing capabilities and gaps before implementation:

| Existing component | Existing behavior | Integration decision |
| --- | --- | --- |
| `ibkr.supervised_exposure` | Exact M1 content hashing, round/side/history/exposure and Risk consistency | Recompute raw claims; no issuer or financial approval inferred |
| `ibkr.execution_admission` | Candidate, account, ownership, local zero-inventory and fee scope consistency | Reuse original evaluator and require synthetic declared consistency |
| `ibkr.financial_coverage` | D2/D4 declared coverage; independent proofs permanently indeterminate | Require existing-contract/D2-scope/D4-scope checks; preserve both proof gaps |
| `ibkr.paper_readiness`, `config_evidence` | Source bytes, H1 raw callback, identity/session/time consistency | Recompute from original sources and pinned schema; Paper/runtime remain unknown |
| `paper.fake_models` / `fake_execution` | PreparedOrder, OperatorApproval, FakePermit, Risk reservations, stop/revocation, conservative response handling | Reuse unchanged; add outer exact packet/slot binding |
| `paper.durable_execution` / `storage` | Canonical SQLite lease, journal, checkpoint, one key, pre-send barrier and deterministic recovery | Reuse unchanged, no new tables or economic ledger |
| `paper.one_time_permit` / `owner_session` | Identity-only volatile registry; owned session and consumed capability pattern | Reuse registry directly; keep private canonical core ownership. HTTP owner session is BUY-only and tied to a different profile, so do not adopt it |
| `paper.coordination` | Existing BUY-only readiness coordinator and durable plan | Inspect its persistence/last-chance pattern; do not modify its Alpaca-oriented types to accept IBKR SELL or unverified financial reports |
| IBKR native evidence/persistence | Quarantined supplied native receipts, identity/order/fee checks; no booking/release authority | Preserve unchanged. Do not manufacture native fills from fake acknowledgements or import them into the Risk ledger |

The new integration is `ibkr.supervised_lifecycle`: a fresh, single-slot
`SupervisedSimulation`, pure content helpers, and recovery-only `SimulationRecovery`.
It deliberately has no transport factory, network endpoint activation, real
permit conversion, public rearm after invalidation, account reconciliation,
retry, query loop, resubmit or cancel API.

## Synthetic scope and identity

A `SimulationPlan` carries original M1/M2/M3 inputs, not cached reports. All
provenances must explicitly be SYNTHETIC. Known blockers, missing inputs,
unsupported sources, source-byte disagreement, invalidations and incomplete
financial scopes reject the simulation. Only independent authentication/proof
gaps that the existing evaluators permanently retain are allowed to remain
unverified in this fake-only exercise; they never become positive authority.

The established fake journal requires a UUID account, whereas IBKR claims use a
Paper account label. `initial_binding` explicitly describes their synthetic
association: the lease fingerprint includes the canonical fake UUID, database
ID, absolute path, owner and epoch. The plan includes the Paper label and the
same database/owner/lease binding. This is a fictional mapping, not a production
account mapper or proof of ownership. No original account validator is weakened.
The initial evidence database revision is zero, before journal commands. Later
revisions are the existing canonical store's exact expected-row comparisons;
the input revision is never relabeled as a newly observed Broker snapshot.

Creation checks the supplied unreserved synthetic account against declared
cash, simulated cap, holdings, quote, observation time and equity. Original
financial observations remain snapshots. During this one-slot lifecycle only
the known local preparation adds reservations; it is not a new Broker balance.
The original Risk core remains the sole reservation owner.

## Preparation, consent and handoff

1. `create` validates original evidence before creating a fresh database. The
   initial Kill Switch is ON. `enable_simulation` is explicit and usable once.
2. `prepare` recomputes current evidence and invokes the original Risk and durable
   preparation. The actual timestamp must match the supplied preparation claim.
   Duplicate keys/preparation, even identical, are rejected by this outer API.
3. The caller supplies a `SyntheticApproval` with the existing M1 `ApprovalClaim`
   plus operator ID and a content digest over the complete plan fingerprint,
   exact PreparedOrder (IDs, key, intent, price, quantity, fees, timestamp),
   operator and approval claim. The M1 digest independently binds the round slot,
   full account/session/owner/lease/policy/history content and consent timing.
   Hash helpers are pure; they neither issue consent nor call a transport.
4. `approve` checks both content bindings and raw evidence. It persists an existing
   `OperatorApproval`: consent ID is the full synthetic approval digest and policy
   version is the complete plan fingerprint. It returns an existing volatile
   `OneTimePermit` associated with the existing internal FakePermit. Neither
   object is an IBKR executable issuer. An attempted ambiguous authorization
   cannot be reissued in the session.
5. `dispatch` consumes that outer permit before any handoff attempt, checks exact
   order/evidence/owner/database state, and calls the original durable dispatch.
   SQLite START and PREPARED barriers precede fake emission. The original core
   checks stop, owner lease, revision, revocation, freshness and approval again
   after blocking locks and persistence. Its injected clock also enforces the
   earliest original UTC and monotonic deadlines, including M2 source expiry;
   time-domain tolerance cannot extend a source's monotonic expiration.
6. STOP, revoke, close and explicit lifecycle invalidation have priority latches.
   A stop before handoff blocks it; a stop after possible handoff never erases it.
   Unknown/malformed outcomes retain original cash/share/fee reservations and
   require STOP. Terminal status, timeout and fake fill observations never release
   those reservations. No automatic retry or recovery dispatch exists.

Callers receive copies of prepared orders, protecting canonical order contents
from accidental object mutation. Plan and accepted consent are privately copied.
This remains trusted local Python: it is not a sandbox against arbitrary code
that edits private fields, monkeypatches types or controls all clocks/files.

## BUY, SELL and the settlement boundary

One canonical journal admits one slot only. Tests use the proposed one-share
BUY / separately approved one-share SELL round solely as a fictional envelope.
A SELL requires original synthetic ownership evidence, owned shares in the
independent account baseline, resolved prior-BUY history claims and a new exact
SELL consent. A BUY approval or permit cannot authorize that SELL.

The SELL fixture uses a separately initialized canonical database with an
explicit synthetic ownership baseline. It does not inherit the BUY's fake fill,
release its reservations, or prove cross-database round uniqueness. Global
round/account fencing and a BUY-to-SELL transition backed by actual reconciled
balances are unsupported. The smallest future decision is an independently
accepted settlement/reservation reconciliation contract plus canonical round
ownership before allowing that transition. No such contract is introduced here.

With the one-share, whole-share envelope, a nonterminal partial fill is
mathematically impossible; it is quarantined. Valid multi-share partial results
are covered by the unchanged fake/durable regression tests. Fractional shares
are not enabled to manufacture a partial-fill success case.

## Persistence and recovery limits

No shared schema/codec/profile changes. The existing header durably commits the
full plan fingerprint. Existing order rows and journal commit exact intent/key,
reservations, approval digest and fake dispatch declarations. Original private
source bytes and plan documents must be retained by the operator separately for
an audit; their digest alone cannot reconstruct them or authenticate consent.
Missing retained originals block independent verification and never permit resume.

`SimulationRecovery` opens the same canonical binding through the existing
replay implementation. Historical reconstruction uses only a private playback
fake; the caller's fake receives no sends. Restart clears permits, increments
owner epoch, requires fresh state and leaves Kill Switch ON. The new recovery
surface offers only orders, results, reservations and close. It has no prepare,
approve, rearm, refresh-account or dispatch path, even for a crash before send.

A committed dispatch PREPARED marker without a trusted response is conservatively
potentially sent. A crash after commitment can therefore retain reservations
although the fixture recorded no send. A response committed before application
is validated by original recovery. SQLite commit and a future Broker network
action are **not atomic**. No claim of such atomicity is made for this simulation.
The cooperative canonical path/lease is not cross-host fencing or protection
against coherent rollback of an entire database and all operator pins. Copies,
restores and changing the canonical database require separate recovery design.

## Real Paper Execution Gap Matrix

| Area | Reusable offline component | Missing real evidence / decision | Required separate work and acceptance |
| --- | --- | --- | --- |
| Intent and risk | PreparedOrder, exact canonical hashing, Risk and Kill Switch | An accepted real financial policy and current authoritative inputs | Preserve vetoes; independently review real pre-send use |
| Identity and runtime | M2 raw-source/configuration consistency and pinned native parsing | Authenticated current Paper identity, process/session/connection continuity, external activity coverage | Design accepted authenticity/trust authority and revocation; test wrong/live identity, reconnect and stale callbacks |
| D2 | M3 scope/liability diagnostics | Formal completeness/publication/correction decision and authoritative all-obligation coverage | Explicit operator authorization and independent design acceptance; no zero-by-absence |
| D4 | M3 account/route/plan/category/all-fill diagnostics | Formal fee applicability/all-fill bound decision, delayed fees and corrections | Separate accepted fee contract; planning reserves are not proven bounds |
| Supervised policy | M1 exposure and content functions | ADR remains PROPOSED / NOT ACCEPTED | Separate financial decision and independent approval before any real execution profile |
| Execution authority | Volatile registry and per-order synthetic binding pattern | Authenticated operator consent and executable issuer trust design | New explicit authorization and independent security acceptance; no synthetic-to-real token conversion |
| Native transport | Pinned SDK schema/decoder and read-only evidence contracts | Actual IBKR order ID allocation, contract/order mapping and narrow outbound boundary | Separately authorize and test real transport. No placeOrder, cancelOrder, outbound order allowlist or activation switch added here |
| Pre-send boundary | Canonical journal/idempotency and final stop/expiry checks | Real pre-send authority revalidation, local durability ambiguity and remote-send semantics | Independent race/crash review; never assume local commit plus network send is atomic |
| Unknown response | Conservative fake STOP/reservation semantics | Authentic order/fill/fee correlation and complete Broker history | Explicit operator recovery; no automatic reconnect/replay/resubmit |
| Settlement / SELL | Native evidence quarantine and retained reservations | Module 5 fee/fill reconciliation, independently supported ownership and finalized obligations | Formal booking/release rules and independent testing before sequential BUY-to-SELL |
| Restart / fencing | Canonical lease/replay; future pinned-owner primitives | Module 6 real recovery, restore/clone defenses and account-wide owner continuity | Separate recovery authority, current Broker comparison and security acceptance |
| Permission and tests | Offline FakeSocket and OS-denial harness | Explicit per-order real Paper permission, sandbox limits and accepted test environment | Separate operator authorization and independent acceptance; zero Live or paid authority inferred |

## Verification and review

Run the focused integration suite with an explicitly supplied pinned SDK using
`tools/verify_ibkr_supervised_lifecycle.py --sdk-source <official-1052.1-source>`
under OS network/credential denial, isolated Python and disabled pytest plugin
autoload. It reuses existing fictional fixtures and the existing FakeSocket
native configuration decoder path. Ordinary pytest explicitly skips the native
integration precondition when this opt-in fixture is unavailable; a skip is not
recorded as a pass. Portable permit/transport rejection still runs normally.

Exact final focused and affected regression results, environment and reproduction
commands are recorded in `docs/PROGRESS.md`. Independent audit is pending. No
push, PR, merge, real Broker connection/order, paid service or spending is part
of this local implementation.
