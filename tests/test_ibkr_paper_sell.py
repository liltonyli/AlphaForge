"""Entirely synthetic SELL V1 evidence, calendar, durable declaration and stop tests."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from threading import Event
from types import SimpleNamespace

import pytest

import alphaforge.ibkr.paper_sell as sell
from alphaforge.ibkr.paper_buy import OwnerApproval, RuntimeBinding, digest
from alphaforge.ibkr.paper_functional_acceptance import require_rth, rth_close
from alphaforge.ibkr.paper_sell import SellProposal, SellSlot, Snapshot, assess
from alphaforge.ibkr.paper_sell_history import BuyLink, confirmation

T = datetime(2026, 11, 24, 18, 15, tzinfo=UTC)
LINK = BuyLink(
    "DU123456",
    17,
    "a" * 32,
    "b" * 32,
    42,
    D(720),
    D(5),
    "c" * 64,
    "d" * 64,
    "e" * 64,
    "fictional.execution.01",
    "fictional-order",
    "fictional-broker",
    D("-1.01"),
)
P = SellProposal(LINK.account, 17, "1" * 32, "2" * 32, D(720), D(5))
SNAP = Snapshot(P.account, 17, P.session, D(1), (), D(2000), D("719.99"), D(720), T, T, "f" * 64)


def xml(account=LINK.account, ref=LINK.order_ref):
    return (
        '<FlexQueryResponse type="TCF"><FlexStatements count="1">'
        f'<FlexStatement accountId="{account}" fromDate="20261124" toDate="20261124">'
        f'<TradeConfirms><TradeConfirm accountId="{account}" orderReference="{ref}" '
        'conid="756733" symbol="SPY" buySell="BUY" quantity="1" price="718.33" currency="USD" '
        'dateTime="20261124;131225" tradeDate="20261124" isAPIOrder="Y" '
        'orderID="fictional-order" brokerageOrderID="fictional-broker" '
        'execID="fictional.execution.01" commission="-1.01" commissionCurrency="USD" '
        'exchange="SMART"/></TradeConfirms></FlexStatement></FlexStatements></FlexQueryResponse>'
    ).encode()


def test_external_execution_is_historical_only():
    row = confirmation(xml())
    assert row["price"] == "718.33" and "sell_authorized" not in row
    assert assess(P, LINK, SNAP, D(0), T)["available_before_this_sell"] == 1


@pytest.mark.parametrize(
    "old,new",
    [
        (b"756733", b"123"),
        (b'quantity="1"', b'quantity="2"'),
        (b'currency="USD"', b'currency="EUR"'),
        (b'BUY"', b'SELL"'),
        (b"718.33", b"718.34"),
        (b'isAPIOrder="Y"', b'isAPIOrder="N"'),
        (b'.01"', b'.02"'),
        (b'commission="-1.01"', b'commission="NaN"'),
        (b"<TradeConfirms>", b"<TradeConfirms><TradeConfirm/>"),
        (b"<FlexQueryResponse", b"<!DOCTYPE x><FlexQueryResponse"),
    ],
)
def test_xml_no_ambiguous_corrected_or_other_trade(old, new):
    with pytest.raises(ValueError):
        confirmation(xml().replace(old, new))


@pytest.mark.parametrize(
    "snap,p,held",
    [
        ({"position": D(0)}, {}, D(0)),
        ({"position": D(".5")}, {}, D(0)),
        ({"open_order_ids": (7,)}, {}, D(0)),
        ({}, {}, D(1)),
        ({}, {}, D("NaN")),
        ({"ask": D(1)}, {}, D(0)),
        ({"account": "U1"}, {}, D(0)),
        ({"client_id": 2}, {}, D(0)),
        ({"session": "other"}, {}, D(0)),
        ({"available_funds": D(726)}, {}, D(0)),
        ({}, {"limit": D(600)}, D(0)),
        ({}, {"limit": D(2001)}, D(0)),
        ({}, {"key": LINK.order_ref}, D(0)),
        ({}, {"session": LINK.session}, D(0)),
    ],
)
def test_inventory_fresh_identity_and_risk_denials(snap, p, held):
    with pytest.raises(ValueError):
        assess(replace(P, **p), LINK, replace(SNAP, **snap), held, T)


@pytest.mark.parametrize(
    "time,allowed",
    [
        ("2026-11-26T17:00:00+00:00", False),
        ("2026-11-27T17:59:59+00:00", True),
        ("2026-11-27T18:00:00+00:00", False),
        ("2026-11-24T14:29:59+00:00", False),
    ],
)
def test_xnys_sessions(time, allowed):
    t = datetime.fromisoformat(time)
    snap = replace(SNAP, started_at=t, quote_at=t)
    if allowed:
        assert assess(P, LINK, snap, D(0), t)
    else:
        with pytest.raises(ValueError):
            assess(P, LINK, snap, D(0), t)


def test_quote_expiry():
    with pytest.raises(ValueError, match="stale"):
        assess(P, LINK, SNAP, D(0), T + timedelta(seconds=30))


@pytest.mark.parametrize("close", ["2026-11-24T21:00:00+00:00", "2026-11-27T18:00:00+00:00"])
def test_exact_exclusive_session_close(close):
    end = datetime.fromisoformat(close)
    just_before = end - timedelta(microseconds=1)
    assert rth_close(just_before) == end
    assert require_rth(just_before) is None
    with pytest.raises(ValueError, match="rth_required"):
        rth_close(end)


@pytest.fixture
def declared_slot(tmp_path, monkeypatch):
    clock = [T, 0]
    monkeypatch.setattr(sell, "datetime", SimpleNamespace(now=lambda tz: clock[0]))
    monkeypatch.setattr(sell, "monotonic_ns", lambda: clock[1])
    binding = RuntimeBinding(
        P.account, P.client_id, P.session, "a" * 32, "d" * 64, "e" * 64, "PAPER"
    )
    slot = SellSlot(tmp_path, P, LINK, binding)
    try:
        expires = T + timedelta(seconds=5)
        review = {"proposal": {"key": P.key}, "expires_at": expires}
        slot.approve(review, OwnerApproval(digest(review), T, expires))
        slot.declare(review)
        yield slot, clock
    finally:
        slot.close()


@pytest.mark.parametrize("expired_clock", ["utc", "monotonic"])
def test_deadline_resampled_after_each_short_write_probe(declared_slot, expired_clock):
    slot, clock = declared_slot
    writes = []
    with slot.physical_write(lambda: None):
        writes.append(b"a")

    def final_ingress_probe():
        # Both clocks remain within the allowed drift. Exactly one reaches expiry.
        clock[:] = [
            T + timedelta(microseconds=5_000_000 - int(expired_clock == "monotonic")),
            5_000_000_000 - int(expired_clock == "utc"),
        ]

    with (
        pytest.raises(ValueError, match="approval_expired"),
        slot.physical_write(final_ingress_probe),
    ):
        writes.append(b"b")
    assert writes == [b"a"]


def test_physical_stop_serializes_with_short_writes(declared_slot, monkeypatch):
    slot, _ = declared_slot
    admitted, release, fenced = Event(), Event(), Event()
    original_fence = slot.control.fence

    def fence():
        original_fence()
        fenced.set()

    monkeypatch.setattr(slot.control, "fence", fence)

    def chunk():
        with slot.physical_write(lambda: None):
            admitted.set()
            assert release.wait(2)

    with ThreadPoolExecutor(3) as pool:
        write = pool.submit(chunk)
        assert admitted.wait(2)
        stop = pool.submit(slot.stop)
        try:
            assert fenced.wait(2) and not stop.done()
            queued_write = pool.submit(chunk)
        finally:
            release.set()
        write.result()
        stop.result()
        with pytest.raises(ValueError, match="sell_killed"):
            queued_write.result()
    assert not slot.control.rearm(slot.control.status[0])


def test_launcher_default_pins_and_controlling_terminal(monkeypatch, capsys):
    import errno
    import importlib.util
    import json
    import os
    import sys
    from contextlib import nullcontext
    from pathlib import Path

    import alphaforge.ibkr.paper_buy_workflow as workflow
    import alphaforge.ibkr.paper_sell_runtime as runtime
    import alphaforge.ibkr.sdk_source as sdk_source
    from alphaforge.ibkr.activation_io import OperatorTerminal

    launcher_path = Path(__file__).resolve().parents[1] / "tools/ibkr_paper_sell_once.py"
    spec = importlib.util.spec_from_file_location("sell_launcher_under_test", launcher_path)
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)

    def forbidden(*args):
        pytest.fail("launcher reached state, TTY, or SDK before admission")

    monkeypatch.setattr(runtime, "sell_root", forbidden)
    monkeypatch.setattr(sdk_source, "stage_sdk", forbidden)
    with monkeypatch.context() as patch:
        patch.setattr(OperatorTerminal, "__init__", forbidden)
        for mode in ([], ["--describe"]):
            assert launcher.main(mode) == 0
            report = json.loads(capsys.readouterr().out)
            assert report["default"] == "DISABLED"
            assert report["sell_authorized"] is report["broker_connected"] is False
        for option in (
            "--root",
            "--approve",
            "--fake",
            "--approval-file",
            "--approved-source-sha256",
        ):
            with pytest.raises(SystemExit):
                launcher.main([option, "forbidden"])
    pins = [
        "--approved-source-sha256",
        report["source_sha256"],
        "--original-xml-sha256",
        "b" * 64,
        "--preserved-buy-sha256",
        "c" * 64,
    ]
    execute = ["--execute-once"]
    if not (sys.flags.isolated and sys.version_info[:3] == (3, 12, 16)):
        with pytest.raises(ValueError, match="sell_isolated_python"):
            launcher.main(execute + pins)
        return
    for index in (0, 2, 4):
        with pytest.raises(ValueError, match="sell_pins_required"):
            launcher.main(execute + pins[:index] + pins[index + 2 :])
        bad = pins.copy()
        bad[index + 1] = "G" * 64
        with pytest.raises(ValueError, match="sell_pins_required"):
            launcher.main(execute + bad)
    with pytest.raises(ValueError, match="sell_source_changed"):
        launcher.main(execute + [pins[0], "f" * 64] + pins[2:])

    # A detached process with valid pins must stop at /dev/tty before touching any slot.
    monkeypatch.setattr(workflow, "default_sdk_source", lambda: None)
    monkeypatch.setattr(sdk_source, "stage_sdk", lambda _: nullcontext(None))
    pid = os.fork()
    if pid == 0:
        result = 91
        try:
            os.setsid()
            launcher.main(execute + pins)
        except OSError as error:
            if error.errno == errno.ENXIO:
                result = 0
        finally:
            os._exit(result)
    _, status = os.waitpid(pid, 0)
    assert os.waitstatus_to_exitcode(status) == 0
