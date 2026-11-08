"""First-use account-number confirmation. One explicitly opted-in Paper account GET."""

import getpass
import warnings

from alphaforge.paper.alpaca_readonly import PAPER_HOST, PaperHTTPTransport, _response
from alphaforge.paper.paper_identity import (
    forget_identity,
    identity_directory,
    publish_identity,
    require_absent,
)
from alphaforge.paper.readonly_models import (
    Endpoint,
    PaperDiscoveryConfig,
    ReadErrorCode,
    ReadOnlyError,
    ReadRequest,
    account_number,
    check,
    identity,
)
from alphaforge.paper.readonly_smoke import _emit, _SafeParser
from alphaforge.verification.alpaca import load_credentials


def main(argv: list[str] | None = None) -> int:
    parser = _SafeParser(
        description="First-use Paper account pin; default offline", allow_abbrev=False
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--allow-account-discovery", action="store_true")
    modes.add_argument("--forget-local-identity", action="store_true")
    parser.add_argument("--paper-host", help="Must be exactly paper-api.alpaca.markets")
    args = parser.parse_args(argv)
    if not args.allow_account_discovery and not args.forget_local_identity:
        _emit({"status": "DRY_RUN", "credentials_loaded": False, "requests_attempted": False})
        return 0
    try:
        if args.forget_local_identity:
            forget_identity()
            _emit({"status": "LOCAL_IDENTITY_REMOVED", "requests_attempted": False})
            return 0
        check(args.paper_host == PAPER_HOST, ReadErrorCode.CONFIGURATION)
        # getpass must not silently fall back to an echoing stdin in a non-TTY environment.
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            expected = account_number(getpass.getpass("Paper Dashboard account number (hidden): "))
        with identity_directory(create=True) as fd:
            require_absent(fd)
            credentials = load_credentials()
            config = PaperDiscoveryConfig(
                enabled=True, credentials=credentials, expected_account_number=expected
            )
            status, body = PaperHTTPTransport().get(ReadRequest(Endpoint.ACCOUNT), config)
            data = _response(status, body, credentials)
            check(type(data) is dict)
            check(account_number(data.get("account_number")) == expected, ReadErrorCode.IDENTITY)
            account_id = identity(data.get("id"))
            # No raw provider response, account number or financial fields are retained.
            credentials.guard_artifact(account_id)
            publish_identity(fd, account_id)
        _emit(
            {
                "status": "IDENTITY_PINNED",
                "identity_check": "operator_account_number_match",
                "reconciled": False,
            }
        )
        return 0
    except ReadOnlyError as exc:
        category = exc.code.value
    except Exception:
        category = "bootstrap_failed"
    _emit({"status": "FAILED", "failure_category": category})
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
