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
from alphaforge.ibkr.active_order_observer import ObserverRefusal, ObserverScope, _observe  # noqa: E402
from alphaforge.ibkr.live_quote_probe import _ProbeActivation, digest, source_digest  # noqa: E402
from alphaforge.ibkr.observations import ObservationError, require  # noqa: E402
from alphaforge.ibkr.sdk_source import stage_sdk  # noqa: E402

# Only literal public codes can cross stderr, including failures from SDK and I/O helpers.
_PUBLIC_CODES = frozenset(
    """
    observer_account_mismatch observer_before_request observer_broker_error
    observer_callback_fields observer_callback_pair observer_connect_ack observer_consent_denied
    observer_consent_expired observer_disabled observer_duplicate_conflict
    observer_early_handshake observer_endpoint observer_fill_price_conflict
    observer_filled_conflict observer_inactive_or_invalid observer_incomplete_close
    observer_next_id_conflict observer_order_account_or_allocation observer_order_identity
    observer_order_status_conflict observer_packet_correspondence observer_paper_account
    observer_perm_conflict observer_perm_id observer_remaining observer_scope
    observer_sdk_denied observer_sdk_payload observer_source_changed
    observer_terminal_or_rejected_order observer_timeout observer_transport_fault
    observer_unapproved_source observer_unexpected_callback observer_unexpected_close
    observer_unexpected_packet observer_unpaired_order observer_wire_extra observer_wire_frame
    bootstrap_message_type bootstrap_missing_field bootstrap_representation_conflict
    bootstrap_unknown_fields incompatible_bootstrap_signature incompatible_bootstrap_type
    incompatible_bootstrap_wrapper invalid_integer invalid_number negative_zero
    operator_approval_expired operator_approval_missing operator_input_bound
    lease_directory_changed lease_inode_changed lease_not_owned unsafe_lease_directory
    unsafe_lease_file probe_socket_reuse isolated_mac_required python_version protobuf_version
    sdk_already_imported sdk_import_origin sdk_runtime_version sdk_setup_hash sdk_source_bound
    sdk_source_count sdk_source_hash sdk_source_path sdk_stage_integrity incompatible_sdk_client
    incompatible_sdk_signature invalid_sdk_deadline outbound_bound outbound_deadline_or_clock
    outbound_message_denied outbound_operation_denied sdk_dispatch_incomplete
    sdk_handshake_not_started sdk_method_forbidden sdk_operation_denied sdk_process_changed
    sdk_unexpected_connection unsupported_offline_server_version wire_api_hello_denied
    wire_buffer_bound wire_clock_invalid wire_connect_incomplete wire_connect_reuse
    wire_connect_signature wire_connection_reuse wire_deadline wire_decode_overlap
    wire_dispatch_during_decode wire_endpoint_conflict wire_evidence_bound wire_frame_length
    wire_handshake_shape wire_lifecycle_evidence_failed wire_message_id wire_no_connection
    wire_no_negotiation wire_not_connected wire_overlapping_write wire_packet_source
    wire_queue_closed wire_queue_session_fault wire_read_shape wire_sdk_types wire_sdk_version
    wire_server_version wire_short_write_failure wire_socket_not_fenced wire_unapproved_packet
""".split()
)


def _refusal_message(exc):
    if len(exc.args) != 1 or type(exc.args[0]) is not str or exc.args[0] not in _PUBLIC_CODES:
        return "Observation stopped before completion."
    message = f"Observation refused ({exc.args[0]})."
    if type(exc) is ObserverRefusal:
        cleanup = "FAILED" if exc.cleanup_failed else "NO_FAILURE_REPORTED"
        message += f" {exc.detail} cleanup={cleanup}"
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


def main(argv=None):
    parser = _Parser(description=__doc__, allow_abbrev=False)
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
        phrase = "OBSERVE ONCE " + digest([uuid4().hex, account, scope.client_id, source])
        answer = stop.read(
            tty,
            f"Confirm Owner authorized one observation for {account} on Paper TWS 127.0.0.1:7497, "
            f"client {scope.client_id}. Verify the Paper login, endpoint and unused client ID. "
            f"The observer enforces its own write restrictions. Reviewed source {source}. "
            f"Type {phrase}\n",
            deadline_ns=expiry,
        )
        require(answer == phrase, "observer_consent_denied")
        require(source_digest(ROOT) == source, "observer_source_changed")

        def check():
            stop.check()
            require(monotonic_ns() < expiry, "observer_consent_expired")

        result = _observe(scope, sdk, _ProbeActivation(check), check_stop=stop.check)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ObservationError as exc:
        sys.exit(_refusal_message(exc))
    except (Exception, KeyboardInterrupt):
        sys.exit("Observation stopped before completion.")
