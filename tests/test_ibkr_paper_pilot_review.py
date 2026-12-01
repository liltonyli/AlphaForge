"""Read-only reviewer preparation has no implicit custody entry or write there."""

import json
import runpy
from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from test_ibkr_paper_pilot_evidence import BINDING
from test_ibkr_paper_pilot_evidence import pilot_packet as pilot_packet

from alphaforge.ibkr import paper_operational
from alphaforge.ibkr.paper_cutoff_account import CutoffCash

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "ibkr_paper_pilot_review.py"
TEMPLATE = SCRIPT.parents[1] / "docs" / "ibkr_paper_pilot_receipt.template.json"


def test_template_matches_limited_packet_without_a_preapproved_finding(pilot_packet):
    packet = pilot_packet(**BINDING)
    receipt = json.loads((packet / "receipt.json").read_bytes())
    draft = json.loads(TEMPLATE.read_bytes())
    assert draft.keys() == receipt.keys()
    for section in ("times", "owner", "snapshot", "activity", "account_wide"):
        assert draft[section].keys() == receipt[section].keys()
    assert draft["working_views"][0].keys() == receipt["working_views"][0].keys()
    assert draft["owner"]["inventory"][0].keys() == receipt["owner"]["inventory"][0].keys()
    assert {"review", "reviewer_key_sha256", "approval"}.isdisjoint(draft)
    assert "coverage_disposition" not in draft["owner"]
    assert draft["account_wide"] == {"grade": None}


def test_review_helper_without_arguments_opens_no_custody(monkeypatch, capsys):
    monkeypatch.setattr(paper_operational, "_base", lambda: pytest.fail("unexpected custody read"))
    commands = runpy.run_path(str(SCRIPT))
    assert commands["main"]([]) == 0
    assert "--observation-clock" in capsys.readouterr().out
    with pytest.raises(SystemExit) as error:
        commands["main"](["--review-bindings", "pins.json"])
    assert error.value.code == 2


@pytest.mark.parametrize("folder", ["AlphaForge", "AlphaForgePaperV11Custody"])
def test_review_scratch_cannot_be_inside_custody(tmp_path, monkeypatch, folder):
    base = tmp_path / "AlphaForge"
    parent = tmp_path / folder / "private"
    parent.mkdir(parents=True, mode=0o700)
    monkeypatch.setattr(paper_operational, "_base", lambda: base)
    monkeypatch.setattr(paper_operational, "_deployment", lambda source: "d" * 64)
    commands = runpy.run_path(str(SCRIPT))
    with pytest.raises(ValueError, match="workspace_must_be_outside_custody"):
        commands["prepare_bindings"](None, parent / "missing.json", "a" * 64)
    assert list(parent.iterdir()) == []


@pytest.mark.parametrize(
    "args",
    [
        ["--cash-capture", "b" * 32],
        [
            "--review-bindings",
            "pins",
            "--approved-source-sha256",
            "a" * 64,
            "--cash-capture",
            "../",
        ],
        [
            "--review-bindings",
            "pins",
            "--approved-source-sha256",
            "a" * 64,
            "--cash-capture",
            "b" * 32,
            "--check-packet",
            "packet",
        ],
    ],
)
def test_invalid_cash_options_stop_before_access(args, monkeypatch):
    monkeypatch.setattr(paper_operational, "_base", lambda: pytest.fail("unexpected custody read"))
    with pytest.raises(SystemExit) as rejected:
        runpy.run_path(str(SCRIPT))["main"](args)
    assert rejected.value.code == 2


def test_cash_projection_uses_historical_account_and_writes_only_private_scratch(
    tmp_path, monkeypatch
):
    from alphaforge.ibkr import paper_cutoff_account

    root = tmp_path / "custody"
    root.mkdir(mode=0o700)
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    pins = private / "pins.json"
    pins.write_text(
        json.dumps(dict.fromkeys(paper_operational.HistoryPins.__annotations__, "b" * 64))
    )
    pins.chmod(0o600)
    history = {"account": "DU123", "client_id": 18, "historical_holds": {"fee": 1}}
    checked = []

    @contextmanager
    def history_view(base, sdk, pins):
        assert base == root
        yield history, lambda: checked.append(True)

    capture_id = "b" * 32
    timestamp = datetime(2026, 1, 1, tzinfo=UTC)
    sdk = object()

    def replay(bindings, directory, *, account):
        assert bindings is sdk and account == history["account"]
        assert directory == root / "CashReadOnlyV1" / capture_id
        return CutoffCash(
            account=account,
            client_id=101,
            session="c" * 32,
            generation=1,
            available_funds=Decimal("101.87"),
            total_cash_value=Decimal("99.40"),
            started_at=timestamp,
            completed_at=timestamp,
            started_ns=7,
            completed_ns=7,
            raw_sha256="1" * 64,
            result_sha256="2" * 64,
            source_sha256="3" * 64,
            deployment_sha256="4" * 64,
            scope_sha256="5" * 64,
            intent_sha256="6" * 64,
            approval_sha256="7" * 64,
            cleanup_detail_available=False,
        )

    monkeypatch.setattr(paper_operational, "_base", lambda: root)
    monkeypatch.setattr(paper_operational, "_deployment", lambda source: "d" * 64)
    monkeypatch.setattr(paper_operational, "_history", history_view)
    monkeypatch.setattr(paper_cutoff_account, "read_cutoff_cash", replay)
    prepare = runpy.run_path(str(SCRIPT))["prepare_bindings"]
    scratch_id = prepare(sdk, pins, "a" * 64, cash_capture=capture_id)
    result_path = private / scratch_id / "result.json"
    result = json.loads(result_path.read_bytes())
    cash = result["cash_observation"]
    assert checked and list(root.iterdir()) == []
    assert result["account"] == cash["account"] == history["account"]
    assert (cash["available_funds"], cash["total_cash_value"]) == ("101.87", "99.40")
    assert cash["source_capture"] == capture_id and cash["completed_at"] == timestamp.isoformat()
    assert cash["raw_sha256"] == "1" * 64 and cash["result_sha256"] == "2" * 64
    assert cash["capture_source_sha256"] == "3" * 64 and result["source_sha256"] == "a" * 64
    assert cash["capture_deployment_sha256"] == "4" * 64
    assert cash["use"] == "OFFLINE_OBSERVATION_ONLY"
    assert not (result_path.parent / "receipt.json").exists()
