"""Read-only reviewer preparation has no implicit custody entry or write there."""

import json
import runpy
from pathlib import Path

import pytest
from test_ibkr_paper_pilot_evidence import BINDING
from test_ibkr_paper_pilot_evidence import pilot_packet as pilot_packet

from alphaforge.ibkr import paper_operational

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
