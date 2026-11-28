"""Default-disabled one-shot observer for a separately approved Paper TWS session."""

import argparse
import json
import signal
import sys
from contextlib import closing, contextmanager
from pathlib import Path
from time import monotonic_ns
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from alphaforge.ibkr.activation_io import OperatorTerminal  # noqa: E402
from alphaforge.ibkr.active_order_observer import ObserverScope, _observe  # noqa: E402
from alphaforge.ibkr.live_quote_probe import _ProbeActivation, digest, source_digest  # noqa: E402
from alphaforge.ibkr.observations import ObservationError, require  # noqa: E402
from alphaforge.ibkr.sdk_source import stage_sdk  # noqa: E402


@contextmanager
def _foreground():
    stopped = False

    def interrupt(*_args):
        nonlocal stopped
        if not stopped:
            stopped = True
            raise KeyboardInterrupt

    old = {}
    try:
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            old[sig] = signal.signal(sig, interrupt)
        yield
    finally:
        for sig, handler in old.items():
            signal.signal(sig, handler)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--observe-once", action="store_true")
    parser.add_argument("--approved-source-sha256")
    parser.add_argument("--client-id", type=int)
    args = parser.parse_args(argv)
    source = source_digest(ROOT)
    if not args.observe_once:
        require(args.approved_source_sha256 is None and args.client_id is None, "observer_disabled")
        print(json.dumps({"transport": "DISABLED", "source_sha256": source}))
        return 0
    require(source == args.approved_source_sha256, "observer_unapproved_source")
    from alphaforge.ibkr.paper_buy_workflow import default_sdk_source

    with _foreground(), stage_sdk(default_sdk_source()) as sdk, closing(OperatorTerminal()) as tty:
        expiry = monotonic_ns() + 60_000_000_000
        account = tty.read(
            "Enter the separately authorized Paper TWS account: ", secret=True, deadline_ns=expiry
        )
        scope = ObserverScope(account, args.client_id)
        phrase = "OBSERVE ONCE " + digest([uuid4().hex, account, scope.client_id, source])
        answer = tty.read(
            f"Confirm Owner authorized one observation for {account} on Paper TWS 127.0.0.1:7497, "
            f"client {scope.client_id}. Verify the Paper login, endpoint and unused client ID. "
            f"The observer enforces its own write restrictions. Reviewed source {source}. "
            f"Type {phrase}\n",
            secret=True,
            deadline_ns=expiry,
        )
        require(answer == phrase, "observer_consent_denied")
        require(source_digest(ROOT) == source, "observer_source_changed")

        def check():
            require(monotonic_ns() < expiry, "observer_consent_expired")

        result = _observe(scope, sdk, _ProbeActivation(check))
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ObservationError as exc:
        sys.exit(f"Observation refused ({exc}).")
    except (Exception, KeyboardInterrupt):
        sys.exit("Observation stopped before completion.")
