"""Owner workflow: original history materials, offline TTY resolution, fresh BUY terms.

Material import never supplies approval. The launcher alone selects the fixed
canonical path; these helpers have no network, SDK staging or automatic retry.
"""

import hashlib
import json
import os
import pwd
import stat
import uuid
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from time import monotonic_ns

from alphaforge.ibkr.activation_io import OperatorTerminal, _private_directory
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.paper_buy import digest, replay_slot
from alphaforge.ibkr.paper_buy_presend import (
    WORKFLOW_HISTORY_PREMISES,
    HistoryReview,
    ResolutionApproval,
    ResolutionReport,
    _candidate,
    _no_native,
    replay_resolution,
    successor_content,
)
from alphaforge.ibkr.paper_buy_presend_evidence import proposal_from_content
from alphaforge.ibkr.runtime_lease import LocalClientLease
from alphaforge.ibkr.wire import SDKBindings
from alphaforge.paper.models import utc
from alphaforge.paper.storage import StateStore


def canonical_root() -> Path:
    return (
        Path(pwd.getpwuid(os.getuid()).pw_dir) / "Library/Application Support/AlphaForge/PaperBuyV1"
    )


def default_sdk_source() -> Path:
    return (
        Path(pwd.getpwuid(os.getuid()).pw_dir) / "Applications/TWS API 1052.01/source/pythonclient"
    )


@dataclass(frozen=True)
class HistoryMaterials:
    """Imported documents and claimed coverage only; no consent or review flag."""

    orders: tuple[bytes, ...]
    executions: tuple[bytes, ...]
    coverage_start: datetime
    coverage_end: datetime
    paths: tuple[Path, ...] = ()


def _read_original(path: Path, *, max_bytes: int = 1_048_576) -> bytes:
    directory = _private_directory(path.parent)
    fd = None
    try:
        fd = os.open(
            path.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
        )
        before = os.fstat(fd)
        require(
            stat.S_ISREG(before.st_mode)
            and before.st_uid == os.getuid()
            and stat.S_IMODE(before.st_mode) == 0o600
            and before.st_nlink == 1,
            "history_private_original",
        )
        require(0 < before.st_size <= max_bytes, "history_original_bound")
        data = os.read(fd, before.st_size + 1)
        after = os.fstat(fd)
        require(
            len(data) == before.st_size
            and (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
            == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns),
            "history_original_changed",
        )
        return data
    finally:
        if fd is not None:
            os.close(fd)
        os.close(directory)


def load_history(
    orders: tuple[Path, ...], executions: tuple[Path, ...], *, start: datetime, end: datetime
) -> HistoryMaterials:
    utc(start)
    utc(end)
    require(
        start < end and orders and executions and len(orders) + len(executions) <= 32,
        "history_material_scope",
    )
    originals = tuple(_read_original(path) for path in (*orders, *executions))
    require(sum(map(len, originals)) <= 8_000_000, "history_original_bound")
    require(
        len({hashlib.sha256(raw).digest() for raw in originals}) == len(originals),
        "history_duplicate_original",
    )
    return HistoryMaterials(
        originals[: len(orders)], originals[len(orders) :], start, end, (*orders, *executions)
    )


def _proposed_review(materials: HistoryMaterials, account: str, now: datetime) -> HistoryReview:
    """Prepare the exact statements to display; only TTY acceptance makes them consent."""
    require(type(materials) is HistoryMaterials, "history_materials_required")
    manifest = {
        "profile": "owner-broker-history-review-v2",
        "account": account,
        "start": materials.coverage_start.isoformat(),
        "end": materials.coverage_end.isoformat(),
    }
    for name, originals in (("orders", materials.orders), ("executions", materials.executions)):
        manifest[name] = {
            "scope": "ACCOUNT_ALL_CLIENTS_AND_MANUAL",
            "states": "ALL_HISTORICAL",
            "rows": [],
            "artifacts": [hashlib.sha256(raw).hexdigest() for raw in originals],
        }
    return HistoryReview(
        account,
        materials.coverage_start,
        materials.coverage_end,
        now,
        materials.orders + materials.executions,
        json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode(),
        WORKFLOW_HISTORY_PREMISES,
    )


def resolve_with_terminal(
    root: Path,
    materials: HistoryMaterials,
    sdk: SDKBindings,
    terminal: OperatorTerminal,
    *,
    source_check,
) -> ResolutionReport:
    """Hold original Slot/client locks through one exact, offline TTY decision."""
    require(type(terminal) is OperatorTerminal, "buy_real_terminal_required")
    source_check()
    store = StateStore(root / "slot.sqlite3", create=False, timeout=0.1, execution=True)
    try:
        header, entries, checkpoint = store.read()
        state = replay_slot(header, entries, checkpoint)
        with LocalClientLease(header["binding"]["client_id"]) as lease:
            # No imported document can supply premises, a nonce, or an approval.
            proposed = _proposed_review(materials, header["binding"]["account"], datetime.now(UTC))
            content = _candidate(store, proposed, sdk, datetime.now(UTC))
            identifier = digest(content)
            sources = json.loads(proposed.manifest)
            prompt = (
                "OFFLINE PRE-SEND RESOLUTION. No connection or order is authorized.\n"
                f"Paper account: {proposed.account}\n"
                f"History UTC coverage: {proposed.coverage_start.isoformat()} through "
                f"{proposed.coverage_end.isoformat()}\n"
                f"Orders documents: {len(materials.orders)}; "
                f"executions documents: {len(materials.executions)}.\n"
                f"Original source SHA-256: {header['binding']['source_sha256']}\n"
                f"Original deployment SHA-256: {header['binding']['deployment_sha256']}\n"
                "These counts are files, not verified page counts. Inspect EVERY PAGE of the "
                "documents and their unfiltered historical account/client/manual scope.\n"
                "Original source SHA-256 inventory:\n"
                + "\n".join(
                    sources[category]["artifacts"][i]
                    for category in ("orders", "executions")
                    for i in range(len(sources[category]["artifacts"]))
                )
                + "\nThe following are YOUR proposed attestations, not verified Broker facts:\n"
                + "\n".join(WORKFLOW_HISTORY_PREMISES)
                + "\nApproval permanently retires only the original attempt and releases only its "
                "reservation once. It does not authorize a successor or any send.\n"
                f"Within 120 seconds, type exactly CLOSE PRESEND {identifier} then press Enter:\n"
            )
            deadline = monotonic_ns() + 120_000_000_000
            answer = terminal.read(prompt, secret=True, deadline_ns=deadline)
            require(
                monotonic_ns() < deadline and answer == "CLOSE PRESEND " + identifier,
                "presend_owner_denied_or_expired",
            )
            now = datetime.now(UTC)
            source_check()
            if materials.paths:
                require(
                    tuple(_read_original(path) for path in materials.paths)
                    == materials.orders + materials.executions,
                    "history_original_changed",
                )
            lease.check()
            require(
                digest(_candidate(store, proposed, sdk, now)) == identifier,
                "presend_review_changed",
            )
            approval = ResolutionApproval(
                identifier, uuid.uuid4().hex, now, now + timedelta(seconds=5), "CLOSE_PRESEND"
            )
            from dataclasses import asdict

            resolution = {"content": content, "approval": asdict(approval), "closed_at": now}
            changes = {
                "status": "CLOSED_PRESEND",
                "reserved_cash": Decimal(0),
                "reserved_fees": Decimal(0),
                "approval_consumed": True,
                "recovery_only": True,
                "resolution": resolution,
            }
            event = {"event": "close_presend", "_state_changes": changes}
            updated = replay_resolution(header, entries, state, event)
            lease.check()
            store.append("RECOVERY", event, updated)
            return ResolutionReport("CLOSED_PRESEND", "presend_retired_no_execution", identifier)
    finally:
        store.close()


def assess_materials(root: Path, materials: HistoryMaterials, sdk: SDKBindings) -> ResolutionReport:
    """Preview proposed statements; does not treat import as Owner attestation."""
    store = StateStore(root / "slot.sqlite3", create=False, timeout=0.1, execution=True)
    try:
        header, _, _ = store.read()
        with LocalClientLease(header["binding"]["client_id"]):
            proposed = _proposed_review(materials, header["binding"]["account"], datetime.now(UTC))
            _candidate(store, proposed, sdk, datetime.now(UTC))
            return ResolutionReport("READY_FOR_OWNER_REVIEW", "history_not_yet_owner_attested")
    except Exception:
        return ResolutionReport("BLOCKED", "presend_evidence_or_ownership_incomplete")
    finally:
        store.close()


def fresh_successor_proposal(
    root: Path, terminal: OperatorTerminal, *, financial_profile: str | None = None
):
    """Reuse validated instrument/account metadata; ask only fresh financial decisions."""
    require(type(terminal) is OperatorTerminal, "buy_real_terminal_required")
    store = StateStore(root / "slot.sqlite3", create=False, timeout=0.1, execution=True)
    try:
        header, entries, checkpoint = store.read()
        state = replay_slot(header, entries, checkpoint)
        _no_native(root / "slot.sqlite3")
        original = proposal_from_content(header["proposal"])
        require("resolution" in state and "successor" not in state, "presend_successor_unavailable")
        from alphaforge.ibkr.paper_buy_financial import FUNCTIONAL_PROFILE
        from alphaforge.ibkr.paper_local_recovery import PROFILE as LOCAL_PROFILE

        policy_notice = ""
        if state["resolution"]["content"]["profile"] == LOCAL_PROFILE:
            require(financial_profile == FUNCTIONAL_PROFILE, "local_recovery_functional_only")
            policy_notice = (
                "Prior closure used trusted local pre-send recovery only. Broker account-global "
                "history and other clients/manual activity remain NOT_VERIFIED. The strict "
                "historical policy has NOT passed. Only Paper functional acceptance is allowed.\n"
            )
        answer = terminal.read(
            f"Fresh terms for ONE {original.contract.symbol} share, "
            f"Paper account {original.account}.\n"
            + policy_notice
            + "No previous price or authorization will be reused. "
            "Enter three USD decimal amounts:\n"
            "LIMIT FEE_RESERVE MAXIMUM_RISK (maximum risk <= 2000); "
            "then Enter within 120 seconds:\n",
            secret=True,
            deadline_ns=monotonic_ns() + 120_000_000_000,
        )
        terms = answer.split()
        require(len(terms) == 3, "successor_fresh_terms_required")
        proposal = replace(
            original,
            session=uuid.uuid4().hex,
            key=uuid.uuid4().hex,
            limit=Decimal(terms[0]),
            fee_budget=Decimal(terms[1]),
            maximum_risk=Decimal(terms[2]),
        )
        successor_content(state, proposal, financial_profile=financial_profile)
        return proposal
    finally:
        store.close()
