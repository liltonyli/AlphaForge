"""A producer publication in the working directory never becomes a V0.2 input."""

import json
import sys
from datetime import timedelta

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
from dashboard.backend import server
from dashboard.backend.safeio import sha

from .conftest import NOW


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


@pytest.mark.parametrize("forged", [False, True], ids=["complete", "forged-rehashed"])
def test_api_ignores_publications(publication, forged, monkeypatch):
    if forged:
        signals = publication / "signals.json"
        signals.write_text("[]")
        marker = publication / "COMPLETE.json"
        manifest = json.loads(marker.read_bytes())
        manifest["artifacts_sha256"]["signals.json"] = sha(signals.read_bytes())
        marker.write_text(json.dumps(manifest))

    monkeypatch.chdir(publication)
    monkeypatch.setattr(server, "utc_now", lambda: NOW)
    config = server.Config(frontend=publication)

    def forbidden(*args, **kwargs):
        pytest.fail("An API adapter attempted filesystem access")

    with monkeypatch.context() as guard:
        for name in ("os.open", "os.scandir", "os.listdir", "io.open", "builtins.open"):
            guard.setattr(name, forbidden)
        assert server.research(config) == {
            "schema_version": 1,
            "read_at": NOW.isoformat(),
            "availability": "UNAVAILABLE",
            "reason_codes": ["NO_SOURCE_CONFIGURED"],
            "runs": [],
        }
        assert "research" not in server.dashboard(config)
        assert server.health(config)["research"] == "UNAVAILABLE"


def test_retired_reader_configuration_is_rejected(tmp_path, monkeypatch):
    with pytest.raises(TypeError):
        server.Config(research_runs=(tmp_path,))
    monkeypatch.setattr(sys, "argv", ["server", "--research-run", str(tmp_path)])
    with pytest.raises(SystemExit) as failure:
        server.main()
    assert failure.value.code == 2
