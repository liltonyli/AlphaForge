"""Offline admission boundary: data consistency never establishes Broker authority.

The only collector recheck supported here is PR #30's synthetic single-order GET.
No authority/provider/credential callback, transport or production activation seam
exists. Existing reports are never promoted, and no collection is performed here.
"""

import os
from datetime import datetime

from alphaforge.paper.get_provenance_models import (
    DeclaredGETRegistration,
    DeclaredIssuerState,
    DeclaredSource,
    GETProvenanceAssessment,
)
from alphaforge.paper.get_provenance_models import ProvenanceCode as C
from alphaforge.paper.get_provenance_models import ProvenanceOutcome as O
from alphaforge.paper.readonly_models import check
from alphaforge.paper.reconciliation import _hash
from alphaforge.paper.recovery_get import ControlledRecoveryGET, _ns
from alphaforge.paper.recovery_get_models import (
    RecoveryLookupReport,
    RecoveryOutcome,
    date,
    validate_report,
)


def assess_get_provenance(
    report: RecoveryLookupReport | None = None,
    *,
    declared: DeclaredGETRegistration | None = None,
    current: DeclaredGETRegistration | None = None,
    collector: ControlledRecoveryGET | None = None,
    evaluated_at: datetime | None = None,
) -> GETProvenanceAssessment:
    """Check supplied claims and optionally the original volatile receipt issuer.

    Independently supply current declarations; report/context copies are not an
    authority. Even the strongest successful consistency recheck ends at
    AUTHORITY_UNAVAILABLE, never authenticated provenance. No result is a lease.
    """
    process = os.getpid()

    def result(
        outcome: O,
        code: C,
        at: datetime | None = None,
        declared_hash: str | None = None,
        raw_hash: str | None = None,
    ) -> GETProvenanceAssessment:
        candidate = GETProvenanceAssessment(1, outcome, code, at, declared_hash, raw_hash)
        # All report construction/validation precedes this final process gate.
        if os.getpid() != process:
            return GETProvenanceAssessment(1, O.INVALID, C.PROCESS, None, None, None)
        return candidate

    try:
        for registration in (declared, current):
            if registration is not None:
                if type(registration) is not DeclaredGETRegistration:
                    return result(O.INVALID, C.INVALID)
                DeclaredGETRegistration.__post_init__(registration)
        if report is not None:
            validate_report(report)
        if collector is not None and type(collector) is not ControlledRecoveryGET:
            return result(O.INVALID, C.INVALID)
        at = date(evaluated_at) if evaluated_at is not None else None
        if declared is None or current is None or at is None:
            return result(O.INCOMPLETE, C.MISSING)
        if DeclaredIssuerState.REVOKED in (declared.state, current.state):
            return result(O.REVOKED, C.REVOKED, at)
        if (
            declared.state is DeclaredIssuerState.UNKNOWN
            or current.state is DeclaredIssuerState.UNKNOWN
        ):
            return result(O.INCOMPLETE, C.UNKNOWN, at)
        if declared != current:
            return result(O.INVALID, C.BINDING, at)
        context = current.lookup
        if at < context.registered_at:
            return result(O.INVALID, C.CLOCK, at)
        if at >= min(context.expires_at, context.credential_expires_at):
            return result(O.EXPIRED, C.EXPIRED, at)
        declared_hash = _hash(current)
        if report is None:
            return result(O.INCOMPLETE, C.MISSING, at, declared_hash)
        if report.outcome is RecoveryOutcome.REVOKED:
            return result(O.REVOKED, C.REVOKED, at, declared_hash)
        if report.outcome is RecoveryOutcome.EXPIRED:
            return result(O.EXPIRED, C.EXPIRED, at, declared_hash)
        if report.outcome is RecoveryOutcome.INVALID:
            return result(O.INVALID, C.INVALID, at, declared_hash)
        if report.outcome not in (RecoveryOutcome.OBSERVED_UNVERIFIED, RecoveryOutcome.NOT_FOUND):
            return result(O.INCOMPLETE, C.MISSING, at, declared_hash)
        if report.context != context:
            return result(O.INVALID, C.BINDING, at, declared_hash)
        check(context.registered_at <= report.started_at <= report.completed_at)
        check(report.completed_at - report.started_at <= context.max_collection_span)
        check(
            report.monotonic_completed_ns - report.monotonic_started_ns
            <= _ns(context.max_collection_span)
        )
        check(
            report.expires_at
            == min(
                context.expires_at,
                context.credential_expires_at,
                report.started_at + context.max_observation_age,
            )
        )
        if at < report.completed_at:
            return result(O.INVALID, C.CLOCK, at, declared_hash)
        if at >= report.expires_at or at - report.started_at >= context.max_observation_age:
            return result(O.EXPIRED, C.EXPIRED, at, declared_hash)
        # Without the actual original collector, valid-looking reports/hashes are
        # still caller data. Imported provenance is not reclassified by a fixture.
        if collector is None or declared.source is DeclaredSource.IMPORTED:
            return result(O.UNVERIFIED, C.DECLARED_ONLY, at, declared_hash, report.raw_sha256)
        if not collector.is_current(report, context):
            return result(O.INVALID, C.NOT_CURRENT, at, declared_hash)
        # No protected credential/session issuer exists. Do not invent one from
        # successful parser/currentness checks, a private object or a UUID.
        return result(O.AUTHORITY_UNAVAILABLE, C.UNAVAILABLE, at, declared_hash, report.raw_sha256)
    except Exception:
        return result(O.INVALID, C.INVALID)
    except BaseException:
        # Catchable interruption is incomplete, never a completed admission.
        return result(O.INCOMPLETE, C.MISSING)
