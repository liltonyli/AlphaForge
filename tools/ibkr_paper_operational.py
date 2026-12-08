"""Default-disabled foreground admission for the enrolled personal Paper account."""

import argparse
import json
import signal
import sys
from contextlib import closing, contextmanager
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


@contextmanager
def foreground_stop(stop):
    # Signal handlers must never acquire locks held by the interrupted main thread.
    def interrupt(signum, frame):
        stop.interrupted = True
        raise KeyboardInterrupt

    previous = {}
    try:
        for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            previous[signum] = signal.signal(signum, interrupt)
        yield stop
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)
        stop.stop()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--enroll-history", action="store_true")
    modes.add_argument("--execute-paper-once", action="store_true")
    parser.add_argument("--cutoff-packet", type=Path)
    parser.add_argument("--approved-source-sha256")
    for name in ("buy-journal", "sell-journal", "buy-confirmation", "sell-confirmation"):
        parser.add_argument("--" + name + "-sha256")
    parser.add_argument("--side", choices=("buy", "sell"))
    parser.add_argument("--limit", type=Decimal)
    parser.add_argument("--fee-budget", type=Decimal)
    args = parser.parse_args(argv)
    from alphaforge.ibkr.live_quote_probe import source_digest

    if not (args.enroll_history or args.execute_paper_once):
        if any(vars(args).values()):
            parser.error("choose one explicit operation")
        print(json.dumps({"transport": "DISABLED", "source_sha256": source_digest(ROOT)}))
        return 0

    from alphaforge.ibkr.paper_operational import require_cutoff_packet

    try:
        require_cutoff_packet(args.cutoff_packet)
    except ValueError:
        print("Stopped. Supply the private cutoff packet for Owner review.", file=sys.stderr)
        return 2

    from alphaforge.backtesting.models import Side
    from alphaforge.ibkr.activation_io import OperatorTerminal
    from alphaforge.ibkr.observations import require
    from alphaforge.ibkr.paper_buy_workflow import default_sdk_source
    from alphaforge.ibkr.paper_execution import (
        SessionStop,
        preserving_failure,
        run_operational_order,
    )
    from alphaforge.ibkr.paper_operational import HistoryPins, enroll_operational
    from alphaforge.ibkr.sdk_source import stage_sdk

    pins = HistoryPins(
        args.buy_journal_sha256,
        args.buy_confirmation_sha256,
        args.sell_journal_sha256,
        args.sell_confirmation_sha256,
    )
    require(source_digest(ROOT) == args.approved_source_sha256, "source_approval_required")
    terms = (args.side, args.limit, args.fee_budget)
    if args.enroll_history:
        if any(v is not None for v in terms):
            parser.error("enrollment accepts only evidence and source pins")
        pins.validate()

        def deny_network(event, _args):
            if event.startswith("socket."):
                raise PermissionError("offline enrollment")

        sys.addaudithook(deny_network)
        with closing(OperatorTerminal()) as tty:
            OperatorTerminal.require_foreground(tty)
            with stage_sdk(default_sdk_source()) as sdk:
                enroll_operational(
                    sdk,
                    tty,
                    pins,
                    source_sha256=args.approved_source_sha256,
                    packet=args.cutoff_packet,
                )
        print("OWNER_REVIEWED. History enrolled. Paper transport disabled.")
    else:
        if any(v is not None for v in vars(pins).values()) or any(v is None for v in terms):
            parser.error("one pilot BUY requires the cutoff packet, side, limit and fee budget")
        if args.side != "buy":
            parser.error("this pilot admits one BUY only")
        with (
            preserving_failure(closing(OperatorTerminal())) as tty,
            preserving_failure(foreground_stop(SessionStop())) as stop,
        ):
            result = run_operational_order(
                tty,
                side=Side(args.side),
                limit=args.limit,
                fee_budget=args.fee_budget,
                source_sha256=args.approved_source_sha256,
                stop=stop,
                packet=args.cutoff_packet,
            )
        print(
            json.dumps(
                {
                    k: result[k]
                    for k in (
                        "phase",
                        "status",
                        "pilot_consumed",
                        "retry_authorized",
                        "independent_reconciliation",
                        "functional_signoff",
                        "owner_review",
                        "order_decision",
                        "order_review_sha256",
                        "cash_holds_usd",
                    )
                }
            )
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Exception, KeyboardInterrupt):
        sys.exit("Stopped. Preserve the register, enrollment and legacy evidence for inspection.")
