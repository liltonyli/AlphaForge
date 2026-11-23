"""Offline by default. --observe requires fresh Owner TTY approval for cash diagnosis.

No orders, historical BUY Slot, saved approval, retries, fallback requests or
settings changes. Never invoke real --observe during software verification.
"""

import argparse
import json
import os
import pwd
import secrets
import sys
import uuid
from pathlib import Path
from time import monotonic_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def defaults() -> tuple[Path, Path]:
    home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    return (
        home / "Applications/TWS API 1052.01/source/pythonclient",
        home / "Library/Application Support/AlphaForge/CashReadOnlyV1",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--describe", action="store_true")
    modes.add_argument("--observe", action="store_true")
    parser.add_argument(
        "--account-updates",
        action="store_true",
        help="Select bounded single-account diagnostic download; never cash admission",
    )
    parser.add_argument("--approved-source-sha256")
    parser.add_argument("--sdk-source", type=Path)
    args = parser.parse_args(argv)
    from alphaforge.ibkr.cash_readonly import PROFILE, UPDATES_PROFILE
    from alphaforge.ibkr.live_quote_probe import source_digest

    if not args.observe:
        print(
            json.dumps(
                {
                    "profile": UPDATES_PROFILE if args.account_updates else PROFILE,
                    "default": "OFFLINE_NO_NETWORK",
                    "source_sha256": source_digest(ROOT),
                    "broker_connected": False,
                    "execution_authorized": False,
                    "funding_admitted": False,
                }
            )
        )
        return 0
    from alphaforge.ibkr.activation_io import OperatorTerminal, PrivateEvidence
    from alphaforge.ibkr.cash_readonly import CashConfig, run_once
    from alphaforge.ibkr.live_quote_probe import digest
    from alphaforge.ibkr.observations import require
    from alphaforge.ibkr.sdk_source import stage_sdk

    require(
        sys.flags.isolated == 1
        and sys.platform == "darwin"
        and sys.version_info[:3] == (3, 12, 16),
        "cash_isolated_mac_python",
    )
    expected = args.approved_source_sha256

    def check_source() -> None:
        require(
            type(expected) is str and len(expected) == 64 and source_digest(ROOT) == expected,
            "cash_source_not_approved",
        )

    check_source()
    default_sdk, default_evidence = defaults()
    sdk_source = args.sdk_source or default_sdk
    evidence_root = (
        default_evidence / "AccountUpdatesV1" if args.account_updates else default_evidence
    )
    # This profile has its own destination. It never opens/reuses a BUY Slot path.
    require(
        evidence_root.is_absolute()
        and "PaperBuyV1" not in evidence_root.resolve(strict=False).parts
        and not any(p.is_symlink() for p in (evidence_root, *evidence_root.parents)),
        "cash_evidence_path_forbidden",
    )
    terminal = OperatorTerminal()
    try:
        account = terminal.read(
            "Inspect the current Paper TWS login. Enter its exact Paper account and press Enter "
            "(hidden input; this does not authorize a connection):\n",
            secret=True,
            deadline_ns=monotonic_ns() + 60_000_000_000,
        )
        config = CashConfig(
            account,
            1_000_000 + secrets.randbelow(1_000_000_000),
            account_updates=args.account_updates,
        )
        config.validate()
        # Stage/version-check before creating evidence or asking for connection consent.
        with stage_sdk(sdk_source) as sdk:
            check_source()
            evidence_root.mkdir(mode=0o700, parents=True, exist_ok=True)
            evidence = PrivateEvidence(evidence_root, uuid.uuid4().hex)
            try:
                result = run_once(
                    config,
                    sdk,
                    evidence=evidence,
                    terminal=terminal,
                    source_sha256=expected,
                    deployment_sha256=digest(
                        {
                            "root": str(ROOT),
                            "source": expected,
                            "interpreter": str(Path(sys.executable).resolve()),
                            "sdk_source": str(sdk_source.resolve()),
                        }
                    ),
                    source_check=check_source,
                )
                # Public fields contain fixed conclusions, no account, raw amounts or paths.
                print(
                    json.dumps(
                        {
                            key: result[key]
                            for key in (
                                "profile",
                                "status",
                                "collection",
                                "cleanup_complete",
                                "transport_fenced",
                                "socket_fenced",
                                "reader_joined",
                                "native_close_seen",
                                "residual_ingress",
                                "cancel_write_completed",
                                "unsubscribe_write_completed",
                                "unsubscribe_acknowledged",
                                "problems",
                                "upstream_cause",
                                "execution_authorized",
                                "funding_admitted",
                                "authenticated",
                            )
                        }
                        | {
                            key: result[key]
                            for key in (
                                "diagnostic",
                                "fields",
                                "receipt_freshness",
                                "information_codes",
                            )
                            if key in result
                        },
                        sort_keys=True,
                    )
                )
                return 0 if result["status"] == "DIAGNOSTIC_READY" else 1
            finally:
                evidence.close()
    finally:
        terminal.close()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (Exception, KeyboardInterrupt):
        print(
            "Cash read-only diagnosis stopped; preserve private evidence. No execution authority.",
            file=sys.stderr,
        )
        raise SystemExit(1) from None
