"""Default-off Owner launcher for a single Paper SPY SELL."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]
from ibkr_paper_buy_workflow import source_digest  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--describe", action="store_true")
    mode.add_argument("--execute-once", action="store_true")
    mode.add_argument("--inspect-state", action="store_true")
    parser.add_argument("--approved-source-sha256")
    parser.add_argument("--original-xml-sha256")
    parser.add_argument("--preserved-buy-sha256")
    args = parser.parse_args(argv)
    pins = (args.approved_source_sha256, args.original_xml_sha256, args.preserved_buy_sha256)
    if not args.execute_once:
        if any(pins):
            parser.error("execution pins require explicit --execute-once")
        if args.inspect_state:
            from alphaforge.ibkr.paper_sell import inspect_sell
            from alphaforge.ibkr.paper_sell_runtime import sell_root

            print(json.dumps(inspect_sell(sell_root())))
            return 0
        print(
            json.dumps(
                {
                    "profile": "ibkr-paper-sell-v1",
                    "default": "DISABLED",
                    "sell_authorized": False,
                    "broker_connected": False,
                    "source_sha256": source_digest(),
                }
            )
        )
        return 0
    from alphaforge.ibkr.activation_io import OperatorTerminal
    from alphaforge.ibkr.observations import require
    from alphaforge.ibkr.paper_buy_workflow import default_sdk_source
    from alphaforge.ibkr.paper_sell_runtime import run_owner
    from alphaforge.ibkr.sdk_source import stage_sdk

    require(sys.flags.isolated == 1 and sys.version_info[:3] == (3, 12, 16), "sell_isolated_python")
    require(
        all(p and len(p) == 64 and all(c in "0123456789abcdef" for c in p) for p in pins),
        "sell_pins_required",
    )

    def check_source():
        require(source_digest() == pins[0], "sell_source_changed")

    check_source()
    with stage_sdk(default_sdk_source()) as sdk:
        terminal = OperatorTerminal()
        try:
            result = run_owner(
                sdk,
                terminal,
                source_sha256=pins[0],
                deployment_sha256=hashlib.sha256((str(ROOT) + ":" + pins[0]).encode()).hexdigest(),
                check_source=check_source,
                xml_pin=pins[1],
                slot_pin=pins[2],
            )
            print(
                json.dumps({k: result[k] for k in ("transmission", "status", "retry_authorized")})
            )
        finally:
            terminal.close()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (Exception, KeyboardInterrupt):
        sys.exit("Paper SELL stopped. Preserve the attempt and its evidence.")
