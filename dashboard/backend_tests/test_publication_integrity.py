"""Synthetic publications: recomputed hashes must not hide contradictory contents."""

import json
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from alphaforge.backtesting.actions import ActionSchedule, CashDividend, Evidence, Split
from alphaforge.backtesting.contracts import CorporateData, ExecutionContract, frame_sha256
from alphaforge.backtesting.execution import ExecutionCosts
from alphaforge.backtesting.models import DataSource, PriceBasis
from alphaforge.strategies.mean_reversion import RSIMeanReversion, ZScoreMeanReversion
from alphaforge.strategies.momentum import BreakoutMomentum, MovingAverageTrend
from alphaforge.strategies.regimes import RegimeConfig
from alphaforge.strategies.research import (
    ResearchSpec,
    ResearchWindow,
    run_synthetic_research,
    write_research_report,
)
from dashboard.backend.research import read_run
from dashboard.backend.safeio import Rejected, sha
from dashboard.backend.server import Config, research

from .test_research import publication as publication


def rewrite(publication: Path, name: str, value: object) -> None:
    """Mutate only a synthetic fixture and re-sign its unauthenticated byte inventory."""
    path = publication / name
    path.write_text(json.dumps(value))
    rehash(publication)


def rehash(publication: Path) -> None:
    marker = publication / "COMPLETE.json"
    manifest = json.loads(marker.read_text())
    files = sorted(p for p in publication.rglob("*") if p.is_file() and p != marker)
    manifest["expected_artifacts"] = [p.relative_to(publication).as_posix() for p in files]
    manifest["artifacts_sha256"] = {
        p.relative_to(publication).as_posix(): sha(p.read_bytes()) for p in files
    }
    marker.write_text(json.dumps(manifest))


def rejected(publication: Path) -> None:
    with pytest.raises(Rejected):
        read_run(publication, datetime.now(UTC))
    response = research(Config(research_runs=(publication,)))
    assert response["availability"] == "ERROR" and response["runs"] == []


@pytest.mark.parametrize("case", ["truncated", "return", "classification", "benchmark"])
def test_original_audit_reproductions(publication, case):
    report = json.loads((publication / "research.json").read_text())
    if case == "truncated":
        (publication / "signals.json").write_text("{truncated")
    elif case == "return":
        report["metrics"]["total_return"]["value"] = "99"
        (publication / "research.json").write_text(json.dumps(report))
    elif case == "classification":
        report["source"].update(provider="yahoo", illustrative=False)
        report["label"] = "Historical research; unvalidated signals, no profitability claim"
        (publication / "research.json").write_text(json.dumps(report))
    else:
        for path in (publication / "benchmarks").rglob("*"):
            if path.is_file():
                path.unlink()
    rehash(publication)
    rejected(publication)


@pytest.mark.parametrize(
    "name",
    [
        "signals.json",
        "strategy/summary.json",
        "strategy/orders.json",
        "strategy/trades.json",
        "strategy/snapshots.json",
        "strategy/events.json",
        "benchmarks/SPY/summary.json",
        "benchmarks/SPY/orders.json",
        "benchmarks/SPY/trades.json",
        "benchmarks/SPY/snapshots.json",
        "benchmarks/SPY/events.json",
    ],
)
def test_all_required_json_structures_are_checked(publication, name):
    rewrite(publication, name, {"unsupported_schema": 2})
    rejected(publication)


@pytest.mark.parametrize(
    "case",
    [
        "schema",
        "strategy",
        "implementation",
        "source",
        "empty_source",
        "reason_bound",
        "dataset",
        "config_hash",
        "metric",
        "metric_type",
        "signal_strategy",
        "signal_missing",
        "signal_extra",
        "trade_order",
        "benchmark_comparison",
        "benchmark_difference",
        "benchmark_reason",
        "benchmark_duplicate",
        "csv",
        "snapshot_type",
        "duplicate_json",
        "nan",
        "cash",
        "benchmark_source",
        "extra_field",
    ],
)
def test_rehashed_semantic_conflicts(publication, case):
    name = "research.json"
    report = json.loads((publication / name).read_text())
    if case == "schema":
        report["provenance"]["schema_version"] = True
    elif case == "strategy":
        report["strategy"] = "moving_average_trend"
    elif case == "implementation":
        report["strategy_implementation"] = "alphaforge.strategies.momentum.MovingAverageTrend"
    elif case == "source":
        report["source"]["dataset_id"] = "contradictory-synthetic-dataset"
    elif case == "empty_source":
        report["source"]["dataset_id"] = ""
    elif case == "reason_bound":
        report["metrics"]["annualized_return"] = {
            "value": None,
            "unavailable_reason": "x" * 257,
        }
    elif case == "dataset":
        report["provenance"]["datasets"][0]["provider"] = "yahoo"
    elif case == "config_hash":
        report["provenance"]["configuration_sha256"] = "0" * 64
    elif case == "metric":
        report["metrics"]["transaction_fees"]["value"] = "99"
    elif case == "metric_type":
        report["metrics"]["executed_fills"] = False
    elif case.startswith("signal_"):
        name = "signals.json"
        report = json.loads((publication / name).read_text())
        if case == "signal_strategy":
            report[0]["strategy"] = "moving_average_trend"
        elif case == "signal_missing":
            report.pop()
        else:
            report[0]["private_reference"] = "/synthetic/never-open"
    elif case == "trade_order":
        name = "benchmarks/SPY/trades.json"
        report = json.loads((publication / name).read_text())
        report[0]["fill"]["order"]["request"]["quantity"] += 1
    elif case == "benchmark_comparison":
        report["benchmarks"][0]["comparison"]["benchmark"]["total_return"] = "99"
    elif case == "benchmark_difference":
        report["benchmarks"][0]["comparison"]["total_return_difference"] = "99"
    elif case == "benchmark_reason":
        report["benchmarks"][1]["unavailable_reason"] = "arbitrary excuse"
    elif case == "benchmark_duplicate":
        report["benchmarks"].append(report["benchmarks"][0])
    elif case == "csv":
        path = publication / "strategy/equity.csv"
        path.write_text(path.read_text().replace("2000", "9999"))
    elif case == "snapshot_type":
        name = "strategy/snapshots.json"
        report = json.loads((publication / name).read_text())
        report[0]["cash"] = 2000
    elif case in {"duplicate_json", "nan"}:
        name = "signals.json"
        (publication / name).write_text('[{"x":1,"x":2}]' if case == "duplicate_json" else "[NaN]")
    elif case == "cash":
        name = "strategy/summary.json"
        report = json.loads((publication / name).read_text())
        report["final_cash_presentation"]["exact"] = "9999"
    elif case == "benchmark_source":
        name = "benchmarks/SPY/summary.json"
        report = json.loads((publication / name).read_text())
        report["source"]["dataset_id"] = "different-synthetic-dataset"
    else:
        report["schema_version"] = 99
    if case not in {"csv", "duplicate_json", "nan"}:
        (publication / name).write_text(json.dumps(report))
    rehash(publication)
    rejected(publication)


@pytest.fixture
def make_publication(tmp_path):
    """Only synthetic data; exercise the unmodified producer and its optional contracts."""
    import pandas as pd

    from alphaforge.data.validation import expected_sessions

    def make(model, mode="ordinary", *, regime=None, dividend_on_split=False):
        dates = expected_sessions("2024-07-02", "2024-07-23")[:6]
        values = (
            [10.0, 30.0, 30.0, 30.0, 30.0, 30.0]
            if mode == "unfilled"
            else [10.0, 11.0, 11.0, 5.5, 5.0, 6.0]
            if mode == "split"
            else [10.0, 11.0, 11.0, 5.5, 10.0, 12.0]
            if mode == "multiple_splits"
            else [10.0, 11.0, 12.0, 11.0, 10.0, 12.0]
        )
        frames = {}
        for symbol in ("NVDA",) if mode == "absent" else ("SPY", "QQQ"):
            prices = (
                [10.0, 11.0, 12.0, 11.0, 10.0, 12.0]
                if mode in {"split", "multiple_splits"} and symbol == "QQQ"
                else values
            )
            frames[symbol] = pd.DataFrame(
                {
                    "date": dates,
                    "symbol": symbol,
                    **{k: prices for k in ("open", "close", "adj_close", "high", "low")},
                    "volume": 10000,
                    "dividends": 0.0,
                    "stock_splits": 0.0,
                    "capital_gains": 0.0,
                }
            )
        source = DataSource("synthetic", "semantic-integrity-fixture-v1", PriceBasis.RAW, True)
        window = ResearchWindow("2024-07-02", "2024-07-11")
        corporate = None
        if mode in {"corporate", "split", "multiple_splits"}:
            evidence = Evidence(
                "synthetic",
                source.dataset_id,
                datetime(2025, 1, 1, tzinfo=UTC),
                "a" * 64,
                "Explicit synthetic evidence; never observed data",
            )
            dividend = CashDividend(
                "synthetic-dividend",
                "SPY",
                datetime(2024, 7, 5, 13, 30, tzinfo=UTC),
                datetime(2024, 7, 1, tzinfo=UTC),
                dates[-1].date(),
                Decimal("1"),
                evidence,
            )
            events = (dividend,)
            if mode in {"split", "multiple_splits"}:
                events = (
                    Split(
                        "synthetic-split",
                        "SPY",
                        datetime(2024, 7, 8, 13, 30, tzinfo=UTC),
                        datetime(2024, 7, 1, tzinfo=UTC),
                        2,
                        1,
                        evidence,
                    ),
                )
            if mode == "multiple_splits":
                events += (
                    Split(
                        "synthetic-reverse-split",
                        "SPY",
                        datetime(2024, 7, 9, 13, 30, tzinfo=UTC),
                        datetime(2024, 7, 1, tzinfo=UTC),
                        1,
                        2,
                        evidence,
                    ),
                )
            if dividend_on_split:
                events += (replace(dividend, ex_at=events[0].effective_at),)
            corporate = CorporateData(
                ExecutionContract(
                    evidence,
                    tuple((s, frame_sha256(f)) for s, f in frames.items()),
                    "Synthetic fixture reference",
                ),
                ActionSchedule(window.start, window.end, events, evidence, True),
            )
        result = run_synthetic_research(
            frames,
            source,
            window,
            ResearchSpec(model, symbols=tuple(frames), regime=regime),
            corporate_data=corporate,
            costs=ExecutionCosts(flat_fee=Decimal("0.01")),
        )
        if mode == "optional":
            result = replace(result, benchmarks=())
        path = write_research_report(result, tmp_path).parent
        return path, result

    return make


@pytest.mark.parametrize(
    "model",
    [
        RSIMeanReversion(2),
        ZScoreMeanReversion(2),
        MovingAverageTrend(1, 2),
        BreakoutMomentum(2, 1),
    ],
)
@pytest.mark.parametrize(
    "mode", ["ordinary", "unfilled", "absent", "optional", "corporate", "split"]
)
def test_legitimate_producer_variants(make_publication, model, mode):
    path, result = make_publication(model, mode)
    response = read_run(path, datetime.now(UTC))
    assert response["illustrative"] is True
    assert response["metrics"]["total_return"] == str(result.metrics["total_return"].value)
    if mode == "unfilled":
        assert all(b.comparison is None and b.backtest is not None for b in result.benchmarks)
    if mode == "absent":
        assert all(b.backtest is None for b in result.benchmarks)
    if mode == "optional":
        assert not result.benchmarks
    if mode == "split" and isinstance(model, MovingAverageTrend):
        assert any(
            a.kind == "split" and a.quantity_before > 0 for a in result.backtest.corporate_actions
        )


@pytest.mark.parametrize("mutation", ["missing", "shape", "contract"])
def test_optional_corporate_artifacts_are_bound(make_publication, mutation):
    path, _ = make_publication(MovingAverageTrend(1, 2), "corporate")
    if mutation == "missing":
        (path / "strategy/corporate_actions.json").unlink()
    elif mutation == "shape":
        (path / "strategy/corporate_actions.json").write_text('[{"unsupported":true}]')
    else:
        name = path / "strategy/summary.json"
        report = json.loads(name.read_text())
        report["data_contract"]["execution"]["evidence"]["dataset_id"] = "different"
        name.write_text(json.dumps(report))
    rehash(path)
    rejected(path)


@pytest.mark.parametrize("case", ["sessions", "episodes", "fill_event", "parameter_type"])
def test_final_audit_contradictions(publication, case):
    report_path = publication / "research.json"
    report = json.loads(report_path.read_text())
    if case == "sessions":
        for path in (publication / "benchmarks/SPY").iterdir():
            if path.suffix in {".json", ".csv"}:
                path.write_text(path.read_text().replace("2024-07-08", "2024-07-07"))
    elif case == "episodes":
        positions = json.loads((publication / "strategy/snapshots.json").read_text())[-1][
            "positions"
        ]
        assert report["metrics"]["open_position_episodes"] == len(positions)
        report["metrics"]["open_position_episodes"] += 1
    elif case == "fill_event":
        path = publication / "benchmarks/SPY/events.json"
        events = json.loads(path.read_text())
        assert any(e["kind"] == "fill" for e in events)
        path.write_text(json.dumps([e for e in events if e["kind"] != "fill"]))
    else:
        assert type(report["parameters"]["window"]) is int
        report["parameters"]["window"] = float(report["parameters"]["window"])
    report_path.write_text(json.dumps(report))
    rehash(publication)
    rejected(publication)


def test_final_audit_decimal_compatibility(make_publication):
    path, result = make_publication(RSIMeanReversion(2, entry=Decimal("0E-1000")))
    report = json.loads((path / "research.json").read_text())
    assert report["parameters"]["entry"] == "0E-1000"
    response = read_run(path, datetime.now(UTC))
    assert response["metrics"]["total_return"] == str(result.metrics["total_return"].value)
    assert research(Config(research_runs=(path,)))["availability"] == "AVAILABLE"


@pytest.mark.parametrize(
    "value",
    [
        "0E-1000",
        "-0E+1000",
        "0E-999999999999999999",
        "3.0000000000000000000001E+1",
        "30." + "0" * 160 + "1",
    ],
)
def test_internal_parameter_decimal_forms(make_publication, value):
    path, _ = make_publication(RSIMeanReversion(2, entry=Decimal(value)))
    report = json.loads((path / "research.json").read_text())
    assert report["parameters"]["entry"] == str(Decimal(value))
    assert read_run(path, datetime.now(UTC))["illustrative"] is True


@pytest.mark.parametrize(
    "value", ["NaN", "Infinity", "0E-999999999999999999999", "0E-" + "1" * 128, " 0", "0e", "1e101"]
)
def test_internal_parameter_decimal_rejection(publication, value):
    report_path = publication / "research.json"
    report = json.loads(report_path.read_text())
    report["provenance"]["configuration"]["specification"]["strategy"]["entry"] = value
    report["specification"]["strategy"]["entry"] = value
    report["parameters"]["entry"] = value
    config = report["provenance"]["configuration"]
    report["provenance"]["configuration_sha256"] = sha(
        json.dumps(config, sort_keys=True, separators=(",", ":")).encode()
    )
    rewrite(publication, "research.json", report)
    rejected(publication)


@pytest.mark.parametrize("location", ["parameters", "specification"])
@pytest.mark.parametrize("value", [2.0, True])
def test_duplicate_parameter_schemas(publication, location, value):
    report = json.loads((publication / "research.json").read_text())
    target = report[location] if location == "parameters" else report[location]["strategy"]
    target["window"] = value
    rewrite(publication, "research.json", report)
    rejected(publication)


@pytest.mark.parametrize("prefix", ["strategy", "benchmarks/SPY"])
@pytest.mark.parametrize("mutation", ["duplicate", "identity", "session", "terminal"])
def test_order_event_cardinality(publication, make_publication, prefix, mutation):
    if prefix == "strategy":
        publication, _ = make_publication(MovingAverageTrend(1, 2))
    path = publication / prefix / "events.json"
    events = json.loads(path.read_text())
    fill = next(e for e in events if e["kind"] == "fill")
    if mutation == "duplicate":
        events.append(fill.copy())
    elif mutation == "identity":
        fill["order_id"] = None
    elif mutation == "session":
        fill["session"] = events[-1]["session"]
    else:
        fill["kind"] = "order_rejected"
    rewrite(publication, prefix + "/events.json", events)
    rejected(publication)


@pytest.mark.parametrize(
    ("high_volatility", "trend_band", "drawdown_trigger"),
    [
        ("0.30", "0.01", "0.15"),
        ("1E-1000", "0E-1000", "1E-1000"),
        ("1E18", "-0E-1000", "1"),
    ],
)
def test_regime_decimal_publication(
    make_publication, high_volatility, trend_band, drawdown_trigger
):
    regime = RegimeConfig(
        2,
        2,
        2,
        high_volatility=Decimal(high_volatility),
        trend_band=Decimal(trend_band),
        drawdown_trigger=Decimal(drawdown_trigger),
    )
    path, _ = make_publication(RSIMeanReversion(2), regime=regime)
    report = json.loads((path / "research.json").read_bytes())
    stored = report["specification"]["regime"]
    assert stored == report["provenance"]["configuration"]["specification"]["regime"]
    for name in ("high_volatility", "trend_band", "drawdown_trigger"):
        assert stored[name] == str(getattr(regime, name))
    assert research(Config(research_runs=(path,)))["availability"] == "AVAILABLE"


@pytest.mark.parametrize("prefix", ["strategy", "benchmarks/SPY"])
@pytest.mark.parametrize("field", ["quantity_before", "quantity_after"])
def test_published_split_quantity_conflicts(make_publication, prefix, field):
    path, _ = make_publication(MovingAverageTrend(1, 2), "split")
    assert research(Config(research_runs=(path,)))["availability"] == "AVAILABLE"
    name = prefix + "/corporate_actions.json"
    actions = json.loads((path / name).read_text())
    split = next(action for action in actions if action["kind"] == "split")
    if prefix == "strategy":
        assert (split["quantity_before"], split["quantity_after"]) == (36, 72)
    split[field] += 1
    rewrite(path, name, actions)
    rejected(path)


def test_multiple_held_splits_and_completed_episode(make_publication):
    path, result = make_publication(MovingAverageTrend(1, 2), "multiple_splits")
    splits = [row for row in result.backtest.corporate_actions if row.kind == "split"]
    assert [(row.quantity_before, row.quantity_after) for row in splits] == [(36, 72), (72, 36)]
    assert result.metrics["closed_round_trips"] > 0
    assert all(p.position.symbol != "SPY" for p in result.backtest.snapshots[-1].positions)
    assert research(Config(research_runs=(path,)))["availability"] == "AVAILABLE"


@pytest.mark.parametrize(
    ("numerator", "denominator"),
    [(3, 1), (2, 5), (2, 0), (2, 2), (10**9 + 1, 1), (10**9, 1)],
)
def test_published_split_ratios(make_publication, numerator, denominator):
    path, _ = make_publication(MovingAverageTrend(1, 2), "split")
    report_path = path / "research.json"
    report = json.loads(report_path.read_text())
    config = report["provenance"]["configuration"]
    contract = config["corporate_data"]
    split = contract["actions"]["events"][0]
    split.update(numerator=numerator, denominator=denominator)
    report["provenance"]["configuration_sha256"] = sha(
        json.dumps(config, sort_keys=True, separators=(",", ":")).encode()
    )
    report_path.write_text(json.dumps(report))
    for prefix in ("strategy", "benchmarks/SPY"):
        summary_path = path / prefix / "summary.json"
        summary = json.loads(summary_path.read_text())
        summary["data_contract"]["actions"]["events"] = [split]
        summary_path.write_text(json.dumps(summary))
    if numerator == 10**9:
        actions_path = path / "strategy/corporate_actions.json"
        actions = json.loads(actions_path.read_text())
        actions[0]["quantity_after"] = actions[0]["quantity_before"] * numerator
        actions_path.write_text(json.dumps(actions))
    rehash(path)
    rejected(path)


def write_configuration(path: Path, report: dict) -> None:
    provenance = report["provenance"]
    provenance["configuration_sha256"] = sha(
        json.dumps(provenance["configuration"], sort_keys=True, separators=(",", ":")).encode()
    )
    (path / "research.json").write_text(json.dumps(report))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("high_volatility", "0"),
        ("high_volatility", "1E19"),
        ("trend_band", "-1E-1000"),
        ("trend_band", "1"),
        ("drawdown_trigger", "0"),
        ("drawdown_trigger", "1.01"),
    ],
)
def test_regime_decimal_outside_producer_range(make_publication, field, value):
    path, _ = make_publication(RSIMeanReversion(2), regime=RegimeConfig(2, 2, 2))
    assert research(Config(research_runs=(path,)))["availability"] == "AVAILABLE"
    report = json.loads((path / "research.json").read_text())
    report["specification"]["regime"][field] = value
    report["provenance"]["configuration"]["specification"]["regime"][field] = value
    write_configuration(path, report)
    rehash(path)
    rejected(path)


def test_same_session_split_and_dividend(make_publication):
    path, result = make_publication(MovingAverageTrend(1, 2), "split", dividend_on_split=True)
    for bundle in (result.backtest, result.benchmarks[0].backtest):
        split, dividend = bundle.corporate_actions[:2]
        assert (split.kind, dividend.kind) == ("split", "dividend_entitlement")
        assert split.symbol == dividend.symbol == "SPY" and split.session == dividend.session
        assert split.quantity_after == dividend.quantity_before
    assert research(Config(research_runs=(path,)))["availability"] == "AVAILABLE"


def test_zero_position_splits_on_distinct_sessions(make_publication):
    path, result = make_publication(MovingAverageTrend(20, 100), "multiple_splits")
    first, second = result.backtest.corporate_actions
    assert first.kind == second.kind == "split" and first.session < second.session
    assert all(action.quantity_before == action.quantity_after == 0 for action in (first, second))
    assert research(Config(research_runs=(path,)))["availability"] == "AVAILABLE"


@pytest.mark.parametrize("conflict", ["split_key", "dividend_key", "event_id"])
def test_published_action_schedule_conflicts(make_publication, conflict):
    path, _ = make_publication(MovingAverageTrend(20, 100), "split", dividend_on_split=True)
    assert research(Config(research_runs=(path,)))["availability"] == "AVAILABLE"
    report = json.loads((path / "research.json").read_text())
    schedule = report["provenance"]["configuration"]["corporate_data"]["actions"]["events"]
    split, dividend = schedule
    original = split if conflict == "split_key" else dividend
    original_id = original["event_id"]
    new_id = split["event_id"] if conflict == "event_id" else "synthetic-duplicate"
    if conflict == "event_id":
        original["event_id"] = new_id
    else:
        schedule.append(dict(original, event_id=new_id))
    write_configuration(path, report)
    for prefix in ("strategy", "benchmarks/SPY"):
        summary_path = path / prefix / "summary.json"
        summary = json.loads(summary_path.read_text())
        summary["data_contract"]["actions"]["events"] = schedule
        summary_path.write_text(json.dumps(summary))
        for name, id_key in (("corporate_actions.json", "event_id"), ("events.json", "action_id")):
            artifact = path / prefix / name
            rows = json.loads(artifact.read_text())
            updated = []
            for row in rows:
                if row.get(id_key) != original_id:
                    updated.append(row)
                    continue
                if name == "corporate_actions.json":
                    assert row["quantity_before"] == row["quantity_after"] == 0
                if conflict != "event_id":
                    updated.append(row)
                updated.append({**row, id_key: new_id})
            artifact.write_text(json.dumps(updated))
    rehash(path)
    rejected(path)
