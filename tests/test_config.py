"""Configuration validation tests; no market observations or network access."""

from datetime import datetime
from pathlib import Path

import pytest

from alphaforge.config import load_config

TOML = """[data]
symbols = ["SPY", "QQQ"]
start = "2024-01-01"
end = "2024-02-01"
root = "data"
provider = "yfinance"
refresh = "full"
[plot]
output = "reports/comparison.png"
"""


def write_config(tmp_path, text=TOML):
    path = tmp_path / "configs" / "test.toml"
    path.parent.mkdir()
    path.write_text(text)
    return path


def test_configuration_paths_are_independent_of_working_directory(tmp_path, monkeypatch):
    path = write_config(tmp_path)
    monkeypatch.chdir(Path("/tmp"))
    config = load_config(path)
    assert config.symbols == ("SPY", "QQQ")
    assert config.root == tmp_path / "data"
    assert config.plot_output == tmp_path / "reports" / "comparison.png"


@pytest.mark.parametrize(
    "old,new",
    [
        ('["SPY", "QQQ"]', "[]"),
        ('["SPY", "QQQ"]', '["SPY", "SPY"]'),
        ('["SPY", "QQQ"]', '["spy"]'),
        ('["SPY", "QQQ"]', '["../SPY"]'),
        ('["SPY", "QQQ"]', "[123]"),
        ('end = "2024-02-01"', 'end = "2024-01-01"'),
        ('start = "2024-01-01"', 'start = "invalid"'),
        ('provider = "yfinance"', 'provider = "live_broker"'),
        ('refresh = "full"', 'refresh = "incremental"'),
    ],
)
def test_invalid_configuration_is_rejected(tmp_path, old, new):
    with pytest.raises(ValueError):
        load_config(write_config(tmp_path, TOML.replace(old, new)))


def test_rolling_configuration_resolves_once_to_completed_session(tmp_path):
    config = load_config(
        write_config(tmp_path, TOML.replace('end = "2024-02-01"', 'end = "latest_completed"')),
        now=datetime.fromisoformat("2026-11-06T20:00:00+00:00"),
    )
    assert config.end == "2026-11-06"
    assert config.end_policy == "latest_completed"
    assert config.resolved_at_utc == "2026-11-06T20:00:00+00:00"
