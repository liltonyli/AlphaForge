"""Scoped admission with deterministic offline observer results and native-format exports."""

import json
import os
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from test_ibkr_paper_cutoff_activity import record
from test_ibkr_paper_cutoff_positions import CASH, FIRST, FLAT, LONG
from test_ibkr_paper_pilot_evidence import BINDING
from test_ibkr_paper_pilot_evidence import pilot_packet as pilot_packet

from alphaforge.ibkr import paper_cutoff_account as cash_reader
from alphaforge.ibkr import paper_cutoff_activity as activity_reader
from alphaforge.ibkr import paper_cutoff_orders as orders_reader
from alphaforge.ibkr import paper_operational as op
from alphaforge.ibkr import paper_pilot_evidence as pe

NOW = datetime(2026, 12, 1, 19, 0, tzinfo=UTC)
CLOCK = 180_000_000_000
CASH_ROLES = {role: role + ".json" for role in ("intent", "approval", "raw", "result")}


def write(path, raw):
    if path.exists():
        path.chmod(0o600)
    path.write_bytes(raw)
    path.chmod(0o400)
    if path.suffix in (".pdf", ".csv"):
        sec = (NOW - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(seconds=1) - 2
        # Real native file times may have sub-microsecond precision.
        os.utime(path, ns=(sec * 10**9, sec * 10**9 + 999))


@pytest.fixture
def scoped(monkeypatch, pilot_packet):
    monkeypatch.setattr(pe, "_clock", lambda: (NOW, CLOCK))
    packet = pilot_packet(**BINDING)
    receipt = packet / "receipt.json"
    m = json.loads(receipt.read_bytes())
    m["policy"] = pe.POLICY_SCOPED_OWNER
    for name in ("working_views", "source_exclusions", "activity", "snapshot"):
        m.pop(name)
    m["owner"] = {k: m["owner"][k] for k in ("inventory", "original")}
    saved = (NOW - timedelta(seconds=2)).isoformat()
    m["sources"] = {
        "activity": {"original": "activity.pdf", "selected_day": "2026-12-01", "saved_at": saved},
        "positions": {"original": "positions.csv", "saved_at": saved},
        "orders": {"original": "orders.json"},
        "config_original": "config.txt",
        "cash": CASH_ROLES.copy(),
    }
    for name in m["originals"]:
        (packet / name).unlink()
    raw = {
        n: ("SYNTHETIC " + n).encode()
        for n in ("owner.txt", "config.txt", "orders.json", *CASH_ROLES.values())
    }
    raw["positions.csv"] = FLAT
    raw["activity.pdf"] = b"SYNTHETIC extracted page"
    for name, data in raw.items():
        write(packet / name, data)
    m["originals"] = {n: pe._sha(data) for n, data in raw.items()}
    times = dict(
        started_at=NOW - timedelta(seconds=3),
        started_ns=CLOCK - 3_000_000_000,
        completed_at=NOW - timedelta(seconds=2),
        completed_ns=CLOCK - 2_000_000_000,
    )
    orders = orders_reader.ScopedOrders(
        BINDING["account"],
        19,
        BINDING["source_sha256"],
        m["originals"]["orders.json"],
        query_started_at=times["started_at"],
        query_started_ns=times["started_ns"],
        **times,
    )
    cash = cash_reader.CutoffCash(
        account=BINDING["account"],
        available_funds=Decimal("1200.45"),
        total_cash_value=Decimal("1100.99"),
        source_sha256=BINDING["source_sha256"],
        deployment_sha256=pe._cash_deployment(BINDING["source_sha256"]),
        scope_sha256="e" * 64,
        cleanup_detail_available=True,
        client_id=70001,
        session="f" * 32,
        generation=1,
        **{role + "_sha256": m["originals"][n] for role, n in CASH_ROLES.items()},
        **times,
    )
    old = (NOW - timedelta(minutes=1)).strftime("%Y%m%d-%H:%M:%S")
    context = SimpleNamespace(
        m=m, packet=packet, cash=cash, orders=orders, page=record(SendingTime=old, TransactTime=old)
    )

    def replay_orders(data, *, sdk, account, source_sha256):
        assert data == raw["orders.json"] and sdk is context
        assert account == BINDING["account"] and source_sha256 == BINDING["source_sha256"]
        return context.orders

    def replay_cash(sdk, directory, *, account):
        assert directory == packet and sdk is context and account == BINDING["account"]
        return context.cash

    monkeypatch.setattr(orders_reader, "read_scoped_orders", replay_orders)
    monkeypatch.setattr(cash_reader, "read_cutoff_cash", replay_cash)
    monkeypatch.setattr(activity_reader, "_pages", lambda data: [context.page])

    def read(**kwargs):
        write(receipt, json.dumps(m).encode())
        return pe.read_pilot_evidence(packet, **(BINDING | {"sdk": context} | kwargs))

    context.read = read
    return context


def test_scoped_observations_are_inert_and_owner_limits_explicit(scoped):
    proposal = scoped.read()
    assert proposal.grade == "UNVERIFIED" and proposal.verified_at is None
    assert json.loads(proposal.review_text)["receipt"] == scoped.m
    summary = json.loads(proposal.review_text)["scoped_observations"]
    assert summary["visible_window_messages"] == summary["portfolio_security_rows"] == 0
    assert summary["broker_certified_activity_through"] is None
    assert (
        summary["available_funds_usd"] == "1200.45" and summary["total_cash_value_usd"] == "1100.99"
    )
    assert summary["cash_observer_client_id"] != summary["orders_observer_client_id"]
    assert op._custody(op._pilot_terms(proposal)) == op.SCOPED_CUSTODY
    assert op._cutoff_review(proposal)["residual_disposition"] == op.SCOPED_RESIDUAL
    assert op._custody(op._pilot_terms(replace(proposal, policy=pe.POLICY))) == op.CUSTODY
    with pytest.raises(ValueError, match="owner_tty_required"):
        op._review_evidence(
            None,
            scoped.packet,
            proposal,
            BINDING
            | {
                "historical_holds": {},
                "pins": {},
                "matched": {},
            },
        )
    assert proposal == scoped.read()
    snapshot = {
        "AvailableFunds": proposal.available_funds,
        "TotalCashValue": proposal.total_cash_value,
    }
    proposal.check_snapshot(snapshot, 0, 0)
    with pytest.raises(ValueError, match="pilot_native_funds_changed"):
        proposal.check_snapshot(snapshot | {"TotalCashValue": Decimal(1110)}, 0, 0)


@pytest.mark.parametrize("role", ("positions", "activity"))
@pytest.mark.parametrize("when", (NOW, NOW - timedelta(seconds=5)))
def test_actual_export_save_must_be_inside_window(scoped, role, when):
    scoped.m["sources"][role]["saved_at"] = when.isoformat()
    with pytest.raises(ValueError, match="pilot_native_save_outside_window"):
        scoped.read()


@pytest.mark.parametrize("which", ("orders", "cash"))
@pytest.mark.parametrize(
    "changes",
    (
        {"started_at": NOW - timedelta(seconds=5)},
        {"completed_ns": CLOCK},
        {"started_ns": CLOCK - 1_000_000_001, "completed_ns": CLOCK - 1_000_000_000},
    ),
)
def test_wires_use_same_wall_and_monotonic_window(scoped, which, changes):
    setattr(scoped, which, replace(getattr(scoped, which), **changes))
    with pytest.raises(ValueError, match="pilot_capture_outside_clock_window"):
        scoped.read()


@pytest.mark.parametrize(
    "fault",
    (
        "file_replaced",
        "mtime_changed",
        "missing_original",
        "manual_grade",
        "unknown_channel",
        "competing_writer",
        "owner_file_claim",
        "login_as_account",
        "wrong_role",
        "alias_role",
        "wrong_day",
        "activity_after_save",
        "window_status",
        "listed_position",
        "nonflat_orders",
        "no_sdk",
        "legacy_cleanup",
        "other_source",
        "other_deployment",
        "cash_file_replaced_during_replay",
        "old_packet",
        "unexpected_policy",
        "legacy_view_in_scoped_receipt",
        "no_api_binding",
    ),
)
def test_inconsistent_or_incomplete_sources_refuse(scoped, monkeypatch, fault):
    m = scoped.m
    args = {}
    if fault == "file_replaced":
        write(scoped.packet / "owner.txt", b"altered")
    elif fault == "mtime_changed":
        m["sources"]["positions"]["saved_at"] = (NOW - timedelta(seconds=3)).isoformat()
    elif fault == "missing_original":
        m["originals"].pop("positions.csv")
    elif fault == "manual_grade":
        m["account_wide"]["grade"] = "VERIFIED"
    elif fault == "unknown_channel":
        m["owner"]["inventory"].pop()
    elif fault == "competing_writer":
        row = next(r for r in m["owner"]["inventory"] if r["channel"] == "SCHEDULED")
        row["writer_state"] = "EXCLUSIVE_OWNER"
    elif fault == "owner_file_claim":
        m["owner"]["attestation"] = "OWNER_REVIEWED"
    elif fault == "login_as_account":
        m["login"] = m["account"]
    elif fault == "wrong_role":
        m["sources"]["orders"]["original"] = "owner.txt"
    elif fault == "alias_role":
        data = (scoped.packet / "owner.txt").read_bytes()
        write(scoped.packet / "config.txt", data)
        m["originals"]["config.txt"] = pe._sha(data)
    elif fault == "wrong_day":
        m["sources"]["activity"]["selected_day"] = "2026-11-30"
    elif fault in {"window_status", "activity_after_save"}:
        seconds = 3 if fault == "window_status" else 0
        stamp = (NOW - timedelta(seconds=seconds)).strftime("%Y%m%d-%H:%M:%S")
        scoped.page = record(TransactTime=stamp, SendingTime=stamp)
    elif fault == "listed_position":
        data = FIRST + LONG + CASH
        write(scoped.packet / "positions.csv", data)
        m["originals"]["positions.csv"] = pe._sha(data)
    elif fault == "nonflat_orders":
        scoped.orders = replace(scoped.orders, working_count=1)
    elif fault == "no_sdk":
        args["sdk"] = None
    elif fault == "legacy_cleanup":
        scoped.cash = replace(scoped.cash, cleanup_detail_available=False)
    elif fault == "other_source":
        scoped.cash = replace(scoped.cash, source_sha256="e" * 64)
    elif fault == "other_deployment":
        scoped.cash = replace(scoped.cash, deployment_sha256=BINDING["deployment_sha256"])
    elif fault == "cash_file_replaced_during_replay":
        scoped.cash = replace(scoped.cash, approval_sha256="f" * 64)
    elif fault == "old_packet":
        monkeypatch.setattr(pe, "_clock", lambda: (NOW + timedelta(days=1), CLOCK))
    elif fault == "unexpected_policy":
        m["policy"] = "future/unregistered"
    elif fault == "legacy_view_in_scoped_receipt":
        m["working_views"] = []
    elif fault == "no_api_binding":
        row = next(r for r in m["owner"]["inventory"] if r["channel"] == "API")
        row["client_id"] += 1
    with pytest.raises(ValueError):
        scoped.read(**args)


def test_operational_reader_keeps_all_holds_in_funding(scoped, monkeypatch):
    monkeypatch.setattr(
        op,
        "_pilot_binding",
        lambda *a: {k: BINDING[k] for k in ("history_sha256", "register_sha256")},
    )
    scoped.read()
    history = {
        "account": BINDING["account"],
        "client_id": BINDING["client_id"],
        "opening_cash_holds": Decimal("600.00"),
    }
    with pytest.raises(ValueError, match="pilot_reviewed_cash_insufficient"):
        op._read_cutoff(
            scoped.packet,
            scoped.packet.parent,
            history,
            BINDING["deployment_sha256"],
            BINDING["source_sha256"],
            sdk=scoped,
        )


@pytest.mark.parametrize(
    ("fault", "reason"),
    [
        (None, None),
        ("digest", "pilot_baseline_digest"),
        ("declared_day", "pilot_baseline_report_day"),
        ("wrong_boot", "pilot_baseline_clock"),
        ("clock_skew", "pilot_baseline_clock"),
        ("baseline_mtime", "pilot_baseline_save_time_changed"),
        ("late_manifest", "pilot_baseline_outside_window"),
        ("reuse_after_first", "pilot_baseline_outside_window"),
        ("old_save", "pilot_baseline_outside_window"),
        ("stale_generation", "activity_baseline_generation_order"),
        ("aliased_role", "pilot_baseline_original_roles"),
    ],
)
def test_paired_packet_binds_owner_scope_and_pre_first_clock(scoped, monkeypatch, fault, reason):
    m = scoped.m
    m["policy"] = pe.POLICY_PAIRED_OWNER
    first = datetime.fromisoformat(m["times"]["first"]["utc"])
    saved = first - timedelta(seconds=2)
    if fault == "old_save":
        saved -= timedelta(minutes=16)
    observed = first - timedelta(seconds=1)
    activity = m["sources"]["activity"]
    old_bytes = b"SYNTHETIC baseline"
    date_text = activity["selected_day"]
    manifest = {
        "selected_day": date_text if fault != "declared_day" else "2026-11-30",
        "baseline_sha256": pe._sha(old_bytes) if fault != "digest" else "a" * 64,
        "observed": {
            "boot_id": "wrong boot" if fault == "wrong_boot" else m["times"]["first"]["boot_id"],
            "utc": observed.isoformat(),
            "monotonic_ns": m["times"]["first"]["monotonic_ns"]
            - (10 if fault == "clock_skew" else 1) * 10**9,
        },
    }
    activity.update(
        baseline_original="positions.csv" if fault == "aliased_role" else "activity-before.pdf",
        baseline_manifest="activity-baseline.json",
        baseline_saved_at=(saved if fault != "baseline_mtime" else first).isoformat(),
    )
    for name, data, when in (
        (
            "activity-before.pdf",
            old_bytes,
            saved if fault != "reuse_after_first" else first + timedelta(seconds=1),
        ),
        (
            "activity-baseline.json",
            json.dumps(manifest).encode(),
            observed if fault != "late_manifest" else first,
        ),
    ):
        if name == "activity-before.pdf" and fault == "reuse_after_first":
            activity["baseline_saved_at"] = when.isoformat()
        path = scoped.packet / name
        write(path, data)
        os.utime(path, (when.timestamp(), when.timestamp()))
        m["originals"][name] = pe._sha(data)

    if fault == "stale_generation":
        old = (first - timedelta(minutes=17)).strftime("%Y%m%d-%H:%M:%S")
        scoped.page = record(SendingTime=old, TransactTime=old)

    def extract(raw):
        assert raw in (old_bytes, b"SYNTHETIC extracted page")
        created = saved if raw == old_bytes else first + timedelta(seconds=1)
        if fault == "stale_generation" and raw == old_bytes:
            created -= timedelta(minutes=16)
        return [scoped.page], created

    monkeypatch.setattr(activity_reader, "_extract_pdf", extract)
    if reason is not None:
        with pytest.raises(ValueError, match=reason):
            scoped.read()
        return
    evidence = scoped.read()
    summary = json.loads(evidence.review_text)["scoped_observations"]
    assert summary["baseline_pdf_generated_at"] == saved.isoformat()
    assert summary["activity_pdf_generated_at"] == (first + timedelta(seconds=1)).isoformat()
    assert summary["visible_window_messages"] == 0
    assert summary["broker_certified_activity_through"] is None
    assert evidence.grade == "UNVERIFIED"
    assert op._cutoff_review(evidence)["residual_disposition"] == op.SCOPED_RESIDUAL
    assert "baseline" in op._custody(op._pilot_terms(evidence))[-1]


def test_v3_shaped_packet_cannot_admit_or_replace_paired_scope(scoped, monkeypatch):
    # This is also the shape left after stripping both baseline roles from v4,
    # removing their files/pins/metadata, and retagging it as v3.
    legacy = scoped.read()
    assert legacy.policy == pe.POLICY_SCOPED_OWNER
    assert legacy.grade == "UNVERIFIED"
    assert op._pilot_terms(legacy) != op._pilot_terms(
        replace(legacy, policy=pe.POLICY_PAIRED_OWNER)
    )
    monkeypatch.setattr(
        op,
        "_pilot_binding",
        lambda *_: {k: BINDING[k] for k in ("history_sha256", "register_sha256")},
    )
    history = {
        "account": BINDING["account"],
        "client_id": BINDING["client_id"],
        "opening_cash_holds": Decimal("0"),
    }
    with pytest.raises(ValueError, match="pilot_paired_activity_required"):
        op._read_cutoff(
            scoped.packet,
            scoped.packet.parent,
            history,
            BINDING["deployment_sha256"],
            BINDING["source_sha256"],
            sdk=scoped,
        )
