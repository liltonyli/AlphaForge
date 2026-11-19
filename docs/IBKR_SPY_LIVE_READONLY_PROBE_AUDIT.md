# SPY live read-only probe V1 independent technical audit

## Scope and authority

Review date: 2026-11-19. This is an independent Astra High software-boundary review of the candidate on
`feature/ibkr-spy-live-readonly-probe-v1`, based on
`6b13cf0e1b1d72d308cbc4e29a0a2414b8e653e8`. The reviewer did not implement the
candidate and edits only this audit document in the candidate worktree.
Human summaries are Chinese; this document is English.
The candidate changes are currently uncommitted. The hashes in this report
identify reviewed working-tree contents, not a candidate Git commit.

The review does not authorize a Broker connection, an order, a TWS setting
change, a purchase, deployment, merge, or external publication. No `--observe`
or BUY `--execute` command was executed. All native experiments use the pinned
official SDK, FakeSocket, and the verifier's Python socket-denial audit hook in
the network-restricted shell. Synthetic success is not broker acceptance or
evidence of real market-data entitlement.

## Initial finding and remediation status

**A1 — resolved blocking finding: configured observation duration starts before request write
completion.** In the initial candidate, `quote_deadline` was calculated before
`boundary.invoke("reqMktData", ...)`. Source validation, encoder work and transport
write time therefore consumed the promised full observation window. An independent
synthetic experiment delayed this invocation by 0.4 seconds with the configured
one-second window. The probe returned `LIVE_QUOTE_OBSERVED`, although only
0.5881509999744594 seconds elapsed between the completed invocation and cancellation.
This violates the documented full-window contract; the timer must begin after the
completed quote-request write, and the response/request acquisition check must
remain in force. The implementation owner was notified before any reviewer edit
to implementation or repository tests. The implementation now starts the deadline
after `reqMktData` returns successfully, which requires completed transport write.
The main thread does not decode queued packets before that point. Both the
independent reproduction and the new candidate regression pass on re-review.

**Investigated, not a demonstrated vulnerability:** `_pump` initially reduced
message IDs modulo 200 and did not explicitly assert callback production.
Independent unknown-message cases 401, 409 and 404 all returned `NOT_OBSERVED`:
the pinned official decoder emits an unknown-ID error which the projection
rejects. These three passing negative cases do not establish an acceptance
bypass. An exact inbound message set and an explicit callback-production check
are appropriate hardening, not evidence that the initial implementation accepted
those tested unknown messages.

## Review coverage

The review read `AGENTS.md`, the V1 design, both new source files and both new test
files. Reused code inspected includes `wire.py`, `sdk_boundary.py`,
`wire_transport.py`, `activation_io.py`, `runtime_lease.py`, `sdk_source.py`, and
the native verifier. The BUY launcher's protected source inventory was compared
with the probe inventory; both include all Python source/tool additions plus
`uv.lock` and `pyproject.toml`. Historical source/deployment approval cannot be
carried forward to this changed artifact.

The checked outbound boundary directly extends `_WireBoundary`, not a BUY
boundary. The five methods/message IDs are startApi/71, reqContractDetails/9,
reqMarketDataType/59, reqMktData/1 and cancelMktData/2, with local disconnect.
Pinned serialized protobuf payload comparisons constrain contract/options as well
as method names and frame counts. The reviewed entry is offline by default;
real activation requires the isolated pinned macOS interpreter, exact source
digest, private configuration/evidence, fresh controlling-terminal consent and
the cooperative client lease. Paper identity remains a local Owner attestation
plus exact callback matching, not cryptographic broker authentication.

The projection binds the exact account, SPY identity, request IDs, client,
generation and lease; packet acquisition must follow completed corresponding
writes. Native Live type 1 must precede bid/ask ticks 1/2. Evidence explicitly
denies exchange-age knowledge and execution authority. Cleanup checks cancellation
write completion, physical socket fencing, native close, reader termination,
empty ingress and durable result evidence. A failed observation never grants BUY
authority, and cancellation has no independently observed broker acknowledgement.

## Actual initial verification

- Independent native focused rerun: **49 passed in 11.28s**, using
  `.venv/bin/python -I tools/verify_ibkr_supervised_lifecycle.py --sdk-source
  '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient'
  tests/test_ibkr_live_quote_probe_wire.py`.
- Independent temporary unknown-ID cases: **3 passed in 0.26s**.
- Independent temporary unknown-ID plus full-window reproduction: **1 failed,
  3 passed in 1.45s**. The failure is A1, not a network or fixture failure.
- Temporary audit cases are stored outside the repository at
  `/private/tmp/test_alphaforge_probe_independent_audit.py`; they are explicitly
  synthetic and reuse the socket-denied native verifier/fixtures.

## Final re-review and disposition

**No unresolved blocking finding in this scoped software-boundary review.** A1
is fixed. The exact inbound message allowlist and the callback-production guard
were inspected and negatively tested. Final binding/source-check failures now
latch a failure and preserve raw evidence instead of escaping before the raw
write. The independent final-source-failure case confirms `NOT_OBSERVED` and a
persisted raw hash. This is technical review acceptance of the hashes below,
not Owner authorization to connect, deploy or trade.

Actual final verification performed by the independent reviewer:

- Candidate native suite plus 38 independent temporary audit cases: **100 passed
  in 21.15s** under the pinned-SDK socket-denial verifier. The temporary cases
  cover unknown IDs 401/409/404; the full observation-window reproduction;
  TickPrice, TickGeneric and TickString for every delayed tick 66–76; and a
  frozen-type signal in the cancellation tail. The repository suite separately
  covers the delayed TickSize family, payload mutation, forbidden order methods,
  cleanup faults, native-source/field defects and evidence-write faults.
- Additional independent final-source-check failure: **1 passed in 1.25s**,
  using the same verifier and
  `/private/tmp/test_alphaforge_probe_independent_audit.py::test_final_source_failure_retains_failure_evidence`.
- The implementation owner subsequently added two candidate source-change cases
  (before quote write and after disconnect). The reviewer inspected that fixture
  change and independently ran those exact added cases: **2 passed in 1.30s**.
  The final wire-test hash below includes this follow-up; the preceding 100-case
  run used its immediate predecessor. Production source was unchanged.
- Configuration/default-entry suite in a separate process without preloaded
  SDK: **19 passed, 1 warning in 1.70s**. The warning concerns NumPy timedelta
  deprecation inside exchange_calendars. Both no-argument and `--describe`
  launcher cases install socket-denial hooks.

The independent reviewer did not rerun the full repository suite or claim the
implementation owner's full-suite results as independent evidence. The unrelated
existing first-connect test fixture adjustment is outside this scoped review.

Residual operational conditions are explicit: the real TWS session/account,
Read-Only API setting, disabled automatic order binding, client-ID availability,
actual entitlement and real Live callbacks remain unverified. The local listener
and Python/SDK runtime are trusted within the documented single-owner model;
neither the port nor DU/DUR naming authenticates Paper cryptographically. The
lease is cooperative. Cancellation evidence proves local completed write and
disconnect, not server acknowledgement. Local receipt time does not establish
exchange freshness or executable liquidity. Fresh Owner review of the changed
source and exact deployment, separate network authorization and fresh TTY consent
remain required. No historical BUY approval is renewed by this report.

## Reviewed final artifact hashes

Protected aggregate source SHA-256 (computed independently under socket denial):
`d515156a42b4863144ce9ed533d39f8741150b742945a7b1931797b7dcc37063`.
This is an artifact identifier, not an authorization token issued by this audit.

| File | SHA-256 |
| --- | --- |
| `src/alphaforge/ibkr/live_quote_probe.py` | `8a3328f6be4677c82062429c508453f430b9cf72b52b69043e3e5960b15d9de2` |
| `tools/ibkr_spy_live_quote_once.py` | `d9d0a250f9324f2fb939594770d75cc22925dc0d8d52accd1ee8ab56e94fed76` |
| `tests/test_ibkr_live_quote_probe.py` | `5bdf4b474e34a8a66e5f147bc6dd7eaf047c0719729635c8e13f2d4b8adb833b` |
| `tests/test_ibkr_live_quote_probe_wire.py` | `a072f8ca11c2e5ca022075f627ee9de6489790f3b8d6a8943bf0243ae25ab32f` |
| `docs/IBKR_SPY_LIVE_READONLY_PROBE_V1.md` | `c16e123c25a7896e3da35149a7467e2013b3f3bce98c1230086a800cb5dcea4e` |
| `src/alphaforge/ibkr/wire.py` | `bd290b8aa3270e6a1b62c13d99a29101e58664b80553d545fa1846fd41378ee7` |
| `src/alphaforge/ibkr/sdk_boundary.py` | `7ca0e70eea9e3d540a445d1f01441fb252a8b9fd9fac41cc759327b6a958ca56` |
| `src/alphaforge/ibkr/wire_transport.py` | `a00376872e9cef08b401c611101e0842e1d1fd6de55aad8373ad30381798829e` |
| `src/alphaforge/ibkr/activation_io.py` | `ef9ab685bd06e9dd069404402bb20bb1733e73ba0c500cc1a435c5c1ed430cf0` |
| `src/alphaforge/ibkr/runtime_lease.py` | `7ae9a7a3a6d320921335bd9b4d9cb3296b6aa3ff04a32d3c2858dfb2002ae9ba` |
| `src/alphaforge/ibkr/sdk_source.py` | `dd7f2cc2bded2760a9644170a7cb7b4829fb2097eafe6be875fa45ad1d5d4f18` |
| `tools/verify_ibkr_supervised_lifecycle.py` | `32a79dba741c27ff9ce4b24994ddcf2a14fcca52f5033e376997cd782bc74149` |

The final temporary independent audit test file (outside Git) has SHA-256
`170cd29e9baa4e57cb73d21731df36eaf50c7cae1b2af803b201e47e28bd238b`.

Changes to reviewed source invalidate this final artifact identification and need
re-review. Documentation/test-only changes must be identified separately; they
are not silently included in the hashes above.
