"""Offline inspection publishing, using synthetic fixtures with mocked vendor semantics."""

import json
from pathlib import Path

import pandas as pd
import pytest

from alphaforge.backtesting.compatibility import inspect_snapshots, write_compatibility_report
from alphaforge.data.storage import DatasetStore, sha256
from alphaforge.data.validation import expected_sessions, validate_daily


def snapshot(root: Path) -> Path:
    # Deliberately synthetic values, labelled yfinance solely to exercise its rejection gate.
    start, end = "2024-06-06", "2024-06-13"
    frame = pd.DataFrame(
        {
            "date": expected_sessions(start, end),
            "symbol": "NVDA",
            **{column: 10.0 for column in ("open", "high", "low", "close", "adj_close")},
            "volume": 1000,
            "dividends": 0.0,
            "stock_splits": 0.0,
            "capital_gains": 0.0,
        }
    )
    store = DatasetStore(root)
    source = store.capture(
        frame,
        symbol="NVDA",
        start=start,
        end=end,
        provider="yfinance",
        parameters={"synthetic_test_only": True},
    )
    manifest = store.publish(
        frame,
        source=source,
        start=start,
        end=end,
        validation=validate_daily(frame, "NVDA", start, end),
        sources=[source],
        mode="full",
    )
    return root / manifest["processed_path"]


def test_compatibility_report_refuses_execution_preserves_inputs_and_prior_reports(tmp_path):
    root, output = tmp_path / "data", tmp_path / "reports"
    snapshot(root)
    original = {str(p): sha256(p) for p in root.rglob("*") if p.is_file()}
    first = write_compatibility_report(root, output)
    before = {p.name: p.read_bytes() for p in first.parent.iterdir()}
    second = write_compatibility_report(root, output)
    assert first != second
    assert {p.name: p.read_bytes() for p in first.parent.iterdir()} == before
    assert {str(p): sha256(p) for p in root.rglob("*") if p.is_file()} == original
    data = json.loads(first.read_text())
    attempt = data["real_market_attempts"][0]
    assert attempt["status"] == "blocked" and attempt["performance"] is None
    assert attempt["strategy_callbacks"] == attempt["fills"] == 0
    assert data["real_execution_ready"] is False
    assert sum("unavailable_reason" in d for d in data["datasets"]) == 4
    manifest = json.loads((first.parent / "COMPLETE.json").read_text())
    for name, digest in manifest["artifacts_sha256"].items():
        assert sha256(first.parent / name) == digest


def test_source_revision_aborts_compatibility_publication(tmp_path):
    root, output = tmp_path / "data", tmp_path / "reports"
    path = snapshot(root)
    path.write_bytes(b"synthetic corruption")
    with pytest.raises(ValueError, match="checksum mismatch"):
        write_compatibility_report(root, output)
    assert not output.exists()


def test_missing_snapshots_are_unavailable_not_fabricated(tmp_path):
    result = inspect_snapshots(tmp_path)
    assert len(result["datasets"]) == 5
    assert all("unavailable_reason" in item for item in result["datasets"])
    assert not result["real_market_attempts"]
