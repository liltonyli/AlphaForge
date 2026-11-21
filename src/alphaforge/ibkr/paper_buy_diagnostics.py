"""Fixed, public failure diagnostics; never serialize private exception payloads."""

from collections.abc import Iterator
from contextlib import contextmanager
from enum import StrEnum


class BuyStage(StrEnum):
    PREFLIGHT = "PREFLIGHT"
    SOURCE = "SOURCE"
    TERMINAL = "TERMINAL"
    SDK = "SDK"
    RUNTIME = "RUNTIME"
    CONNECTION_CONSENT = "CONNECTION_CONSENT"
    PREMISES_CONSENT = "PREMISES_CONSENT"
    CLIENT_LEASE = "CLIENT_LEASE"
    SLOT = "SLOT"
    ACQUISITION = "ACQUISITION"
    FINAL_APPROVAL = "FINAL_APPROVAL"
    DISPATCH = "DISPATCH"


# Exact known literals only. Prefix matching could disclose arbitrary private text.
_SAFE_CODES = frozenset(
    {
        "buy_isolated_python",
        "buy_explicit_inputs",
        "buy_source_not_approved",
        "buy_duplicate_json",
        "buy_proposal_fields",
        "buy_decimal_strings",
        "buy_existing_slot_recovery_required",
        "buy_connection_denied",
        "buy_premises_denied",
        "buy_owner_denied",
        "buy_summary_end",
        "buy_summary",
        "buy_summary_amount",
        "buy_observation_timeout",
        "buy_session_fault",
        "buy_readiness_changed",
        "buy_quote_stale",
        "buy_quote_risk",
        "buy_approval_expired",
        "buy_killed",
        "buy_session_expired",
        "client_id_already_owned",
        "operator_approval_expired",
        "operator_approval_missing",
        "operator_input_bound",
        "operator_terminal_required",
        "private_directory_mode",
        "private_directory_symlink",
        "private_preflight_file",
        "preflight_size",
        "sdk_source_count",
        "sdk_source_hash",
        "sdk_setup_hash",
        "sdk_runtime_version",
        "sdk_import_origin",
        "isolated_mac_required",
        "python_version",
        "protobuf_version",
    }
)


class BuyStopped(ValueError):
    def __init__(self, stage: BuyStage, cause: BaseException) -> None:
        code = "unexpected_failure"
        if isinstance(cause, KeyboardInterrupt):
            code = "operator_interrupted"
        elif isinstance(cause, PermissionError):
            code = "permission_denied"
        elif isinstance(cause, FileNotFoundError):
            code = "required_file_missing"
        elif isinstance(cause, UnicodeError):
            code = "operator_input_encoding"
        elif isinstance(cause, ValueError) and len(cause.args) == 1:
            value = cause.args[0]
            if type(value) is str and value in _SAFE_CODES:
                code = value
        self.stage, self.code = stage, code
        super().__init__(f"stage={stage.value} code={code}")


@contextmanager
def failure_stage(stage: BuyStage) -> Iterator[None]:
    """Annotate failure only; preserve all existing control flow and cleanup."""
    try:
        yield
    except BuyStopped:
        raise
    except (Exception, KeyboardInterrupt) as exc:
        raise BuyStopped(stage, exc) from None
