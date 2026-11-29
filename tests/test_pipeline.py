"""Offline integration tests; all provider observations in this file are synthetic."""

import json
import logging
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from alphaforge import cli
from alphaforge.config import Config
from alphaforge.data.pipeline import ingest, ingest_symbol, load_validated
from alphaforge.data.reporting import quality_report
from alphaforge.data.storage import DatasetStore, sha256
from alphaforge.data.validation import DataValidationError, expected_sessions


def synthetic_history(start, end):
    sessions = expected_sessions(start, end)
    prices = 100 + (sessions - pd.Timestamp("2024-01-01")).days.to_numpy() / 10
    return pd.DataFrame(
        {
            "Open": prices,
            "High": prices + 2,
            "Low": prices - 2,
            "Close": prices + 1,
            "Adj Close": prices - 5,
            "Volume": np.full(len(prices), 1000),
            "Dividends": np.zeros(len(prices)),
            "Stock Splits": np.zeros(len(prices)),
        },
        index=sessions.tz_localize("America/New_York"),
    )


class SyntheticProvider:
    name = "yfinance"
    parameters = {"synthetic_fixture": True}

    def __init__(self):
        self.calls = []
        self.transform = lambda symbol, frame: frame

    def fetch(self, symbol, start, end):
        self.calls.append((symbol, start, end))
        return self.transform(symbol, synthetic_history(start, end))


@pytest.fixture
def config(tmp_path):
    return Config(
        ("SPY",), "2024-01-01", "2024-02-01", tmp_path / "data", tmp_path / "reports" / "chart.png"
    )


@pytest.fixture
def provider():
    return SyntheticProvider()


def test_full_ingestion_preserves_source_and_provenance(config, provider):
    result = ingest_symbol(config, "SPY", provider)
    frame, manifest = DatasetStore(config.root).load("SPY")
    source = manifest["sources"][0]
    assert result["status"] == "downloaded"
    assert manifest["mode"] == "full"
    assert manifest["start"] == config.start
    assert manifest["end_exclusive"] == config.end
    assert manifest["adjustments"]["point_in_time"] is False
    assert manifest["calendar"] == "XNYS"
    assert source["provider"] == "yfinance"
    assert source["request_parameters"] == {"synthetic_fixture": True}
    assert pd.Timestamp(source["downloaded_at_utc"]).tzinfo is not None
    assert source["software"]["python"]
    assert source["software"]["yfinance"]
    assert source["raw_sha256"] == sha256(config.root / source["raw_path"])
    assert manifest["processed_sha256"] == sha256(config.root / manifest["processed_path"])
    assert_frame_equal(
        pd.read_parquet(config.root / source["raw_path"]),
        synthetic_history(config.start, config.end),
        check_freq=False,
    )
    assert len(frame) == len(synthetic_history(config.start, config.end))
    assert "raw" in source["raw_path"] and "processed" in manifest["processed_path"]


def test_exact_range_cache_and_offline_validation_make_no_requests(config, provider):
    first = ingest_symbol(config, "SPY", provider)
    second = ingest_symbol(config, "SPY", provider)
    frames, summaries = load_validated(config)
    assert len(provider.calls) == 1
    assert second["status"] == "cached"
    assert first["dataset_id"] == second["dataset_id"] == summaries["SPY"]["dataset_id"]
    assert len(frames["SPY"]) == summaries["SPY"]["expected_sessions"]


@pytest.mark.parametrize("corrupt_source", [False, True])
def test_corrupted_processed_or_raw_files_are_detected(config, provider, corrupt_source):
    ingest_symbol(config, "SPY", provider)
    _, manifest = DatasetStore(config.root).load("SPY")
    relative = manifest["sources"][0]["raw_path"] if corrupt_source else manifest["processed_path"]
    with (config.root / relative).open("ab") as stream:
        stream.write(b"synthetic corruption")
    with pytest.raises(ValueError, match="checksum mismatch"):
        load_validated(config)


def test_invalid_new_source_is_saved_without_replacing_valid_dataset(config, provider):
    ingest_symbol(config, "SPY", provider)
    pointer = config.root / "processed" / "SPY" / "latest.json"
    previous_pointer = pointer.read_bytes()
    provider.transform = lambda symbol, frame: frame.assign(High=0.0)
    with pytest.raises(DataValidationError):
        ingest_symbol(config, "SPY", provider, refresh=True)
    assert pointer.read_bytes() == previous_pointer
    assert len(list((config.root / "raw" / "SPY").glob("*.parquet"))) == 2
    failures = list((config.root / "raw" / "SPY").glob("*.validation.json"))
    assert len(failures) == 1
    assert json.loads(failures[0].read_text())["accepted"] is False
    assert len(list((config.root / "processed" / "SPY").glob("*.parquet"))) == 1


def test_incremental_extension_merges_consistent_overlap_and_keeps_lineage(config, provider):
    ingest_symbol(config, "SPY", provider)
    extended = replace(config, end="2024-02-08")
    result = ingest_symbol(extended, "SPY", provider, incremental=True)
    frame, manifest = DatasetStore(config.root).load("SPY")
    assert provider.calls == [
        ("SPY", "2024-01-01", "2024-02-01"),
        ("SPY", "2024-01-18", "2024-02-08"),
    ]
    assert result["status"] == manifest["mode"] == "incremental"
    assert len(manifest["sources"]) == 2
    assert frame["date"].is_unique
    assert len(frame) == len(expected_sessions(extended.start, extended.end))
    load_validated(extended)


@pytest.mark.parametrize("reason", ["price_revision", "dividend", "split"])
def test_revision_or_new_corporate_action_forces_full_refresh(config, provider, reason):
    ingest_symbol(config, "SPY", provider)

    def revision(symbol, frame):
        if reason == "price_revision":
            frame["Adj Close"] *= 0.99
        else:
            column, amount = ("Dividends", 0.5) if reason == "dividend" else ("Stock Splits", 2.0)
            frame.loc[pd.Timestamp("2024-02-02", tz="America/New_York"), column] = amount
        return frame

    provider.transform = revision
    extended = replace(config, end="2024-02-08")
    result = ingest_symbol(extended, "SPY", provider, incremental=True)
    _, manifest = DatasetStore(config.root).load("SPY")
    assert result["status"] == "downloaded"
    assert manifest["mode"] == "full"
    assert len(manifest["sources"]) == 1
    assert provider.calls[-2:] == [
        ("SPY", "2024-01-18", "2024-02-08"),
        ("SPY", "2024-01-01", "2024-02-08"),
    ]
    assert len(list((config.root / "raw" / "SPY").glob("*.parquet"))) == 3


def test_partial_batch_failure_is_explicit_and_other_symbols_still_run(config, provider):
    config = replace(config, symbols=("SPY", "QQQ"))

    def fail_spy(symbol, frame):
        if symbol == "SPY":
            raise RuntimeError("synthetic provider outage")
        return frame

    provider.transform = fail_spy
    summary = ingest(config, provider)
    assert summary["success"] is False
    assert summary["failures"][0]["symbol"] == "SPY"
    assert summary["results"][0]["symbol"] == "QQQ"
    assert json.loads((config.root / "ingestion_report.json").read_text()) == summary


def test_mismatched_or_missing_cache_rejected(config, provider):
    with pytest.raises(FileNotFoundError, match="run ingest"):
        load_validated(config)
    ingest_symbol(config, "SPY", provider)
    with pytest.raises(ValueError, match="does not match configuration"):
        load_validated(replace(config, end="2024-02-08"))


def test_quality_report_links_verified_snapshots_and_failed_refresh(config, provider):
    ingest_symbol(config, "SPY", provider)
    report = quality_report(config)
    evidence = json.loads(report.with_suffix(".json").read_text())
    assert evidence["symbols"][0]["validation"]["missing_sessions"] == 0
    assert evidence["symbols"][0]["manifest"]["sources"][0]["downloaded_at_utc"]
    assert "SHA-256 verified" in report.read_text()
    extended = replace(config, end="2024-02-08")
    provider.transform = lambda symbol, frame: frame.iloc[:-1]
    failure = ingest(extended, provider, refresh=True)
    report = quality_report(extended, failure)
    evidence = json.loads(report.with_suffix(".json").read_text())
    assert evidence["symbols"][0]["status"] == "unavailable"
    assert "missing=1" in evidence["ingestion"]["failures"][0]["error"]
    assert "N/A" in report.read_text()


@pytest.mark.parametrize(
    "sources_override",
    [
        pytest.param({}, id="missing"),
        pytest.param({"sources": []}, id="empty"),
        pytest.param({"sources": {}}, id="not-a-list"),
        pytest.param({"sources": [None]}, id="invalid-entry"),
    ],
)
def test_invalid_source_lineage_is_reported_per_symbol(config, provider, sources_override):
    config = replace(config, symbols=("SPY", "QQQ"))
    assert ingest(config, provider)["success"]
    pointer = config.root / "processed" / "SPY" / "latest.json"
    manifest = json.loads(pointer.read_text())
    del manifest["sources"]
    manifest.update(sources_override)
    pointer.write_text(json.dumps(manifest))

    with pytest.raises(ValueError, match="SPY: invalid source lineage"):
        load_validated(config)
    report = quality_report(config)
    evidence = json.loads(report.with_suffix(".json").read_text())
    spy, qqq = evidence["symbols"]
    assert spy == {
        "symbol": "SPY",
        "status": "unavailable",
        "error": "SPY: invalid source lineage",
    }
    assert qqq["symbol"] == "QQQ" and qqq["status"] == "validated"
    markdown = report.read_text()
    assert "| SPY | unavailable |" in markdown
    assert markdown.count("source and output SHA-256 verified") == 1
    assert len(provider.calls) == 2


@pytest.mark.parametrize("field", ["raw_path", "raw_sha256", "downloaded_at_utc"])
def test_each_source_requires_verifiable_lineage(config, provider, field):
    ingest_symbol(config, "SPY", provider)
    pointer = config.root / "processed" / "SPY" / "latest.json"
    manifest = json.loads(pointer.read_text())
    del manifest["sources"][0][field]
    pointer.write_text(json.dumps(manifest))

    with pytest.raises(ValueError, match="SPY: invalid source lineage"):
        load_validated(config)


@pytest.mark.parametrize(
    "updates",
    [
        {"symbol": "QQQ"},
        {"provider": "different-provider"},
        {"dataset_id": "20240101T000000000000Z-00000000"},
        {"downloaded_at_utc": "invalid"},
        {"downloaded_at_utc": "2024-02-01T00:00:00"},
        {"downloaded_at_utc": "2024-02-01T00:00:00-05:00"},
    ],
)
def test_inconsistent_source_metadata_is_rejected(config, provider, updates):
    ingest_symbol(config, "SPY", provider)
    pointer = config.root / "processed" / "SPY" / "latest.json"
    manifest = json.loads(pointer.read_text())
    manifest["sources"][0].update(updates)
    pointer.write_text(json.dumps(manifest))

    with pytest.raises(ValueError, match="SPY: invalid source lineage"):
        load_validated(config)


@pytest.mark.parametrize("substitute", ["other-symbol", "processed", "symlink-to-processed"])
def test_matching_hash_does_not_validate_wrong_raw_file(config, provider, substitute):
    config = replace(config, symbols=("SPY", "QQQ"))
    assert ingest(config, provider)["success"]
    pointer = config.root / "processed" / "SPY" / "latest.json"
    manifest = json.loads(pointer.read_text())
    source = manifest["sources"][0]
    if substitute == "other-symbol":
        other = json.loads((config.root / "processed" / "QQQ" / "latest.json").read_text())
        manifest["sources"][0] = other["sources"][0]
    else:
        source["raw_sha256"] = manifest["processed_sha256"]
        if substitute == "processed":
            source["raw_path"] = manifest["processed_path"]
        else:
            raw = config.root / source["raw_path"]
            raw.unlink()
            raw.symlink_to(config.root / manifest["processed_path"])
    pointer.write_text(json.dumps(manifest))

    report = quality_report(config)
    records = json.loads(report.with_suffix(".json").read_text())["symbols"]
    assert [record["status"] for record in records] == ["unavailable", "validated"]


def test_latest_source_must_identify_the_published_incremental_dataset(config, provider):
    ingest_symbol(config, "SPY", provider)
    extended = replace(config, end="2024-02-08")
    ingest_symbol(extended, "SPY", provider, incremental=True)
    pointer = config.root / "processed" / "SPY" / "latest.json"
    manifest = json.loads(pointer.read_text())
    assert len(manifest["sources"]) == 2
    manifest["sources"].pop()
    pointer.write_text(json.dumps(manifest))

    with pytest.raises(ValueError, match="SPY: invalid source lineage"):
        load_validated(extended)


@pytest.mark.parametrize("invalid_fields", [None, {"dataset_id": None}, {"processed_path": []}])
def test_malformed_snapshot_pointer_is_reported_per_symbol(config, provider, invalid_fields):
    config = replace(config, symbols=("SPY", "QQQ"))
    assert ingest(config, provider)["success"]
    pointer = config.root / "processed" / "SPY" / "latest.json"
    manifest = json.loads(pointer.read_text())
    corrupted = [] if invalid_fields is None else {**manifest, **invalid_fields}
    pointer.write_text(json.dumps(corrupted))

    report = quality_report(config)
    records = json.loads(report.with_suffix(".json").read_text())["symbols"]
    assert [record["status"] for record in records] == ["unavailable", "validated"]


@pytest.mark.parametrize("action", ["validate", "ingest"])
def test_cli_reports_real_exit_status_without_network(
    config, provider, monkeypatch, capsys, action
):
    monkeypatch.setattr(cli, "load_config", lambda path: config)
    monkeypatch.setattr(cli, "YFinanceProvider", lambda path: provider)
    logger = logging.getLogger("alphaforge")
    handlers, level, propagate = logger.handlers, logger.level, logger.propagate
    try:
        if action == "validate":
            ingest_symbol(config, "SPY", provider)
            assert cli.main([action]) == 0
            assert len(provider.calls) == 1
        else:
            provider.transform = lambda symbol, frame: frame.assign(High=0.0)
            assert cli.main([action]) == 1
        result = json.loads(capsys.readouterr().out)
        assert result["success"] is (action == "validate")
    finally:
        logger.handlers, logger.level, logger.propagate = handlers, level, propagate
