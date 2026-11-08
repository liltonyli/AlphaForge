"""Manually opted-in Paper GET smoke test; dry-run never loads credentials."""

import argparse
import json

from alphaforge.paper.alpaca_readonly import PAPER_HOST, AlpacaPaperReadOnly
from alphaforge.paper.paper_identity import load_identity
from alphaforge.paper.readonly_models import (
    PaperReadConfig,
    ReadErrorCode,
    ReadOnlyError,
    identity,
)
from alphaforge.verification.alpaca import load_credentials


class _SafeParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        # argparse's ordinary error can echo an unknown argument or account identifier.
        self.exit(2, "invalid_smoke_arguments; use --help\n")


def _emit(result: dict) -> None:
    # Only locally authored labels/booleans enter output; never serialize observations.
    print(json.dumps(result, sort_keys=True))


def main(argv: list[str] | None = None) -> int:
    parser = _SafeParser(
        description="Manual Alpaca Paper GET checks; default offline dry-run", allow_abbrev=False
    )
    parser.add_argument("--allow-paper-get", action="store_true", help="Enable real Paper GETs")
    parser.add_argument("--paper-host", help="Must be exactly paper-api.alpaca.markets")
    identities = parser.add_mutually_exclusive_group()
    identities.add_argument(
        "--expected-account-id", help="Independently obtained Paper account UUID"
    )
    identities.add_argument(
        "--use-local-paper-identity",
        action="store_true",
        help="Use the private account-number-confirmed local UUID pin",
    )
    args = parser.parse_args(argv)
    result = {
        "mode": "paper_get" if args.allow_paper_get else "offline_dry_run",
        "reconciled": False,
        "atomic": False,
        "checks": [],
    }
    if not args.allow_paper_get:
        result.update(status="DRY_RUN", credentials_loaded=False, requests_attempted=False)
        _emit(result)
        return 0

    # Validate operator intent/identity before the existing approved loader is called.
    try:
        if args.paper_host != PAPER_HOST:
            raise ReadOnlyError(ReadErrorCode.CONFIGURATION)
        expected_id = load_identity() if args.use_local_paper_identity else args.expected_account_id
        identity(expected_id)
    except ReadOnlyError:
        result.update(status="FAILED", failure_category=ReadErrorCode.CONFIGURATION.value)
        _emit(result)
        return 2

    try:
        credentials = load_credentials()
        client = AlpacaPaperReadOnly(
            PaperReadConfig(enabled=True, credentials=credentials, account_id=expected_id)
        )
    except Exception:
        # Loader/config exceptions may include private paths or custom exception content.
        result.update(status="FAILED", failure_category=ReadErrorCode.CREDENTIALS.value)
        _emit(result)
        return 1

    for operation, read in (
        ("account", client.read_account),
        ("orders", client.read_orders),
        ("positions", client.read_positions),
    ):
        check = {
            "operation": operation,
            "request_success": False,
            "schema_validation": "not_confirmed",
            "pagination": "not_confirmed" if operation == "orders" else "not_applicable",
        }
        result["checks"].append(check)
        try:
            observation = read()
            check.update(request_success=True, schema_validation="passed")
            if operation == "orders":
                check["pagination"] = (
                    "traversal_exhausted" if observation.pagination_exhausted else "incomplete"
                )
            # Successful GET/schema validation never authorizes execution or reconciliation.
        except ReadOnlyError as exc:
            check["failure_category"] = exc.code.value
            result["status"] = "FAILED"
            _emit(result)
            return 1
        except Exception:
            check["failure_category"] = "unexpected_read_failure"
            result["status"] = "FAILED"
            _emit(result)
            return 1
    result["status"] = "READS_VALIDATED"
    _emit(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
