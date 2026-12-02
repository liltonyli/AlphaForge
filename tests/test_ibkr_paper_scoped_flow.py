"""Rehearse private scoped assembly using both real producer paths against synthetic peers."""

import hashlib
import json
import os
import runpy
import stat
import subprocess
import sys
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from time import sleep
from zoneinfo import ZoneInfo

import pytest
from test_ibkr_active_order_observer import account, frame
from test_ibkr_active_order_observer import rig as rig
from test_ibkr_cash_readonly_wire import ACCOUNT
from test_ibkr_cash_readonly_wire import run as run
from test_ibkr_cash_readonly_wire import sdk as sdk
from test_ibkr_paper_cutoff_activity import record, synthetic_pdf
from test_ibkr_paper_cutoff_orders import capture
from test_ibkr_paper_cutoff_positions import FLAT

from alphaforge.ibkr import active_order_observer, paper_operational
from alphaforge.ibkr.live_quote_probe import digest
from alphaforge.ibkr.paper_buy_workflow import default_sdk_source
from alphaforge.ibkr.paper_pilot_evidence import clock_checkpoint

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/ibkr_paper_pilot_review.py"


def private(path, data):
    path.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())
    path.chmod(0o600)


def export_activity_baseline(session):
    """Generate a synthetic native print containing a previous-day status."""
    printed = datetime.now(UTC)
    selected_day = printed.astimezone(ZoneInfo("America/Los_Angeles")).date()
    previous_day = (printed - timedelta(days=1)).strftime("%Y%m%d-%H:%M:%S")
    lines = record(SendingTime=previous_day, TransactTime=previous_day).splitlines()
    private(session / "activity-before.pdf", synthetic_pdf(lines, created_at=printed))
    return selected_day.isoformat(), lines


def export_activity_after_first(session, first, lines):
    # PDF timestamps have whole-second precision. Cross the first boundary for a distinct print.
    earliest_print = datetime.fromisoformat(first["utc"]).replace(microsecond=0) + timedelta(
        seconds=1
    )
    delay = (earliest_print - datetime.now(UTC)).total_seconds()
    if delay > 0:
        sleep(delay)
    private(session / "activity.pdf", synthetic_pdf(lines, created_at=datetime.now(UTC)))


def test_assemble_and_check_scoped_packet_through_offline_entry(
    tmp_path, run, rig, sdk, monkeypatch
):
    base = tmp_path / "AlphaForge"
    work = tmp_path / "prep"
    session = work / "prospective"
    t0 = tmp_path / "AlphaForgePaperT0Sources"
    for path in (base, work, session, t0):
        path.mkdir(mode=0o700)
    source = "a" * 64
    config = work / "config.txt"
    owner = work / "owner-attestation.txt"
    private(config, b"Synthetic local review")
    private(owner, b"Synthetic previously completed inventory")
    pins = work / "pins.json"
    private(pins, dict.fromkeys(paper_operational.HistoryPins.__annotations__, "8" * 64))
    history = {
        "account": ACCOUNT,
        "client_id": 71,
        "opening_cash_holds": Decimal("120.32"),
        "historical_holds": {"buy_cash": Decimal("120.32")},
    }
    draft = json.loads((ROOT / "docs/ibkr_paper_pilot_receipt.template.json").read_bytes())
    draft.update(
        account=ACCOUNT,
        login="synthetic-owner",
        client_id=71,
        pilot_id="c" * 32,
        history_sha256=paper_operational.digest(history),
        source_sha256="0" * 64,
        deployment_sha256="1" * 64,
        register_sha256="2" * 64,
        limit="40.00",
        fee_budget="1.00",
        ceiling="41.00",
        account_wide={"grade": "UNVERIFIED"},
    )
    for item in draft["owner"]["inventory"]:
        item.update(
            issuer=item["channel"] + "-test",
            user=draft["login"],
            client_id=71 if item["channel"] == "API" else None,
            writer_state="NO_CONFIGURED_ISSUER"
            if item["channel"] == "SCHEDULED"
            else "EXCLUSIVE_OWNER",
        )
    old_first = datetime.now(UTC) - timedelta(days=1)
    draft["times"]["first"]["utc"] = old_first.isoformat()
    draft["times"]["expires_at"] = (old_first + timedelta(minutes=8)).isoformat()
    private(work / "receipt.edit.json", draft)

    checks = []

    @contextmanager
    def history_view(root, actual_sdk, actual_pins):
        assert root == base and actual_sdk is sdk
        yield history, lambda: checks.append(True)

    monkeypatch.setattr(paper_operational, "_base", lambda: base)
    monkeypatch.setattr(paper_operational, "_history", history_view)
    monkeypatch.setattr(paper_operational, "_deployment", lambda source: "b" * 64)
    selected_day, lines = export_activity_baseline(session)
    subprocess.run(
        [
            sys.executable,
            "-BI",
            str(TOOL),
            "--activity-baseline",
            str(session),
            "--selected-day",
            selected_day,
        ],
        check=True,
    )
    assert set(p.name for p in session.iterdir()) == {
        "activity-before.pdf",
        "activity-baseline.json",
    }
    first = clock_checkpoint()
    private(session / "first.json", first)
    cash_deployment = digest(
        dict(
            root=str(ROOT),
            source=source,
            interpreter=str(Path(sys.executable).resolve()),
            sdk_source=str(default_sdk_source().resolve()),
        )
    )
    result, *_ = run("complete", deployment_sha256=cash_deployment)
    assert result["status"] == "DIAGNOSTIC_READY"
    (tmp_path / "0").rename(base / "CashReadOnlyV1")
    rig.scope = active_order_observer.ObserverScope(ACCOUNT, 19)
    rig.boot = frame(209, "NextValidId", orderId=41) + account(ACCOUNT)
    private(t0 / "prospective.json", capture(rig))
    export_activity_after_first(session, first, lines)
    private(session / "positions.csv", FLAT)
    private(session / "last.json", clock_checkpoint())

    prepare = runpy.run_path(str(TOOL))["prepare_bindings"]
    scratch = prepare(sdk, pins, source, order_capture="prospective.json")
    projection = json.loads((work / scratch / "result.json").read_bytes())["order_observation"]
    assert projection["working_count"] == 0 and projection["account_wide"] == "UNVERIFIED"
    assert projection["use"] == "OFFLINE_OBSERVATION_ONLY"
    assert (
        prepare(sdk, pins, source, prepare_scoped=session, config_original=config) == "UNVERIFIED"
    )
    packet = session / "packet"
    sealed = json.loads((packet / "receipt.json").read_bytes())
    assert datetime.fromisoformat(sealed["times"]["expires_at"]) - datetime.fromisoformat(
        first["utc"]
    ) == timedelta(minutes=8)
    assert sealed["pilot_id"] == draft["pilot_id"]
    assert sealed["history_sha256"] == draft["history_sha256"]
    assert sealed["owner"].keys() == {"inventory", "original"}
    assert sealed["account_wide"] == {"grade": "UNVERIFIED"}
    assert (packet / "positions.csv").read_bytes() == FLAT
    assert prepare(sdk, pins, source, check_packet=packet) == "UNVERIFIED"
    assert checks and set(base.iterdir()) == {base / "CashReadOnlyV1"}
    assert stat.S_IMODE(packet.stat().st_mode) == 0o700
    for name, expected in sealed["originals"].items():
        original = packet / name
        assert stat.S_IMODE(original.stat().st_mode) == 0o600
        assert hashlib.sha256(original.read_bytes()).hexdigest() == expected
    for name in ("activity-before.pdf", "activity.pdf", "positions.csv"):
        assert (packet / name).stat().st_mtime_ns == (session / name).stat().st_mtime_ns
    with pytest.raises(FileExistsError):
        prepare(sdk, pins, source, prepare_scoped=session, config_original=config)
    draft["history_sha256"] = "8" * 64
    private(work / "receipt.edit.json", draft)
    with pytest.raises(ValueError, match="scoped_review_binding"):
        prepare(sdk, pins, source, prepare_scoped=session, config_original=config)
    draft.update(history_sha256=sealed["history_sha256"], times=sealed["times"])
    private(work / "receipt.edit.json", draft)
    with pytest.raises(ValueError, match="scoped_prior_cutoff"):
        prepare(sdk, pins, source, prepare_scoped=session, config_original=config)
    (packet / "positions.csv").chmod(0o600)
    (packet / "positions.csv").write_bytes(FLAT + b" ")
    with pytest.raises(ValueError, match="pilot_original_changed"):
        prepare(sdk, pins, source, check_packet=packet)


@pytest.mark.parametrize("count", [0, 1, 2])
def test_cash_discovery_refuses_ambiguous_or_missing_attempt(tmp_path, count):
    root = tmp_path.resolve()
    cash = root / "CashReadOnlyV1"
    cash.mkdir(mode=0o700)
    now = datetime.now(UTC)
    for name, delta in [("first.json", -5), ("last.json", 5)]:
        private(root / name, {"utc": (now + timedelta(seconds=delta)).isoformat()})
    old = cash / ("e" * 32)
    old.mkdir()
    os.utime(old, (0, 0))
    (cash / "AccountUpdatesV1").mkdir()
    (cash / ("f" * 32)).symlink_to(old, target_is_directory=True)
    for i in range(count):
        (cash / (str(i) * 32)).mkdir()
    find = runpy.run_path(str(TOOL))["_capture_in_window"]
    if count == 1:
        assert find(cash, root) == "0" * 32
    else:
        with pytest.raises(ValueError, match="expected_one_cash"):
            find(cash, root)
