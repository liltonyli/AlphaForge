"""Regressions for execution admission and isolated report publication."""

import json
from dataclasses import replace

import pytest
from test_backtesting import DAYS, END, START, request, synthetic_frame
from test_corporate_actions import dividend, run

from alphaforge.backtesting.engine import BacktestEngine
from alphaforge.backtesting.models import BacktestError, DataSource, PriceBasis
from alphaforge.backtesting.reporting import write_report


def test_original_unverified_execution_bypass():
    seen = []

    def signal(context):
        seen.append(context.session)
        return [request()] if context.session == DAYS[0] else ()

    with pytest.raises(BacktestError):
        BacktestEngine().run(
            {"SPY": synthetic_frame()},
            DataSource("unverified-local-csv", "no-evidence", PriceBasis.RAW, False),
            START,
            END,
            signal,
        )
    assert not seen


def test_original_stale_corporate_report(tmp_path):
    corporate = run(events=(dividend(),))
    plain = replace(corporate, corporate_actions=(), data_contract_json=None)
    first = write_report(corporate, tmp_path)
    original = {p.name: p.read_bytes() for p in first.parent.iterdir() if p.is_file()}
    second = write_report(plain, tmp_path)
    assert first.parent != second.parent
    assert {p.name: p.read_bytes() for p in first.parent.iterdir() if p.is_file()} == original
    assert not (second.parent / "corporate_actions.json").exists()
    assert json.loads((second.parent / "COMPLETE.json").read_text())["status"] == "complete"


@pytest.mark.parametrize("entry", ["engine", "research"])
@pytest.mark.parametrize(
    "provider,illustrative",
    [
        ("unverified-local-csv", False),
        ("unverified-local-csv", True),
        ("synthetic", True),
    ],
)
@pytest.mark.parametrize("with_contract", [False, True])
def test_historical_entry_cannot_be_unlocked_by_labels_or_self_attestation(
    monkeypatch,
    entry,
    provider,
    illustrative,
    with_contract,
):
    import test_corporate_actions as ca
    from test_research import FixedTarget

    from alphaforge.backtesting import engine
    from alphaforge.strategies import research

    frames = {"SPY": ca.frame((100,) * 6)}
    source = DataSource(provider, "caller-chosen-id", PriceBasis.RAW, illustrative)
    data = ca.contract(frames)
    data = (
        replace(
            data,
            execution=replace(
                data.execution,
                evidence=replace(ca.EVIDENCE, provider=provider, dataset_id=source.dataset_id),
                verification_reference="https://example.invalid/caller-assertion-not-verification",
            ),
        )
        if with_contract
        else None
    )

    def forbidden(*args, **kwargs):
        pytest.fail("rejection must precede ledger, strategy construction or callback")

    monkeypatch.setattr(engine, "Portfolio", forbidden)
    monkeypatch.setattr(research, "StrategyAdapter", forbidden)
    with pytest.raises(BacktestError, match="no independently approved|requires a complete"):
        if entry == "engine":
            BacktestEngine().run(frames, source, ca.START, ca.END, forbidden, corporate_data=data)
        else:
            research.run_research(
                frames,
                source,
                research.ResearchWindow(ca.START, ca.END),
                research.ResearchSpec(FixedTarget()),
                corporate_data=data,
            )


@pytest.mark.parametrize("entry", ["engine", "research"])
def test_historical_contract_checks_are_not_skipped(entry):
    import test_corporate_actions as ca
    from test_research import FixedTarget

    from alphaforge.strategies.research import ResearchSpec, ResearchWindow, run_research

    frames = {"SPY": ca.frame()}
    data = ca.contract(frames)
    frames["SPY"].loc[0, "volume"] += 1
    with pytest.raises(BacktestError, match="hash mismatch"):
        if entry == "engine":
            BacktestEngine().run(
                frames, ca.SOURCE, ca.START, ca.END, lambda c: (), corporate_data=data
            )
        else:
            run_research(
                frames,
                ca.SOURCE,
                ResearchWindow(ca.START, ca.END),
                ResearchSpec(FixedTarget()),
                corporate_data=data,
            )


@pytest.mark.parametrize(
    "provider,illustrative",
    [
        ("unverified-local-csv", False),
        ("unverified-local-csv", True),
        ("Synthetic", True),
        ("synthetic ", True),
        ("Yahoo", True),
    ],
)
@pytest.mark.parametrize("entry", ["engine", "research"])
def test_synthetic_entry_refuses_inconsistent_sources(provider, illustrative, entry):
    from test_research import FixedTarget

    from alphaforge.strategies.research import ResearchSpec, ResearchWindow, run_synthetic_research

    source = DataSource(provider, "forged-demo-label", PriceBasis.RAW, illustrative)
    with pytest.raises(BacktestError):
        if entry == "engine":
            BacktestEngine().run_synthetic(
                {"SPY": synthetic_frame()},
                source,
                START,
                END,
                lambda c: pytest.fail("unexpected callback"),
            )
        else:
            run_synthetic_research(
                {"SPY": synthetic_frame()},
                source,
                ResearchWindow(START, END),
                ResearchSpec(FixedTarget()),
            )


@pytest.mark.parametrize("basis", [PriceBasis.SPLIT_ADJUSTED, PriceBasis.TOTAL_RETURN])
def test_explicit_synthetic_entry_does_not_allow_adjusted_execution(basis):
    from test_backtesting import SOURCE

    with pytest.raises(BacktestError, match="raw executable"):
        BacktestEngine().run_synthetic(
            {"SPY": synthetic_frame()},
            replace(SOURCE, price_basis=basis),
            START,
            END,
            lambda c: pytest.fail("unexpected callback"),
        )


def test_synthetic_mode_remains_explicit_in_result_and_published_provenance(tmp_path):
    from test_backtesting import SOURCE
    from test_research import FixedTarget

    from alphaforge.strategies.research import (
        ResearchSpec,
        ResearchWindow,
        run_synthetic_research,
        write_research_report,
    )

    result = run_synthetic_research(
        {"SPY": synthetic_frame()},
        SOURCE,
        ResearchWindow(START, END),
        ResearchSpec(FixedTarget()),
    )
    assert result.backtest.source.illustrative is True
    assert result.backtest.trades
    path = write_research_report(result, tmp_path)
    report = json.loads(path.read_text())
    assert report["provenance"]["configuration"]["execution_mode"] == "synthetic_demonstration_only"
    assert report["label"] == "Illustrative synthetic research"
    strategy = json.loads((path.parent / "strategy/summary.json").read_text())
    assert strategy["execution_mode"] == "synthetic_demonstration_only"


@pytest.mark.parametrize("stage", ["files", "rename"])
def test_direct_report_interruption_never_publishes_and_preserves_prior(
    tmp_path, monkeypatch, stage
):
    from pathlib import Path

    from alphaforge.backtesting import reporting

    result = run(events=(dividend(),))
    prior = write_report(result, tmp_path)
    original = {p.name: p.read_bytes() for p in prior.parent.iterdir()}
    original_writer = reporting._write_report

    def broken_writer(*args, **kwargs):
        original_writer(*args, **kwargs)
        raise OSError("injected interruption")

    def broken_rename(*args, **kwargs):
        raise OSError("injected interruption")

    with monkeypatch.context() as patch:
        if stage == "files":
            patch.setattr(reporting, "_write_report", broken_writer)
        else:
            patch.setattr(Path, "rename", broken_rename)
        with pytest.raises(OSError, match="injected interruption"):
            write_report(result, tmp_path)
    assert list(tmp_path.glob("run-*")) == [prior.parent]
    assert len(list(tmp_path.glob(".incomplete-*"))) == 1
    assert {p.name: p.read_bytes() for p in prior.parent.iterdir()} == original
    assert write_report(result, tmp_path).parent != prior.parent


@pytest.mark.parametrize("damage", ["missing", "extra", "link"])
def test_publication_rejects_incomplete_or_unexpected_artifacts(tmp_path, monkeypatch, damage):
    from alphaforge.backtesting import reporting

    original = reporting._write_report

    def damaged_writer(*args, **kwargs):
        original(*args, **kwargs)
        staging = args[1]
        if damage == "missing":
            (staging / "equity.png").unlink()
        elif damage == "extra":
            (staging / "old-run.log").write_text("unrelated artifact")
        else:
            (staging / "outside.txt").symlink_to(tmp_path / "outside.txt")

    monkeypatch.setattr(reporting, "_write_report", damaged_writer)
    with pytest.raises(BacktestError, match="inventory|links"):
        write_report(run(), tmp_path)
    assert not list(tmp_path.glob("run-*"))
    assert not list(tmp_path.glob("*/COMPLETE.json"))


def test_completion_manifest_inventory_and_hashes_cover_exact_run(tmp_path):
    import hashlib

    result = run(events=(dividend(),))
    # Legacy root artifacts are preserved but never included in the new run.
    (tmp_path / "old.png").write_bytes(b"old image")
    (tmp_path / "old.log").write_text("old run")
    path = write_report(result, tmp_path)
    manifest = json.loads((path.parent / "COMPLETE.json").read_text())
    expected = {
        "summary.json",
        "orders.json",
        "trades.json",
        "snapshots.json",
        "events.json",
        "equity.csv",
        "equity.png",
        "corporate_actions.json",
    }
    assert set(manifest["expected_artifacts"]) == expected == set(manifest["artifacts_sha256"])
    assert {p.name for p in path.parent.iterdir()} == expected | {"COMPLETE.json"}
    assert path.parent.name == "run-" + manifest["run_id"]
    for name, digest in manifest["artifacts_sha256"].items():
        assert hashlib.sha256((path.parent / name).read_bytes()).hexdigest() == digest
    assert (tmp_path / "old.png").read_bytes() == b"old image"
    assert (tmp_path / "old.log").read_text() == "old run"


def test_report_publication_cannot_promote_a_result_to_unverified_history(tmp_path):
    from test_research import FixedTarget, research

    from alphaforge.strategies.research import write_research_report

    source = DataSource("unverified-local-csv", "unverified", PriceBasis.RAW, False)
    result = run()
    with pytest.raises(BacktestError):
        write_report(replace(result, source=source), tmp_path / "backtest")
    experiment = research(FixedTarget())
    with pytest.raises(BacktestError):
        write_research_report(
            replace(experiment, backtest=replace(experiment.backtest, source=source)),
            tmp_path / "research",
        )
    assert not list(tmp_path.iterdir())
