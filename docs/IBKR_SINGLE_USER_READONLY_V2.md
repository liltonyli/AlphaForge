# Single-user Paper read-only V2: connection-local order-binding contract

Status: local candidate; targeted acceptance and replacement deployment pending.
This revision changes only the real R1 connection's order-binding claim. The
single-user custody, request limits, account identity, Risk/Kill Switch,
single-use approval, cleanup and failure fences remain those of V1.

## Exact guarantee and its limits

The safety guarantee is that this particular connection cannot initiate manual
order binding. The V1 `automatic_binding=OPERATOR_ATTESTED_OFF` claim conflated
that enforceable property with a global TWS/session OFF assertion for which the
operator has no independent UI proof. Negative-order-ID numbering is not proof
of either global binding ON or OFF.

V2 uses policy `single_user_paper_readonly_v2`, claims schema 2 and real scope
version 5. Replace the old claim with
`order_binding_policy=NONZERO_CLIENT_NO_BINDING_REQUESTS_V1`. It describes the
accepted software restriction, not an operator assertion about a Broker setting.
The declaration is bound into claims, deployment and approval/scope digests.
`global_binding_state=UNKNOWN` is required and retained in evidence: current or
historical binding by other API clients is neither authenticated nor declared OFF.
V1 claim shapes, issuer/deployment policies and release/attempt records reject.

Enforcement reuses the existing positive integer client-ID requirement and native
allowlist. Outgoing activity is one connection/hello, startApi, one approved
reqConfigProtoBuf and close. Neither reqOpenOrders nor reqAutoOpenOrders (including
their Protobuf entrypoints) is allowed. SDK method guards, operation validation,
captured message validation and final byte checks remain in force. No order,
cancellation, configuration write, alternate client ID, retry or reconnect is added.
The internal legacy `OperatorPreflight.automatic_binding_disabled=True` means
this connection's binding capability is disabled; it is not exported as a global
OFF attestation. The original versioned claims and scope retain UNKNOWN.

The operator still confirms current Paper/Read-Only/localhost settings, download
and resubmission OFF, the known-client check and a nonzero non-Master reservation.
Unresolved earlier AlphaForge attempts retain the existing historical attestation
and empty-root/lease/retained-run fences. This change does not certify other-client
history or waive a known conflicting client, uncertain transmission or retained
attempt. Unknown global binding history alone is not a V2 connection-local OFF
requirement. Funding, execution and Live gates retain their existing requirements;
this policy does not satisfy their independent binding or financial evidence checks.

## Installation and acceptance boundary

The fixed V2 bootstrap path is
`~/Library/Application Support/AlphaForge/R1-SingleUser-V2/bootstrap.py`.
Use the V1 layout, custody permissions, read-only mount, private evidence,
independent decision authentication and PID-specific STOP procedure, under this
new directory. Release and attempt record schema versions remain 1, but both
must carry the exact V2 policy. Never relabel a V1 review or edit its accepted record.

Any source change makes the installed V1 image/artifact hashes inapplicable to V2.
The existing V1 image and acceptance remain historical evidence, not V2 acceptance;
changing workspace source does not remotely disable an already installed V1 image.
No replacement DMG, accepted-release, review, attempt or preflight is generated
by this patch. V2 default anchors remain absent. Before a real attempt:

1. Obtain one targeted independent acceptance of this changed policy and exact
   patch. Inherit only unchanged protections; no M1–M6 re-audit is required.
2. Build a corresponding complete V2 image from the accepted source and existing
   pinned runtime/SDK, verify its manifest/hashes and bind the actual image to the
   independent acceptance through the established custody procedure. Source
   acceptance alone cannot attest an image that has not yet been built.
3. Obtain the owner's separate replacement-installation authorization and verify
   the V2 fixed deployment. Preserve the V1 installation/evidence; do not activate it
   as a fallback. No acceptance is issued by the installer itself.
4. Refresh exact current process/listener/session and operator claims, resolve
   known local client conflicts/history, and obtain separate explicit first-real
   read-only connection permission. Only then prepare the short-lived attempt and
   fresh preflight and use the existing exact TTY approval. The accepted 219–226
   native-version check occurs in that same handshake, not a preliminary probe.

FIRST REAL READ-ONLY CONNECT, Funding Admission, Paper Execution and Live Trading
remain NO-GO until their respective prerequisites and authorizations are met.
