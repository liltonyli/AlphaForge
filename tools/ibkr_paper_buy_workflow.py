"""Default-disabled Paper workflow. Resolve offline; execute a separately consented successor.

Software verification never invokes either real action. No approval-file, fake
transport, canonical-root override, environment authorization, or auto-retry flag.
"""

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def source_digest() -> str:
    paths = sorted(
        [
            *ROOT.glob("src/**/*.py"),
            *ROOT.glob("tools/**/*.py"),
            ROOT / "uv.lock",
            ROOT / "pyproject.toml",
        ]
    )
    inventory = {
        str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths
    }
    return hashlib.sha256(
        json.dumps(inventory, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--describe", action="store_true")
    mode.add_argument("--assess-presend", action="store_true")
    mode.add_argument("--resolve-presend", action="store_true")
    mode.add_argument("--execute-successor", action="store_true")
    parser.add_argument(
        "--paper-functional-acceptance",
        action="store_true",
        help="Default-off SPY capacity profile; requires execute-successor and fresh TTY consent",
    )
    parser.add_argument("--paper-local-presend-recovery", action="store_true")
    parser.add_argument("--original-slot-sha256", help="Checksum from a preserved prior inspection")
    parser.add_argument("--orders-history", type=Path, action="append")
    parser.add_argument("--executions-history", type=Path, action="append")
    parser.add_argument("--history-start", help="Original reports' UTC coverage start, ISO 8601")
    parser.add_argument("--history-end", help="Original reports' UTC coverage end, ISO 8601")
    parser.add_argument("--approved-source-sha256", help="Exact separately reviewed source digest")
    parser.add_argument(
        "--sdk-source", type=Path, help="Optional; defaults to the pinned local SDK path"
    )
    args = parser.parse_args(argv)
    if args.paper_functional_acceptance and not args.execute_successor:
        parser.error("--paper-functional-acceptance requires --execute-successor")
    if args.paper_local_presend_recovery:
        if not (args.assess_presend or args.resolve_presend) or not args.original_slot_sha256:
            parser.error("local recovery requires assess/resolve-presend and a prior Slot checksum")
        if any(
            (args.orders_history, args.executions_history, args.history_start, args.history_end)
        ):
            parser.error("local recovery cannot masquerade as the strict historical policy")
    elif args.original_slot_sha256:
        parser.error("--original-slot-sha256 requires --paper-local-presend-recovery")
    # This branch must not resolve the OS home, read Slot/history, take leases,
    # stage an SDK, open a TTY, or connect. Source inventory is repository-only.
    if not (args.assess_presend or args.resolve_presend or args.execute_successor):
        print(
            json.dumps(
                {
                    "profile": "paper-buy-owner-workflow-v1",
                    "default": "DISABLED",
                    "source_sha256": source_digest(),
                    "broker_connected": False,
                }
            )
        )
        return 0

    from alphaforge.ibkr.activation_io import OperatorTerminal, _private_directory
    from alphaforge.ibkr.observations import require
    from alphaforge.ibkr.paper_buy_financial import FUNCTIONAL_PROFILE, PROFILE
    from alphaforge.ibkr.paper_buy_runtime import run_successor_once
    from alphaforge.ibkr.paper_buy_workflow import (
        assess_materials,
        canonical_root,
        default_sdk_source,
        fresh_successor_proposal,
        load_history,
        resolve_with_terminal,
    )
    from alphaforge.ibkr.sdk_source import stage_sdk

    require(sys.flags.isolated == 1 and sys.version_info[:3] == (3, 12, 16), "buy_isolated_python")
    expected = args.approved_source_sha256
    require(
        type(expected) is str and len(expected) == 64 and source_digest() == expected,
        "buy_source_not_approved",
    )

    def check_source():
        require(source_digest() == expected, "buy_source_not_approved")

    root = canonical_root()
    directory = _private_directory(root)
    os.close(directory)
    require((root / "slot.sqlite3").exists(), "presend_original_slot_required")
    materials = None
    if (args.assess_presend or args.resolve_presend) and not args.paper_local_presend_recovery:
        require(
            args.orders_history
            and args.executions_history
            and args.history_start
            and args.history_end,
            "history_originals_and_coverage_required",
        )
        materials = load_history(
            tuple(args.orders_history),
            tuple(args.executions_history),
            start=datetime.fromisoformat(args.history_start),
            end=datetime.fromisoformat(args.history_end),
        )
    else:
        require(
            not any(
                (args.orders_history, args.executions_history, args.history_start, args.history_end)
            ),
            "successor_history_is_not_authorization",
        )
    with stage_sdk(args.sdk_source or default_sdk_source()) as sdk:
        if args.assess_presend:
            if args.paper_local_presend_recovery:
                from alphaforge.ibkr.paper_local_recovery import assess_local

                report = assess_local(root, sdk, args.original_slot_sha256)
            else:
                report = assess_materials(root, materials, sdk)
            print(
                json.dumps(
                    {
                        "status": report.status,
                        "code": report.code,
                        "broker_history_verified": False,
                        "execution_authorized": False,
                    }
                )
            )
            return 0 if report.status == "READY_FOR_OWNER_REVIEW" else 1
        terminal = OperatorTerminal()
        try:
            if args.resolve_presend:
                if args.paper_local_presend_recovery:
                    from alphaforge.ibkr.paper_local_recovery import resolve_local_with_terminal

                    report = resolve_local_with_terminal(
                        root, sdk, args.original_slot_sha256, terminal, source_check=check_source
                    )
                else:
                    report = resolve_with_terminal(
                        root, materials, sdk, terminal, source_check=check_source
                    )
                print(
                    json.dumps(
                        {
                            "status": report.status,
                            "execution_authorized": False,
                            "next_action": "separate_fresh_successor_consent_required",
                        }
                    )
                )
                return 0
            financial_profile = FUNCTIONAL_PROFILE if args.paper_functional_acceptance else PROFILE
            proposal = fresh_successor_proposal(root, terminal, financial_profile=financial_profile)
            deployment = hashlib.sha256((str(ROOT.resolve()) + ":" + expected).encode()).hexdigest()
            result = run_successor_once(
                proposal,
                sdk,
                root=root,
                source_sha256=expected,
                deployment_sha256=deployment,
                terminal=terminal,
                source_check=check_source,
                financial_profile=FUNCTIONAL_PROFILE
                if args.paper_functional_acceptance
                else PROFILE,
            )
            from alphaforge.ibkr.paper_buy import recover_slot

            recovered = recover_slot(root / "slot.sqlite3")
            print(
                json.dumps(
                    {
                        "status": result["status"],
                        "transmission": result["transmission"],
                        "reservation_released": False,
                        "sell_authorized": False,
                        "retry_authorized": False,
                        **{
                            key: recovered[key]
                            for key in (
                                "recovery_profile",
                                "broker_history_status",
                                "strict_history_policy_pass",
                                "allowed_successor_profile",
                            )
                            if key in recovered
                        },
                        **(
                            {
                                "financial_profile": FUNCTIONAL_PROFILE,
                                "settlement_status": "NOT_VERIFIED",
                                "financing_status": "NOT_VERIFIED",
                                "strict_contract_pass": False,
                            }
                            if args.paper_functional_acceptance
                            else {}
                        ),
                    }
                )
            )
            return 0
        finally:
            terminal.close()


def cli(argv=None) -> int:
    try:
        return main(argv)
    except BaseException as error:
        if isinstance(error, SystemExit):
            raise
        # Never publish arbitrary source paths, account data, history or exceptions.
        print(
            "Paper workflow stopped; evidence/consent/state check failed. Preserve the original "
            "Slot and native evidence; never retry an occupied attempt.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(cli())
