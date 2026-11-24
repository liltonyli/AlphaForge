"""Default-disabled, one-time Single-Mac Paper recovery of the V1.0 SPY SELL."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]
from ibkr_paper_buy_workflow import source_digest  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--recover-once", action="store_true")
    names = (
        "approved-source",
        "original-xml",
        "preserved-buy",
        "original-sell",
        "original-deployment",
    )
    for name in names:
        parser.add_argument("--" + name + "-sha256")
    args = parser.parse_args(argv)
    pins = [getattr(args, name.replace("-", "_") + "_sha256") for name in names]
    if not args.recover_once:
        if any(pins):
            parser.error("pins require --recover-once")
        print(json.dumps({"default": "DISABLED", "source_sha256": source_digest()}))
        return 0
    if not all(re.fullmatch("[0-9a-f]{64}", pin or "") for pin in pins):
        parser.error("all five source and evidence pins are required")
    from alphaforge.ibkr.activation_io import OperatorTerminal
    from alphaforge.ibkr.observations import require
    from alphaforge.ibkr.paper_buy_workflow import default_sdk_source
    from alphaforge.ibkr.paper_sell_runtime import run_recovery_owner
    from alphaforge.ibkr.sdk_source import stage_sdk

    def check_source():
        require(source_digest() == pins[0], "sell_source_changed")

    check_source()
    with stage_sdk(default_sdk_source()) as sdk:
        tty = OperatorTerminal()
        try:
            state = run_recovery_owner(
                sdk,
                tty,
                source_sha256=pins[0],
                deployment_sha256=hashlib.sha256((str(ROOT) + ":" + pins[0]).encode()).hexdigest(),
                check_source=check_source,
                xml_pin=pins[1],
                slot_pin=pins[2],
                original_sell_pin=pins[3],
                old_deployment=pins[4],
            )
            print(json.dumps({k: state[k] for k in ("status", "transmission", "retry_authorized")}))
        finally:
            tty.close()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (Exception, KeyboardInterrupt):
        sys.exit("Paper SELL recovery stopped. Preserve the enrollment and original journals.")
