"""Offline consistency vocabulary; no authenticated financial admission exists here."""

from dataclasses import fields, is_dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from types import UnionType
from typing import get_args, get_origin, get_type_hints

from alphaforge.paper.financial_evidence import _validate_report_value
from alphaforge.paper.models import amount
from alphaforge.paper.readonly_models import Observation, check, utc_time


class AdmissionOutcome(StrEnum):
    CONSISTENT_UNVERIFIED = "CONSISTENT_UNVERIFIED"
    BLOCKED = "BLOCKED"
    INDETERMINATE = "INDETERMINATE"
    INVALID = "INVALID"


class AdmissionCode(StrEnum):
    MISSING = "missing_evidence"
    BINDING = "binding_mismatch"
    SCOPE = "unsupported_scope"
    STALE = "expired_or_stale"
    REVOKED = "claim_revoked"
    PROVENANCE = "incomplete_provenance"
    EXPOSURE = "existing_or_unresolved_exposure"
    INCOMPLETE = "incomplete_inventory"
    RESTRICTED = "restricted_account"
    FEES = "fee_policy_not_supported"
    BUDGET = "candidate_exceeds_simulated_cap"
    RISK = "risk_limits_exceeded"
    INVALID = "invalid_or_contradictory_input"


def validate_contract(value: object, expected: object) -> None:
    """Validate trusted declared schemas, never candidate-supplied annotations.

    Reuse the financial graph validator for generic broker observations. This
    bounded schema also has timedelta fields; no shared codec/schema is changed.
    Constructors are rechecked because frozen dataclasses are not authenticity.
    """
    origin, args = get_origin(expected), get_args(expected)
    if origin is UnionType:
        matches = [t for t in args if type(value) is (get_origin(t) or t)]
        check(len(matches) == 1)
        validate_contract(value, matches[0])
        return
    check(type(value) is (origin or expected))
    if expected is Observation:
        check(len(value.records) <= 512 and len(value.page_hashes) <= 512)
        _validate_report_value(value, expected)
    elif origin is tuple:
        check(len(value) <= 512)
        if len(args) == 2 and args[1] is Ellipsis:
            for item in value:
                validate_contract(item, args[0])
        else:
            check(len(value) == len(args))
            for item, annotation in zip(value, args, strict=True):
                validate_contract(item, annotation)
    elif expected is datetime:
        utc_time(value)
    elif expected is Decimal:
        amount(value)
    elif expected is str:
        check(len(value) <= 4096)
    elif expected is int:
        check(0 <= value <= 2**63 - 1)
    elif is_dataclass(expected):
        schema = fields(expected)
        check(set(vars(value)) == {f.name for f in schema})
        annotations = get_type_hints(expected)
        for f in schema:
            validate_contract(getattr(value, f.name), annotations[f.name])
        validator = getattr(expected, "__post_init__", None)
        if validator is not None:
            validator(value)
    else:
        check(
            expected in (str, int, bool, Decimal, timedelta, type(None))
            or issubclass(expected, StrEnum)
        )
