"""Synthetic publication compatibility and tampering rejection."""

import json
import os
from datetime import UTC, datetime, timedelta

import pandas as pd
import pytest

from alphaforge.backtesting.models import DataSource, PriceBasis
from alphaforge.data.validation import expected_sessions
from alphaforge.strategies.mean_reversion import RSIMeanReversion
from alphaforge.strategies.research import (
    ResearchSpec,
    ResearchWindow,
    run_synthetic_research,
    write_research_report,
)
from dashboard.backend import research
from dashboard.backend.safeio import Rejected, sha
from dashboard.backend.server import Config
from dashboard.backend.server import research as api_research


@pytest.fixture
def publication(tmp_path):
    # Explicitly synthetic observations. This is not an acquisition or a broker adapter.
    values = [10.0, 9.0, 8.0, 9.0, 10.0, 12.0]
    dates = expected_sessions("2024-07-02", "2024-07-23")[: len(values)]
    data = pd.DataFrame(
        {
            "date": dates,
            "symbol": "SPY",
            "open": values,
            "close": values,
            "adj_close": values,
            "high": [v + 1 for v in values],
            "low": [v / 2 for v in values],
            "volume": [10000] * len(values),
            "dividends": 0.0,
            "stock_splits": 0.0,
            "capital_gains": 0.0,
        }
    )
    result = run_synthetic_research(
        {"SPY": data},
        DataSource("synthetic", "dashboard-fixture-v1", PriceBasis.RAW, True),
        ResearchWindow(
            dates[0].date().isoformat(), (dates[-1].date() + timedelta(days=1)).isoformat()
        ),
        ResearchSpec(RSIMeanReversion(2)),
    )
    return write_research_report(result, tmp_path).parent


def test_existing_producer_is_consumed(publication):
    result = research.read_run(publication, datetime.now(UTC))
    assert result["illustrative"] is True
    assert result["verification"] == "COMPLETE_INVENTORY_SHA256"
    assert result["freshness"] == "STALE"
    assert "provenance" not in result
    assert api_research(Config(research_runs=(publication,)))["availability"] == "AVAILABLE"


@pytest.mark.parametrize(
    "mutation",
    [
        "hash",
        "inventory",
        "traversal",
        "pending",
        "failed",
        "missing",
        "extra",
        "nested",
        "symlink",
        "oversized",
        "future",
        "label",
        "metric",
    ],
)
def test_invalid_publication(publication, mutation):
    marker = publication / "COMPLETE.json"
    manifest = json.loads(marker.read_text())
    if mutation == "hash":
        (publication / "signals.json").write_text("[]")
    elif mutation == "inventory":
        manifest["expected_artifacts"].append("missing.json")
    elif mutation == "traversal":
        manifest["expected_artifacts"].append("../private.json")
    elif mutation in {"pending", "failed"}:
        marker.rename(publication / f"{mutation.upper()}.json")
    elif mutation == "missing":
        marker.unlink()
    elif mutation == "extra":
        (publication / "extra.json").write_text("{}")
    elif mutation == "nested":
        (publication / "unexpected").mkdir()
    elif mutation == "symlink":
        (publication / "signals.json").unlink()
        (publication / "signals.json").symlink_to("/synthetic/prohibited")
    elif mutation == "oversized":
        (publication / "signals.json").write_bytes(b"x" * 2_097_153)
    elif mutation == "future":
        manifest["report_generated_at_utc"] = "2099-01-01T00:00:00Z"
    elif mutation in {"label", "metric"}:
        path = publication / "research.json"
        value = json.loads(path.read_text())
        if mutation == "label":
            value["label"] = "Real account profits"
        else:
            value["metrics"]["total_return"]["value"] = 123
        path.write_text(json.dumps(value))
        manifest["artifacts_sha256"]["research.json"] = sha(path.read_bytes())
    if marker.exists():
        marker.write_text(json.dumps(manifest))
    with pytest.raises((Rejected, OSError)):
        research.read_run(publication, datetime.now(UTC))
    response = api_research(Config(research_runs=(publication,)))
    assert response["availability"] == "ERROR" and response["runs"] == []


def test_multifile_mutation(publication, monkeypatch):
    original = research.collect
    calls = 0

    def collect(fd, prefix=""):
        nonlocal calls
        result = original(fd, prefix)
        if not prefix:
            calls += 1
            if calls == 1:
                (publication / "signals.json").write_text("[]")
        return result

    monkeypatch.setattr(research, "collect", collect)
    with pytest.raises(Rejected):
        research.read_run(publication, datetime.now(UTC))


def test_directory_swap(publication, monkeypatch):
    original = research.collect
    swapped = False

    def collect(fd, prefix=""):
        nonlocal swapped
        result = original(fd, prefix)
        if not prefix and not swapped:
            swapped = True
            moved = publication.with_name("moved")
            os.rename(publication, moved)
            publication.symlink_to(moved, target_is_directory=True)
        return result

    monkeypatch.setattr(research, "collect", collect)
    with pytest.raises((Rejected, OSError)):
        research.read_run(publication, datetime.now(UTC))
