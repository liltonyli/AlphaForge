"""Synthetic regressions for the three independently confirmed Phase 2B findings."""

import hashlib
import json
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path

import pytest
from test_research import SOURCE, FixedTarget, frame, window

from alphaforge.backtesting.execution import ExecutionCosts, ExecutionSimulator, RiskLimits
from alphaforge.backtesting.models import BacktestError, Fill, Order, OrderRequest, Side
from alphaforge.backtesting.portfolio import Portfolio
from alphaforge.strategies import momentum
from alphaforge.strategies import research as research_module
from alphaforge.strategies.base import Decision, Target
from alphaforge.strategies.provenance import canonical, git_identity
from alphaforge.strategies.research import (
    ResearchSpec,
    run_synthetic_research,
    write_research_report,
)
from alphaforge.strategies.sizing import entry_size


def test_original_gross_sizing_regression():
    data = frame([100] * 5)
    result = run_synthetic_research(
        {"SPY": data, "QQQ": frame([100] * 5, "QQQ")},
        SOURCE,
        window(data),
        ResearchSpec(FixedTarget(), symbols=("SPY", "QQQ")),
        limits=RiskLimits(max_gross_exposure=D(".30")),
    )
    assert result.backtest.snapshots[-1].holdings == 600
    assert [
        (t.fill.order.request.symbol, t.fill.order.request.quantity) for t in result.backtest.trades
    ] == [("QQQ", 4), ("SPY", 2)]
    assert all(order.status == "filled" for order in result.backtest.orders)


def test_original_stale_report_regression(tmp_path):
    data = frame([100, 100, 101])
    spec = ResearchSpec(FixedTarget())
    first = run_synthetic_research(
        {"SPY": data, "QQQ": frame([100, 100, 101], "QQQ")}, SOURCE, window(data), spec
    )
    first_path = write_research_report(first, tmp_path)
    old = {
        p.relative_to(first_path.parent): p.read_bytes()
        for p in first_path.parent.rglob("*")
        if p.is_file()
    }
    second = run_synthetic_research({"SPY": data}, SOURCE, window(data), spec)
    second_path = write_research_report(second, tmp_path)
    assert not (second_path.parent / "benchmarks/QQQ").exists()
    assert json.loads(second_path.read_text())["benchmarks"][1]["comparison"] is None
    assert first_path.parent != second_path.parent
    assert all((first_path.parent / name).read_bytes() == value for name, value in old.items())


def test_original_export_time_hash_regression(tmp_path, monkeypatch):
    data = frame([100, 101, 102, 103])
    path = Path(momentum.__file__)
    expected = hashlib.sha256(path.read_bytes()).hexdigest()
    result = run_synthetic_research(
        {"SPY": data}, SOURCE, window(data), ResearchSpec(FixedTarget())
    )
    read = Path.read_bytes

    def changed_source(self):
        content = read(self)
        return content + b"\n# simulated post-run change\n" if self == path else content

    # Simulate a file change after execution without writing to project source.
    monkeypatch.setattr(Path, "read_bytes", changed_source)
    summary = json.loads(write_research_report(result, tmp_path).read_text())
    assert summary["implementation_sha256"]["momentum.py"] == expected


@dataclass(frozen=True)
class DelayedSecond(FixedTarget):
    def decide(self, history, previous):
        return Decision(
            Target.LONG if history[-1].symbol == "QQQ" or len(history) >= 2 else Target.FLAT,
            "synthetic delayed second position",
        )


@pytest.mark.parametrize(
    "costs,quantities,equity",
    [
        (ExecutionCosts(), [4, 2], D(2000)),
        (ExecutionCosts(flat_fee=D(1), slippage_bps=D(100)), [3, 2], D(1993)),
        (ExecutionCosts(per_share_fee=D(".10")), [3, 2], D("1999.50")),
    ],
)
@pytest.mark.parametrize("model", [FixedTarget(), DelayedSecond()])
def test_pending_and_existing_positions_include_all_costs(costs, quantities, equity, model):
    data = frame([100] * 5)
    result = run_synthetic_research(
        {"SPY": data, "QQQ": frame([100] * 5, "QQQ")},
        SOURCE,
        window(data),
        ResearchSpec(model, symbols=("SPY", "QQQ")),
        limits=RiskLimits(max_gross_exposure=D(".30")),
        costs=costs,
    )
    assert [t.fill.order.request.quantity for t in result.backtest.trades] == quantities
    assert result.backtest.snapshots[-1].equity == equity
    assert len(result.backtest.orders) == 2  # No repeated invalid intents or duplicate fills.
    assert all(order.status == "filled" for order in result.backtest.orders)
    for snapshot in result.backtest.snapshots:
        assert snapshot.holdings <= snapshot.equity * D(".30")
        assert all(p.market_value <= snapshot.equity * D(".20") for p in snapshot.positions)


@pytest.mark.parametrize("existing", [D(400), D(500)])
def test_other_symbol_weight_and_passive_breach_prevent_new_buy(existing):
    limits = RiskLimits(max_position_weight=D(".20"))
    assert (
        entry_size(
            D(100),
            D(2000),
            D(2000) - existing,
            limits,
            ExecutionCosts(flat_fee=D(1)),
            position_values={"QQQ": existing},
            symbol="SPY",
        )
        == 0
    )


@pytest.mark.parametrize("gross", [D(".3"), D(".6"), D(1)])
@pytest.mark.parametrize("costs", [ExecutionCosts(), ExecutionCosts(D(1), D(".03"), D(37))])
def test_sizing_maximum_matches_independent_executor_enumeration(gross, costs):
    limits = RiskLimits(max_position_weight=D(".4"), max_gross_exposure=gross, max_order_shares=20)
    days = [x.date() for x in frame([100] * 3).date]
    feasible = [0]
    for quantity in range(1, 21):
        portfolio = Portfolio()
        seed = Order("seed", OrderRequest("QQQ", Side.BUY, 4), days[0], days[1])
        portfolio.apply_fill(Fill(seed, days[1], D(100), D(100), D(0)))
        candidate = Order("candidate", OrderRequest("SPY", Side.BUY, quantity), days[1], days[2])
        try:
            ExecutionSimulator(limits, costs).execute(
                candidate,
                portfolio,
                days[2],
                {"QQQ": D(100), "SPY": D(100)},
                {"QQQ": D(1000), "SPY": D(1000)},
            )
        except BacktestError:
            continue
        feasible.append(quantity)
    assert entry_size(
        D(100), D(2000), D(1600), limits, costs, position_values={"QQQ": D(400)}, symbol="SPY"
    ) == max(feasible)


def test_sale_proceeds_are_not_used_to_fund_pending_buys():
    @dataclass(frozen=True)
    class Rotate(FixedTarget):
        def decide(self, history, previous):
            long = (history[-1].symbol == "QQQ") == (len(history) == 1)
            return Decision(Target.LONG if long else Target.FLAT, "synthetic rotation")

    from alphaforge.strategies.sizing import Allocation

    data = frame([100] * 4)
    result = run_synthetic_research(
        {"SPY": data, "QQQ": frame([100] * 4, "QQQ")},
        SOURCE,
        window(data),
        ResearchSpec(Rotate(), symbols=("SPY", "QQQ"), allocation=Allocation(D(1), 100, D(2000))),
    )
    assert [
        (t.fill.order.request.symbol, t.fill.order.request.side) for t in result.backtest.trades
    ] == [("QQQ", Side.BUY), ("QQQ", Side.SELL), ("SPY", Side.BUY)]
    # No cash is available at the close that queues the QQQ sale.
    assert not any(
        r.order_id and r.side == "buy"
        for r in result.signals
        if r.session == data.date.iloc[1].date()
    )


def test_pending_sale_costs_reserve_equity_for_later_buy():
    # QQQ has a small passive gain. Without reserving sale fees a 5-share SPY
    # order would exceed 25% post-trade weight after QQQ is sold.
    @dataclass(frozen=True)
    class Rotate(FixedTarget):
        def decide(self, history, previous):
            long = (history[-1].symbol == "QQQ") == (len(history) == 1)
            return Decision(Target.LONG if long else Target.FLAT, "synthetic rotation")

    from alphaforge.strategies.sizing import Allocation

    spy = frame([100] * 4)
    qqq = frame([100, 100.5, 100.5, 100.5], "QQQ", opens=[100, 100, 100.5, 100.5])
    result = run_synthetic_research(
        {"SPY": spy, "QQQ": qqq},
        SOURCE,
        window(spy),
        ResearchSpec(Rotate(), symbols=("SPY", "QQQ"), allocation=Allocation(D(".25"))),
        costs=ExecutionCosts(flat_fee=D(1)),
    )
    second_close_buy = [
        r for r in result.signals if r.session == spy.date.iloc[1].date() and r.side == "buy"
    ]
    assert len(second_close_buy) == 1 and second_close_buy[0].quantity == 4
    assert all(o.status == "filled" for o in result.backtest.orders)


@pytest.mark.parametrize("stage", ["files", "publish"])
def test_interrupted_export_never_publishes_complete_run(tmp_path, monkeypatch, stage):
    data = frame([100, 100, 101])
    result = run_synthetic_research(
        {"SPY": data}, SOURCE, window(data), ResearchSpec(FixedTarget())
    )
    prior = write_research_report(result, tmp_path)
    old = prior.read_bytes()
    original_writer = research_module._write_report

    def fail_after_files(*args, **kwargs):
        original_writer(*args, **kwargs)
        raise OSError("synthetic interrupted write")

    def fail_publish(*args, **kwargs):
        raise OSError("synthetic interrupted rename")

    with monkeypatch.context() as patch:
        if stage == "files":
            patch.setattr(research_module, "_write_report", fail_after_files)
        else:
            patch.setattr(Path, "rename", fail_publish)
        with pytest.raises(OSError, match="synthetic interrupted"):
            write_research_report(result, tmp_path)
    assert list(tmp_path.glob("run-*")) == [prior.parent]
    assert len(list(tmp_path.glob(".incomplete-*"))) == 1
    assert prior.read_bytes() == old
    retry = write_research_report(result, tmp_path)
    assert retry.parent != prior.parent


def test_manifest_covers_every_published_artifact_and_utc_time(tmp_path):
    data = frame([100, 100, 101])
    result = run_synthetic_research(
        {"SPY": data}, SOURCE, window(data), ResearchSpec(FixedTarget())
    )
    before = datetime.now(UTC)
    path = write_research_report(result, tmp_path)
    after = datetime.now(UTC)
    summary = json.loads(path.read_text())
    manifest = json.loads((path.parent / "COMPLETE.json").read_text())
    assert before <= datetime.fromisoformat(summary["report_generated_at_utc"]) <= after
    assert manifest["run_id"] == summary["run_id"]
    assert manifest["status"] == "complete"
    assert manifest["artifacts_sha256"] == {
        str(p.relative_to(path.parent)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in path.parent.rglob("*")
        if p.is_file() and p.name != "COMPLETE.json"
    }


def test_provenance_frozen_configuration_inputs_versions_and_engine_hashes(tmp_path, monkeypatch):
    data = frame([100, 100, 101])
    result = run_synthetic_research(
        {"SPY": data}, SOURCE, window(data), ResearchSpec(FixedTarget())
    )
    captured = json.loads(result.provenance_json)
    assert (
        captured["git"]["commit"]
        == subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    )
    assert isinstance(captured["git"]["dirty"], bool)
    assert (
        captured["git"]["lockfile_sha256"]
        == hashlib.sha256(Path("uv.lock").read_bytes()).hexdigest()
    )
    assert (
        captured["configuration_sha256"]
        == hashlib.sha256(canonical(captured["configuration"]).encode()).hexdigest()
    )
    dataset = captured["datasets"][0]
    assert dataset["dataset_id"] == SOURCE.dataset_id and dataset["rows"] == 3
    assert dataset["frame_sha256"] == dict(result.input_hashes)["SPY"]
    assert dataset["first_session"] == "2024-07-02" and dataset["last_session"] == "2024-07-05"
    for module in ("portfolio", "execution", "engine"):
        assert f"backtesting/{module}.py" in captured["implementation_sha256"]
    assert "strategy_class_source" in captured["implementation_sha256"]
    assert {"python", "numpy", "pandas", "pyarrow", "matplotlib", "exchange-calendars"} <= captured[
        "software"
    ].keys()
    # Export must not probe Git, versions or source again.
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("export queried Git"))
    summary = json.loads(write_research_report(result, tmp_path).read_text())
    assert summary["provenance"] == captured


def test_configuration_and_input_changes_have_distinct_identities():
    data = frame([100] * 3)
    spec = ResearchSpec(FixedTarget())
    first = run_synthetic_research({"SPY": data}, SOURCE, window(data), spec)
    changed = run_synthetic_research(
        {"SPY": data}, SOURCE, window(data), spec, costs=ExecutionCosts(flat_fee=D(1))
    )
    other_data = frame([101] * 3)
    other = run_synthetic_research({"SPY": other_data}, SOURCE, window(data), spec)
    assert (
        json.loads(first.provenance_json)["configuration_sha256"]
        != json.loads(changed.provenance_json)["configuration_sha256"]
    )
    assert first.input_hashes != other.input_hashes


def test_source_changes_during_run_are_rejected(monkeypatch):
    data = frame([100] * 3)
    monkeypatch.setattr(research_module, "implementation_hashes", lambda strategy: {"changed": "1"})
    with pytest.raises(BacktestError, match="source changed"):
        run_synthetic_research({"SPY": data}, SOURCE, window(data), ResearchSpec(FixedTarget()))


def test_git_unavailable_is_explicit(tmp_path):
    identity = git_identity(tmp_path / "package", {})
    assert identity["commit"] is None and identity["dirty"] is None
    assert identity["unavailable_reason"]


def test_git_clean_dirty_untracked_and_install_mismatch(tmp_path):
    package = tmp_path / "src/alphaforge"
    package.mkdir(parents=True)
    code = package / "example.py"
    code.write_text("# synthetic provenance fixture\n")
    (tmp_path / "uv.lock").write_text("# synthetic lock identity\n")

    def git(*args):
        subprocess.run(
            [
                "git",
                "-C",
                str(tmp_path),
                "-c",
                "user.name=Audit Fixture",
                "-c",
                "user.email=audit@example.invalid",
                "-c",
                "commit.gpgsign=false",
                *args,
            ],
            check=True,
            capture_output=True,
        )

    git("init")
    git("add", ".")
    git("commit", "-m", "Synthetic provenance fixture")
    hashes = {"example.py": hashlib.sha256(code.read_bytes()).hexdigest()}
    clean = git_identity(package, hashes)
    assert clean["dirty"] is False and clean["installed_source_matches_checkout"] is True
    code.write_text("# changed synthetic source\n")
    dirty = git_identity(package, hashes)
    assert dirty["dirty"] is True and dirty["installed_source_matches_checkout"] is False
    assert dirty["tracked_diff_sha256"] != clean["tracked_diff_sha256"]
    code.write_text("# synthetic provenance fixture\n")
    (tmp_path / "new.txt").write_text("synthetic untracked artifact")
    assert git_identity(package, hashes)["dirty"] is True
