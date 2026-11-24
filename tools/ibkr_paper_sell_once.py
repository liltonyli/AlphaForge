"""Default-off Owner launcher for a single Paper SPY SELL."""

import argparse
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
    mode.add_argument("--assess-presend", action="store_true")
    parser.add_argument("--approved-source-sha256")
    parser.add_argument("--original-xml-sha256")
    parser.add_argument("--preserved-buy-sha256")
    args = parser.parse_args(argv)
    pins = (args.approved_source_sha256, args.original_xml_sha256, args.preserved_buy_sha256)
    if not args.execute_once:
        if any(pins):
            parser.error("execution pins require explicit --execute-once")
        if args.inspect_state or args.assess_presend:
            from alphaforge.ibkr.paper_sell import assess_sell_presend, inspect_sell
            from alphaforge.ibkr.paper_sell_runtime import sell_root

            if args.assess_presend:
                print(json.dumps(assess_sell_presend(sell_root())))
                return 1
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
    from alphaforge.ibkr.paper_sell import refuse_unanchored_sell

    refuse_unanchored_sell()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (Exception, KeyboardInterrupt):
        sys.exit("Paper SELL stopped. Preserve the attempt and its evidence.")
