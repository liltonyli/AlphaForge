"""Default-disabled one-shot observer for a separately approved Paper TWS session."""

import argparse
import json
import os
import pwd
import re
import signal
import sys
from contextlib import closing, contextmanager
from pathlib import Path
from time import monotonic_ns
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from alphaforge.ibkr.activation_io import OperatorTerminal, _private_directory  # noqa: E402
from alphaforge.ibkr.active_order_observer import (  # noqa: E402
    ObserverRefusal,
    ObserverScope,
    _observe,
    public_refusal_code,
)
from alphaforge.ibkr.live_quote_probe import _ProbeActivation, digest, source_digest  # noqa: E402
from alphaforge.ibkr.observations import ObservationError, require  # noqa: E402
from alphaforge.ibkr.sdk_source import stage_sdk  # noqa: E402


def _refusal_message(exc):
    code = public_refusal_code(exc)
    if code is None:
        return "Observation stopped before completion."
    message = f"Observation refused ({code})."
    if type(exc) is ObserverRefusal:
        cleanup = "FAILED" if exc.cleanup_failed else "NO_FAILURE_REPORTED"
        message += f" {exc.detail} cleanup={cleanup}"
        if exc.cleanup_failed:
            message += f" CLEANUP_REASON={','.join(sorted(exc.cleanup_reasons)) or 'OTHER'}"
    return message


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Observation stopped before completion.\n")


class _Stop:
    requested = False
    reading_terminal = False

    def interrupt(self, *_args):
        if self.requested:
            return
        self.requested = True
        # Wake a blocking TTY read. Resource acquisition and wire cleanup
        # instead check the sticky flag at safe boundaries.
        if self.reading_terminal:
            self.check()

    def check(self):
        if self.requested:
            raise KeyboardInterrupt

    def read(self, tty, prompt, *, deadline_ns):
        self.reading_terminal = True
        try:
            self.check()
            return tty.read(prompt, secret=True, deadline_ns=deadline_ns)
        finally:
            self.reading_terminal = False


@contextmanager
def _foreground():
    stop = _Stop()
    old = {}
    try:
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            old[sig] = signal.signal(sig, stop.interrupt)
        yield stop
    finally:
        for sig, handler in old.items():
            signal.signal(sig, handler)
    stop.check()


def _original_root():
    home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    return home / "Library/Application Support/AlphaForgePaperT0Sources"


def _publish_original(root, name, original):
    require(root.resolve() == root, "observer_output_path")
    root.mkdir(mode=0o700, exist_ok=True)
    directory = _private_directory(root)
    pending = ".pending-" + uuid4().hex
    try:
        fd = os.open(
            pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory
        )
        try:
            with os.fdopen(fd, "w", encoding="ascii") as stream:
                os.fchmod(stream.fileno(), 0o600)
                json.dump(original, stream, sort_keys=True, separators=(",", ":"))
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            # An existing file, including a link, must never be replaced.
            os.link(pending, name, src_dir_fd=directory, dst_dir_fd=directory)
        except BaseException:
            os.unlink(pending, dir_fd=directory)
            raise
        try:
            os.unlink(pending, dir_fd=directory)
            os.fsync(directory)
        except BaseException:
            os.unlink(name, dir_fd=directory)
            raise
    finally:
        os.close(directory)


def main(argv=None):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--observe-once", action="store_true")
    parser.add_argument("--approved-source-sha256")
    parser.add_argument("--client-id", type=int)
    parser.add_argument(
        "--save-private-original",
        metavar="BASENAME.json",
        help="retain the native wire in the separate private AlphaForgePaperT0Sources directory",
    )
    args = parser.parse_args(argv)
    source = source_digest(ROOT)
    if not args.observe_once:
        require(
            args.approved_source_sha256 is None
            and args.client_id is None
            and args.save_private_original is None,
            "observer_disabled",
        )
        print(json.dumps({"transport": "DISABLED", "source_sha256": source}))
        return 0
    require(source == args.approved_source_sha256, "observer_unapproved_source")
    from alphaforge.ibkr.paper_buy_workflow import default_sdk_source

    name = args.save_private_original
    original = None
    if name is not None:
        require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,62}\.json", name), "observer_output_name")
        root = _original_root()
        require(root.resolve() == root and not os.path.lexists(root / name), "observer_output_path")
        if root.exists():
            os.close(_private_directory(root))
        original = {}
    with (
        _foreground() as stop,
        stage_sdk(default_sdk_source()) as sdk,
        closing(OperatorTerminal()) as tty,
    ):
        expiry = monotonic_ns() + 60_000_000_000
        account = stop.read(
            tty, "Enter the separately authorized Paper TWS account: ", deadline_ns=expiry
        )
        scope = ObserverScope(account, args.client_id)
        terms = [uuid4().hex, account, scope.client_id, source]
        retention = ""
        if name is not None:
            terms.append(str(root / name))
            retention = f"Retain the private raw broker wire at {root / name}. "
        phrase = "OBSERVE ONCE " + digest(terms)
        answer = stop.read(
            tty,
            f"Confirm Owner authorized one observation for {account} on Paper TWS 127.0.0.1:7497, "
            f"client {scope.client_id}. Verify the Paper login, endpoint and unused client ID. "
            f"The observer enforces its own write restrictions. Reviewed source {source}. "
            f"{retention}Type {phrase}\n",
            deadline_ns=expiry,
        )
        require(answer == phrase, "observer_consent_denied")
        require(source_digest(ROOT) == source, "observer_source_changed")

        def check():
            stop.check()
            require(monotonic_ns() < expiry, "observer_consent_expired")

        result = _observe(
            scope, sdk, _ProbeActivation(check), check_stop=stop.check, private_original=original
        )
    if original is not None:
        original["source_sha256"] = source
        _publish_original(root, name, original)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ObservationError as exc:
        sys.exit(_refusal_message(exc))
    except (Exception, KeyboardInterrupt):
        sys.exit("Observation stopped before completion.")
