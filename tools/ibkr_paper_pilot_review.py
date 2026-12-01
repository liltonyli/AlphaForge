"""Prepare private evidence for the Owner's supervised Paper BUY review."""

import argparse
import json
import re
import sys
import uuid
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def _capture_in_window(root, workspace):
    """Find the single completed Account Summary folder created during this supervised window."""
    from alphaforge.ibkr.activation_gate import _pairs
    from alphaforge.ibkr.activation_io import read_preflight
    from alphaforge.ibkr.observations import require
    from alphaforge.ibkr.paper_pilot_evidence import _timestamp

    first, last = (
        _timestamp(json.loads(read_preflight(workspace / name), object_pairs_hook=_pairs)["utc"])
        for name in ("first.json", "last.json")
    )
    candidates = []
    for entry in root.iterdir():
        if (
            not re.fullmatch(r"[0-9a-f]{32}", entry.name)
            or entry.is_symlink()
            or not entry.is_dir()
        ):
            continue
        # Bound discovery to new attempts. The reader separately verifies native binding
        # clocks, complete wire and cleanup before any packet is accepted.
        touched = datetime.fromtimestamp(entry.stat().st_mtime, UTC)
        if first <= touched <= last:
            candidates.append(entry.name)
    require(len(candidates) == 1, "review_expected_one_cash_capture_in_window")
    return candidates[0]


def prepare_bindings(
    sdk,
    pins_file: Path,
    source: str,
    *,
    check_packet: Path | None = None,
    cash_capture: str | None = None,
    order_capture: str | None = None,
    prepare_scoped: Path | None = None,
    config_original: Path | None = None,
) -> str:
    from alphaforge.ibkr.activation_gate import _pairs
    from alphaforge.ibkr.activation_io import PrivateEvidence, read_preflight
    from alphaforge.ibkr.observations import require
    from alphaforge.ibkr.paper_operational import (
        HistoryPins,
        _base,
        _deployment,
        _history,
        _pilot_binding,
        _read_cutoff,
        _witness,
    )

    deployment = _deployment(source)
    base = _base()
    require(
        sum(v is not None for v in (check_packet, cash_capture, order_capture, prepare_scoped))
        <= 1,
        "review_conflicting_inputs",
    )
    require((prepare_scoped is None) == (config_original is None), "review_config_input")
    parent = pins_file.parent.resolve(strict=True)
    require(
        not parent.is_relative_to(base) and not parent.is_relative_to(_witness(base)),
        "review_workspace_must_be_outside_custody",
    )
    pins = HistoryPins(**json.loads(read_preflight(pins_file), object_pairs_hook=_pairs))
    pins.validate()
    with _history(base, sdk, pins) as (history, check):
        if check_packet is not None:
            evidence = _read_cutoff(check_packet, base, history, deployment, source, sdk=sdk)
            check()
            evidence.check_fresh()
            return evidence.grade
        binding = {
            "account": history["account"],
            "client_id": history["client_id"],
            "source_sha256": source,
            "deployment_sha256": deployment,
            **_pilot_binding(base, history, deployment),
        }
        if prepare_scoped is not None:
            from alphaforge.ibkr.paper_scoped_packet import build_scoped_packet

            require(
                prepare_scoped == prepare_scoped.resolve(strict=True)
                and prepare_scoped.parent == parent
                and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,62}", prepare_scoped.name),
                "review_scoped_workspace",
            )
            cash_root = base / "CashReadOnlyV1"
            packet = build_scoped_packet(
                sdk,
                workspace=prepare_scoped,
                draft_path=parent / "receipt.edit.json",
                binding=binding,
                cash_root=cash_root,
                cash_capture=_capture_in_window(cash_root, prepare_scoped),
                t0_path=base.parent / "AlphaForgePaperT0Sources" / (prepare_scoped.name + ".json"),
                activity_pdf=prepare_scoped / "activity.pdf",
                portfolio_csv=prepare_scoped / "positions.csv",
                owner_original=parent / "owner-attestation.txt",
                config_original=config_original,
                destination=prepare_scoped / "packet",
            )
            evidence = _read_cutoff(packet, base, history, deployment, source, sdk=sdk)
            check()
            evidence.check_fresh()
            return evidence.grade
        result = binding | {
            "historical_holds": {k: str(v) for k, v in history["historical_holds"].items()}
        }
        if order_capture is not None:
            from alphaforge.ibkr.paper_cutoff_orders import read_scoped_orders
            from alphaforge.ibkr.paper_scoped_packet import read_private_export

            require(
                re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,62}\.json", order_capture),
                "review_order_capture_name",
            )
            original = base.parent / "AlphaForgePaperT0Sources" / order_capture
            raw, _ = read_private_export(original, limit=4_194_304)
            orders = read_scoped_orders(
                raw, sdk=sdk, account=history["account"], source_sha256=source
            )
            result["order_observation"] = {
                "use": "OFFLINE_OBSERVATION_ONLY",
                "query": "reqAllOpenOrders",
                "working_count": orders.working_count,
                "account_wide": orders.grade,
                "observer_client_id": orders.client_id,
                "raw_sha256": orders.raw_sha256,
                "query_started_at": orders.query_started_at.isoformat(),
                "completed_at": orders.completed_at.isoformat(),
            }
        if cash_capture is not None:
            from alphaforge.ibkr.paper_cutoff_account import read_cutoff_cash

            require(re.fullmatch(r"[0-9a-f]{32}", cash_capture), "review_cash_capture_id")
            cash = read_cutoff_cash(
                sdk, base / "CashReadOnlyV1" / cash_capture, account=history["account"]
            )
            result["cash_observation"] = {
                "scope": "PAPER_ACCOUNT_SUMMARY_USD",
                "use": "OFFLINE_OBSERVATION_ONLY",
                "source_capture": cash_capture,
                "capture_client_id": cash.client_id,
                "capture_session": cash.session,
                "capture_generation": cash.generation,
                "capture_source_sha256": cash.source_sha256,
                "capture_deployment_sha256": cash.deployment_sha256,
                "scope_sha256": cash.scope_sha256,
                "intent_sha256": cash.intent_sha256,
                "approval_sha256": cash.approval_sha256,
                "cleanup_detail_available": cash.cleanup_detail_available,
                "account": cash.account,
                "currency": "USD",
                "available_funds": str(cash.available_funds),
                "total_cash_value": str(cash.total_cash_value),
                "started_at": cash.started_at.isoformat(),
                "completed_at": cash.completed_at.isoformat(),
                "started_ns": cash.started_ns,
                "completed_ns": cash.completed_ns,
                "raw_sha256": cash.raw_sha256,
                "result_sha256": cash.result_sha256,
            }
        check()
        receipt_dir = uuid.uuid4().hex
        with closing(PrivateEvidence(parent, receipt_dir)) as out:
            out.write("result.json", result)
    return receipt_dir


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--observation-clock", action="store_true")
    modes.add_argument("--review-bindings", type=Path, metavar="PRIVATE_PINS_JSON")
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument(
        "--check-packet",
        type=Path,
        metavar="PRIVATE_PACKET",
        help="check a completed packet against the history without creating any review output",
    )
    inputs.add_argument(
        "--cash-capture",
        metavar="LOCAL_CAPTURE_ID",
        help="replay an existing private Account Summary capture alongside the historical bindings",
    )
    inputs.add_argument(
        "--order-capture",
        metavar="NAME.json",
        help="offline replay of an individually authorized T0 source",
    )
    inputs.add_argument(
        "--prepare-scoped",
        type=Path,
        metavar="PRIVATE_SESSION_DIR",
        help="build a new offline packet from this session's sources and clocks",
    )
    parser.add_argument(
        "--config-original",
        type=Path,
        help="retained private local configuration review used with --prepare-scoped",
    )
    parser.add_argument("--approved-source-sha256")
    args = parser.parse_args(argv)
    if (args.prepare_scoped is None) != (args.config_original is None) or (
        args.prepare_scoped is not None and args.review_bindings is None
    ):
        parser.error("--prepare-scoped requires --review-bindings and --config-original")
    if bool(args.approved_source_sha256) != bool(args.review_bindings):
        parser.error("--review-bindings requires the approved source fingerprint")
    if args.check_packet is not None and args.review_bindings is None:
        parser.error("--check-packet requires --review-bindings")
    if args.order_capture is not None and (
        args.review_bindings is None
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,62}\.json", args.order_capture)
    ):
        parser.error("--order-capture requires --review-bindings and a T0 basename")
    if args.cash_capture is not None and (
        args.review_bindings is None or not re.fullmatch(r"[0-9a-f]{32}", args.cash_capture)
    ):
        parser.error("--cash-capture requires --review-bindings and a 32-digit lowercase hex ID")
    if not (args.observation_clock or args.review_bindings):
        parser.print_help()
        return 0

    def offline(event, _args):
        if event.startswith("socket."):
            raise PermissionError("offline pilot review preparation")

    sys.addaudithook(offline)
    if args.observation_clock:
        from alphaforge.ibkr.paper_pilot_evidence import clock_checkpoint

        print(json.dumps(clock_checkpoint(), sort_keys=True))
    else:
        from alphaforge.ibkr.paper_buy_workflow import default_sdk_source
        from alphaforge.ibkr.sdk_source import stage_sdk

        with stage_sdk(default_sdk_source()) as sdk:
            result = prepare_bindings(
                sdk,
                args.review_bindings,
                args.approved_source_sha256,
                check_packet=args.check_packet,
                cash_capture=args.cash_capture,
                order_capture=args.order_capture,
                prepare_scoped=args.prepare_scoped,
                config_original=args.config_original,
            )
        if args.check_packet is not None or args.prepare_scoped is not None:
            print(
                f"Draft checked. Proposed account-wide coverage={result}. "
                "Owner review=PENDING. Transport DISABLED."
            )
        else:
            print(f"Private review bindings saved beside the pins in {result}/result.json")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Exception, KeyboardInterrupt):
        sys.exit("Review preparation stopped. Retain the private inputs for inspection.")
