"""Prepare private evidence for the Owner's supervised Paper BUY review."""

import argparse
import json
import sys
import uuid
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def prepare_bindings(sdk, pins_file: Path, source: str, *, check_packet: Path | None = None) -> str:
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
    parent = pins_file.parent.resolve(strict=True)
    require(
        not parent.is_relative_to(base) and not parent.is_relative_to(_witness(base)),
        "review_workspace_must_be_outside_custody",
    )
    pins = HistoryPins(**json.loads(read_preflight(pins_file), object_pairs_hook=_pairs))
    pins.validate()
    with _history(base, sdk, pins) as (history, check):
        if check_packet is not None:
            evidence = _read_cutoff(check_packet, base, history, deployment, source)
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
        result = binding | {
            "historical_holds": {k: str(v) for k, v in history["historical_holds"].items()}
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
    parser.add_argument(
        "--check-packet",
        type=Path,
        metavar="PRIVATE_PACKET",
        help="check a completed packet against the history without creating any review output",
    )
    parser.add_argument("--approved-source-sha256")
    args = parser.parse_args(argv)
    if bool(args.approved_source_sha256) != bool(args.review_bindings):
        parser.error("--review-bindings requires the approved source fingerprint")
    if args.check_packet is not None and args.review_bindings is None:
        parser.error("--check-packet requires --review-bindings")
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
            )
        if args.check_packet is not None:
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
