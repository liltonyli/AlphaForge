# macOS deployment capability decision

Historical decision for the privileged candidate. The subsequently owner-approved
[single-user V1 policy revision](IBKR_SINGLE_USER_READONLY_V1.md) changes those
requirements explicitly and still awaits targeted independent acceptance.

Observed 2026-11-16 Pacific, candidate
`b6c0a116a1ab959084c6e3d127973ee6ca5aa6fb`. No product source change, new commit,
repeated regression suite, renewed audit, TWS connection or privileged mutation.
Prior source, commits, logs and acceptance evidence are preserved.

## Decision

**NO for the candidate as currently designed/configured.** This is not a claim
that macOS cannot implement the necessary boundary. Effective PF capability on
this installation remains **UNKNOWN**, pending privileged inspection and an
explicitly authorized synthetic-endpoint enforcement experiment.

The candidate has no machine-wide exclusion of another interpreter running as
the same UID. Its proposed `!lo0` ingress rules do not address local callers.
Its Seatbelt profile only confines the process which adopts it and descendants.
Neither a root-owned image nor an executable-path allowlist distinguishes two
invocations of the same Python interpreter. Missing sudo access is not the sole
remaining blocker, and installing the existing sample rules would not cure it.

## Actual observations and their limits

Host: macOS 15.7.4 (24G517), arm64, operator UID 501, SIP enabled. `/dev/pf`
exists, root-owned mode 0600; normal-user access is denied. The installed PF
manual describes socket effective-UID/GID matching; it does not authenticate a
Python script. `/etc/pf.conf` has Apple's normal anchor hooks, but it is not
evidence of the live ruleset, active anchors, skip flags or state table.

| Check | Result | Meaning |
| --- | --- | --- |
| `/bin/ps` on our own process inside tool sandbox | EPERM | Tool environment limitation |
| Same own-process check outside tool sandbox | Success | Host supports ordinary process inspection |
| `ps` under native `sandbox_init` with only `allow default` | EPERM | Native sandbox/setuid incompatibility also exists independently of tool sandbox |
| `ps` under the candidate profile | EPERM | Candidate cannot use its present process-probe path |
| Non-setuid `libproc` under both native profiles | Success for own and synthetic parent processes | PID, effective UID, microsecond start time and executable path available; no TWS or cross-UID acceptance inferred |
| Candidate profile with only its allowed port changed to a self-created ephemeral endpoint | IPv4 and IPv6 synthetic echo succeeded | Host's allowed loopback path works; original 7497 was never contacted |
| Separate plain Python, without Bootstrap/profile, same UID and same synthetic endpoints | IPv4 and IPv6 synthetic echo succeeded | Current confinement is not unique-entrypoint enforcement |

The actual temporary ports were 64726 (127.0.0.1) and 64729 (::1). Both listeners
were owned by the probe and closed afterward; every payload was the fixed string
`ALPHAFORGE_SYNTHETIC_ONLY`, answered by `SYNTHETIC_ACK`. There were no Broker
imports, protocol messages or connections to ports 7497/7496/4001/4002. The probe
does not demonstrate non-loopback ingress filtering and made no PF changes.

The owner explicitly authorized the five read-only sudo commands below. The
first returned `sudo: a password is required`; the remaining commands were not
attempted. No password was requested or read. No sudo cache was established.

```sh
/usr/bin/sudo -n /sbin/pfctl -s info
/usr/bin/sudo -n /sbin/pfctl -s rules
/usr/bin/sudo -n /sbin/pfctl -s nat
/usr/bin/sudo -n /sbin/pfctl -v -s Interfaces
/usr/bin/sudo -n /sbin/pfctl -s Anchors
```

These commands only inspect kernel policy; they require no rollback. Authorization
is recorded, but usable privileged execution is absent. This is not an automatic
approval-review rejection. No new firewall load, sudoers entry, account, service,
filesystem permission or system setting has been authorized or changed.

## One bounded replacement deployment, not another platform

Recommended replacement **design**, subject to the missing host validation:

1. Keep the existing TWS session under its current owner. Use a dedicated,
   non-login, unprivileged runner UID for the immutable R1 Bootstrap. Ordinary
   interactive processes must not be able to become this UID or run arbitrary
   commands as it. Root/custodian remains the explicitly trusted administrator.
2. A fixed root-owned one-shot supervisor, started explicitly by the owner,
   launches only that image and Bootstrap as the runner UID. No persistent
   service, arbitrary command/argument interface, new credentials service or
   Broker-protocol proxy. The Bootstrap child does not execute setuid tools.
3. PF independently blocks non-loopback IPv4/IPv6 ingress to the API port and
   blocks all local API clients except the runner's socket UID. Permit only its
   exact AF_INET loopback destination; reject other families/routes and unknown
   owners. Explicit live-rule reachability, loopback skip handling, existing
   states and policy custody are mandatory. PF alone still cannot distinguish
   two processes under the runner UID: the launcher/account restrictions must
   ensure no unrelated process can obtain that UID.
4. The one-shot parent supplies only fixed read-only process/PF observations via
   inherited private IPC, with bounded requests and failure/expiry handling.
   Keep privileged inspection outside the unprivileged Seatbelt child. Do not
   expose `/dev/pf`, arbitrary sudo, arbitrary commands or stale snapshots to it.

This removes attempts to run setuid inspection tools inside Seatbelt and avoids
a custom Network Extension. It has no intrinsic paid-service dependency, but
costs one dedicated local identity, administrator-managed PF/custody and a small
audited one-shot supervisor. It is **not installed, implemented or independently
accepted**; no claim of successful PF UID filtering on this host is made yet.

Required code changes, if this design is selected: replace the `ps` dependency
with native identity inspection; route bounded PF inspection to the fixed parent;
explicitly bind distinct TWS-owner and runner UIDs instead of the current equality
check; validate the chosen live policy rather than only the old two-rule prefix.
Preserve all exact process/listener identity and final authorization checks.
The UID contract change needs targeted independent acceptance, not silent removal
of a guard. Socket/SDK/Handshake/Lease/trading modules need no redesign.

Deployment-only work: create the restricted account, install immutable artifacts
and the fixed launcher, configure/verify PF and account access, establish private
evidence custody and authenticated acceptance. These are future actions requiring
the owner's explicit approval of exact commands, effects and rollback.

## Required next evidence, before implementation or real connection

First obtain the authorized live PF inspection in an operator-controlled terminal
or otherwise explicitly authorized privileged session. Then prepare the exact
synthetic-only PF experiment against that observed ruleset, including rollback,
and obtain authorization **before loading anything**. Do not blindly load a root
ruleset or assume an arbitrary anchor is evaluated.

That experiment must show allowed and denied local clients, IPv4/IPv6 behavior,
and non-loopback ingress with actual packet path/rule-counter evidence. A second
controlled network namespace/VM or authorized local virtual link may be necessary
to exercise non-loopback ingress; connecting to one's own NIC address is not
sufficient proof. Virtual-link/VM/network changes are not authorized here.
Any test rule must be scoped solely to self-created fictional endpoints. Capture
before/after state and restore only the experiment's changes; do not flush global
states or alter the TWS port. An unreferenced-anchor syntax pass proves nothing.

Until that succeeds, the replacement remains a candidate, and choosing more
infrastructure or claiming a viable installed solution would be premature.
Afterward require targeted independent acceptance, actual immutable installation,
reserved nonzero client ID, current private session/settings claims, evidence and
STOP custody, and separate explicit first-connection permission. Server version
remains an observation of that future one-shot handshake, not a preflight fact.

FIRST REAL READ-ONLY CONNECT, Funding Admission, Paper Execution and Live Trading:
**NO-GO**.

Evidence: `/private/tmp/alphaforge-r1-macos-capability-20261116/`, private temporary
directory; `local_probe.py`, `local-probe.json`, `local-probe.log`, and manifest.
Local authoritative references: `/usr/share/man/man5/pf.conf.5`, SDK `libproc.h`
and `sys/proc_info.h`. Apple publishes the same API declarations in
[libproc.h](https://github.com/apple-oss-distributions/xnu/blob/main/libsyscall/wrappers/libproc/libproc.h).
The ability to attach source-app identity to a Network Extension flow is documented
by [Apple](https://developer.apple.com/documentation/networkextension/nefilterflow);
that more complex alternative was not selected, installed or verified.
