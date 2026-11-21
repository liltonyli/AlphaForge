"""SDK-independent synthetic scope and new-process offline launcher checks."""

import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from alphaforge.ibkr.cash_readonly import CashConfig
from alphaforge.ibkr.live_quote_probe import Endpoint

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "changes",
    [
        {"account": "U000001"},
        {"account": "DU"},
        {"account": "DUprivate text"},
        {"client_id": True},
        {"client_id": 0},
        {"client_id": 2**31},
        {"endpoint": Endpoint(port=7496)},
        {"endpoint": Endpoint(host="localhost")},
    ],
)
def test_closed_cash_scope(changes):
    with pytest.raises(ValueError):
        replace(CashConfig("DU0000001", 70001), **changes).validate()


@pytest.mark.parametrize(
    "args,code",
    [
        ([], 0),
        (["--describe"], 0),
        (["--observe"], 1),
        (["--observe", "--describe"], 2),
        (["--execute"], 2),
        (["--approve"], 2),
        (["--approve", "0" * 64], 2),
        (["--obs"], 2),
        (["--fake"], 2),
        (["--evidence-root", "/synthetic-only"], 2),
        (["--observe", "--approved-source-sha256", "0" * 64], 1),
    ],
)
def test_new_process_default_and_arguments_cannot_reach_io(args, code):
    script = """
import os, runpy, sys

def deny(event, args):
    if event.startswith("socket."):
        raise AssertionError("Unexpected network")
    if event == "open":
        path, mode, flags = args
        if path == "/dev/tty" or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT):
            raise AssertionError("Unexpected writable or terminal I/O")
    if event in {"os.mkdir", "os.remove", "os.rename"}:
        raise AssertionError("Unexpected filesystem mutation")
    if event == "import" and (args[0] == "ibapi" or args[0].startswith("ibapi.")):
        raise AssertionError("Unexpected SDK import")
sys.dont_write_bytecode = True
sys.addaudithook(deny)
sys.argv = ["tools/ibkr_cash_readonly_once.py"] + ARGS
runpy.run_path(sys.argv[0], run_name="__main__")
""".replace("ARGS", repr(args))
    child = subprocess.run(
        [sys.executable, "-I", "-c", script], cwd=ROOT, capture_output=True, text=True
    )
    assert child.returncode == code, child.stderr
    if code == 0:
        result = json.loads(child.stdout)
        assert result["default"] == "OFFLINE_NO_NETWORK"
        assert result["broker_connected"] is False
        assert result["execution_authorized"] is False
    assert "Unexpected" not in child.stderr
