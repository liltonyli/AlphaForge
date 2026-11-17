"""Narrow macOS R1 deployment checks. No policy installation or Broker calls.

PF inspection requires separately accepted, exact read-only sudo commands.
UI evidence is independently reviewed external evidence, never a Broker fact.
"""

import hashlib
import ipaddress
import re
from collections.abc import Callable

from alphaforge.ibkr.observations import require

PF_PREFIX = (
    "block drop in quick on ! lo0 inet proto tcp from any to any port = 7497\n"
    "block drop in quick on ! lo0 inet6 proto tcp from any to any port = 7497\n"
)
PF_COMMANDS = (
    ("/usr/bin/sudo", "-n", "/sbin/pfctl", "-s", "info"),
    ("/usr/bin/sudo", "-n", "/sbin/pfctl", "-s", "rules"),
    ("/usr/bin/sudo", "-n", "/sbin/pfctl", "-v", "-s", "Interfaces"),
    ("/usr/bin/sudo", "-n", "/sbin/pfctl", "-s", "states"),
)


def _check_states(states: str) -> None:
    """Existing state can precede a newly installed block rule. Never flush it.

    Accept canonical unrelated/loopback states, deny nonlocal TCP 7497 and unfamiliar
    TCP/NAT layouts. A future output format needs targeted acceptance, not guessing.
    """
    for line in states.splitlines():
        parts = line.split()
        require(len(parts) >= 2, "real_config_ingress_state_format")
        if parts[1] in {"udp", "icmp", "icmp6"}:
            continue
        require(
            len(parts) == 6 and parts[1] == "tcp" and parts[3] in {"->", "<-"},
            "real_config_ingress_state_format",
        )
        endpoints = []
        for endpoint in (parts[2], parts[4]):
            try:
                address, port = endpoint.rsplit(":", 1)
                parsed = ipaddress.ip_address(address.strip("[]"))
                require(
                    port.isdecimal() and 0 <= int(port) <= 65535, "real_config_ingress_state_format"
                )
                endpoints.append((parsed, int(port)))
            except ValueError:
                require(False, "real_config_ingress_state_format")
        require(
            all(port != 7497 for _, port in endpoints)
            or all(address.is_loopback for address, _ in endpoints),
            "real_config_ingress_existing_states",
        )


def verify_ingress(
    command: Callable[[tuple[str, ...], int], str], deadline_ns: int, accepted_rules_sha256: str
) -> tuple[str, ...]:
    """Verify live kernel state, not a proposed pf.conf or UI checkbox.

    The accepted custodian must prohibit concurrent PF mutation throughout the
    attempt. This is not an atomic kernel-policy lease. Unknown output fails closed.
    No non-loopback skip interface or pre-existing nonlocal TCP 7497 state is allowed.
    """
    info, rules, interfaces, states = (command(argv, deadline_ns) for argv in PF_COMMANDS)
    require(
        len(re.findall(r"^Status: Enabled(?:\s|$)", info, re.MULTILINE)) == 1,
        "real_config_ingress_disabled",
    )
    require(
        rules.startswith(PF_PREFIX)
        and hashlib.sha256(rules.encode("ascii")).hexdigest() == accepted_rules_sha256,
        "real_config_ingress_rules",
    )
    # A skip on lo0 is consistent with a guard for !lo0. Every other skip and
    # unknown annotation fails; do not change existing loopback policy merely to
    # satisfy the parser.
    names = tuple(
        "lo0" if line.strip() == "lo0 (skip)" else line.strip() for line in interfaces.splitlines()
    )
    require(
        bool(names)
        and "lo0" in names
        and len(names) == len(set(names))
        and all(re.fullmatch(r"[A-Za-z][A-Za-z0-9_.:-]{0,31}", name) for name in names),
        "real_config_ingress_interfaces_or_skip",
    )
    _check_states(states)
    # Re-read after interfaces/states: no earlier success masks a disabled or
    # replaced ruleset during this bounded observation. Administrative freeze is
    # still required after return, including any syscall in flight.
    require(
        command(PF_COMMANDS[1], deadline_ns) == rules
        and re.search(
            r"^Status: Enabled(?:\s|$)", command(PF_COMMANDS[0], deadline_ns), re.MULTILINE
        )
        is not None,
        "real_config_ingress_changed",
    )
    return tuple(sorted(names))
