"""Synthetic config and offline-entry tests; no brokerage data or network."""

import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from alphaforge.ibkr.execution_evidence import NativeContract
from alphaforge.ibkr.live_quote_probe import Endpoint, ProbeConfig, source_digest


def sample() -> ProbeConfig:
    return ProbeConfig(
        "DU1234567", 19517, NativeContract(756733, "SPY", "STK", "USD", "SMART", "ARCA", ""), 1
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"account": "U1234567"},
        {"account": "DU"},
        {"client_id": 0},
        {"client_id": True},
        {"endpoint": Endpoint(port=7496)},
        {"endpoint": Endpoint(host="localhost")},
        {"observation_seconds": 0},
        {"observation_seconds": 16},
        {"observation_seconds": True},
        *[
            {"contract": replace(sample().contract, **c)}
            for c in (
                {"symbol": "QQQ"},
                {"security_type": "OPT"},
                {"currency": "EUR"},
                {"exchange": "NYSE"},
                {"primary_exchange": "NASDAQ"},
                {"con_id": 0},
                {"multiplier": "100"},
            )
        ],
    ],
)
def test_fixed_scope_rejects(changes):
    with pytest.raises(ValueError):
        replace(sample(), **changes).validate()


def test_valid_scope_and_source_inventory(tmp_path):
    sample().validate()
    for name in ("src/a.py", "tools/b.py", "uv.lock", "pyproject.toml"):
        p = tmp_path / name
        p.parent.mkdir(exist_ok=True)
        p.write_text("synthetic")
    before = source_digest(tmp_path)
    (tmp_path / "src/new.py").write_text("synthetic addition")
    assert source_digest(tmp_path) != before


@pytest.mark.parametrize("args", [[], ["--describe"]])
def test_default_launcher_offline_under_socket_denial(args):
    root = Path(__file__).resolve().parents[1]
    script = """
import runpy, sys
def deny(event, args):
    if event.startswith('socket.'):
        raise PermissionError('socket denied')
sys.addaudithook(deny)
sys.argv = ['tools/ibkr_spy_live_quote_once.py'] + ARGS
runpy.run_path(sys.argv[0], run_name='__main__')
""".replace("ARGS", repr(args))
    result = subprocess.run(
        [sys.executable, "-I", "-c", script], cwd=root, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["default"] == "OFFLINE_NO_NETWORK"
    assert data["broker_connected"] is False and data["execution_authorized"] is False
