"""Default-inert owner entry. --describe is offline; --execute requires fresh TTY consent.

Never run --execute during software verification. There is no stdin/file consent,
retry, reconnect, environment switch, live endpoint or automatic TWS setting edit.
"""

import argparse
import hashlib
import json
import os
import pwd
import sys
import uuid
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from alphaforge.ibkr.paper_buy_diagnostics import BuyStage, BuyStopped, failure_stage  # noqa: E402


def source_digest() -> str:
    paths = sorted(
        [
            *ROOT.glob("src/**/*.py"),
            *ROOT.glob("tools/**/*.py"),
            ROOT / "uv.lock",
            ROOT / "pyproject.toml",
        ]
    )
    data = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


@failure_stage(BuyStage.PREFLIGHT)
def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--describe", action="store_true")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--inspect-state", action="store_true")
    parser.add_argument("--approved-source-sha256")
    parser.add_argument("--proposal", type=Path)
    parser.add_argument("--sdk-source", type=Path)
    args = parser.parse_args(argv)
    if args.inspect_state:
        from alphaforge.ibkr.observations import require
        from alphaforge.ibkr.paper_buy import recover_slot

        require(not args.execute and not args.describe, "buy_conflicting_mode")
        root = (
            Path(pwd.getpwuid(os.getuid()).pw_dir)
            / "Library/Application Support/AlphaForge/PaperBuyV1"
        )
        state = recover_slot(root / "slot.sqlite3")
        print(
            json.dumps(
                {
                    key: state[key]
                    for key in (
                        "transmission",
                        "status",
                        "broker_acknowledged",
                        "recovery_only",
                        "execution_authorized",
                        "reservation_released",
                    )
                }
            )
        )
        return 0
    if not args.execute:
        print(
            json.dumps(
                {
                    "profile": "ibkr-paper-buy-v1",
                    "default": "DISABLED",
                    "source_sha256": source_digest(),
                    "broker_connected": False,
                }
            )
        )
        return 0
    from alphaforge.ibkr.activation_io import OperatorTerminal, _private_directory, read_preflight
    from alphaforge.ibkr.execution_evidence import NativeContract
    from alphaforge.ibkr.observations import require
    from alphaforge.ibkr.paper_buy_financial import BuyProposal
    from alphaforge.ibkr.paper_buy_runtime import run_once
    from alphaforge.ibkr.sdk_source import stage_sdk

    require(sys.flags.isolated == 1 and sys.version_info[:3] == (3, 12, 16), "buy_isolated_python")
    require(
        args.proposal is not None and args.sdk_source is not None and not args.describe,
        "buy_explicit_inputs",
    )
    expected = args.approved_source_sha256

    @failure_stage(BuyStage.SOURCE)
    def check_source():
        require(
            type(expected) is str and len(expected) == 64 and source_digest() == expected,
            "buy_source_not_approved",
        )

    check_source()
    raw = read_preflight(args.proposal)

    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, "buy_duplicate_json")
            result[key] = value
        return result

    data = json.loads(raw, object_pairs_hook=pairs)
    require(
        set(data)
        == {"account", "client_id", "contract", "quantity", "limit", "fee_budget", "maximum_risk"},
        "buy_proposal_fields",
    )
    require(
        all(type(data[key]) is str for key in ("limit", "fee_budget", "maximum_risk")),
        "buy_decimal_strings",
    )
    proposal = BuyProposal(
        data["account"],
        data["client_id"],
        uuid.uuid4().hex,
        NativeContract(**data["contract"]),
        data["quantity"],
        Decimal(data["limit"]),
        Decimal(data["fee_budget"]),
        Decimal(data["maximum_risk"]),
        uuid.uuid4().hex,
    )
    proposal.validate()
    # One fixed durable slot across worktrees, code versions and client IDs.
    root = (
        Path(pwd.getpwuid(os.getuid()).pw_dir) / "Library/Application Support/AlphaForge/PaperBuyV1"
    )
    descriptor = _private_directory(root)
    os.close(descriptor)
    require(not (root / "slot.sqlite3").exists(), "buy_existing_slot_recovery_required")
    with failure_stage(BuyStage.TERMINAL):
        terminal = OperatorTerminal()
    try:
        deployment = hashlib.sha256((str(ROOT.resolve()) + ":" + expected).encode()).hexdigest()
        with failure_stage(BuyStage.SDK), stage_sdk(args.sdk_source) as sdk:
            result = run_once(
                proposal,
                sdk,
                root=root,
                source_sha256=expected,
                deployment_sha256=deployment,
                terminal=terminal,
                source_check=check_source,
            )
        print(
            json.dumps(
                {
                    "transmission": result["transmission"],
                    "status": result["status"],
                    "reservation_released": False,
                    "sell_authorized": False,
                }
            )
        )
        return 0
    finally:
        terminal.close()


def cli(argv=None) -> int:
    try:
        return main(argv)
    except BuyStopped as exc:
        print(
            f"Paper BUY stopped; {exc}; preserve slot and native evidence; never retry.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(cli())
