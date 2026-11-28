"""Isolated 1052.1/FakeSocket tests; the SDK verifier installs Python socket denial."""

import importlib
import importlib.util
import socket
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest

from alphaforge.ibkr import active_order_observer as ao
from alphaforge.ibkr import runtime_lease
from alphaforge.ibkr.synthetic_peer import FakeSocket

ACCOUNT = "DU1234567"


def frame(code, name, **kwargs):
    cls = getattr(importlib.import_module(f"ibapi.protobuf.{name}_pb2"), name)
    return FakeSocket.framed(code.to_bytes(4, "big") + cls(**kwargs).SerializeToString())


def account(value=ACCOUNT):
    return frame(215, "ManagedAccounts", accountsList=value)


def order(*, oid=12, cid=17, perm=9001, qty="3", acct=ACCOUNT, state="Submitted", **extra):
    return frame(
        205,
        "OpenOrder",
        orderId=oid,
        contract=dict(
            conId=756733,
            symbol="SPY",
            secType="STK",
            currency="USD",
            exchange="SMART",
            primaryExch="ARCA",
        ),
        order=dict(
            orderId=oid,
            account=acct,
            clientId=cid,
            permId=perm,
            totalQuantity=qty,
            parentId=0,
            **extra,
        ),
        orderState=dict(status=state),
    )


def status(*, oid=12, cid=17, perm=9001, qty="3", state="Submitted"):
    return frame(
        203,
        "OrderStatus",
        orderId=oid,
        clientId=cid,
        permId=perm,
        status=state,
        filled="0",
        remaining=qty,
        avgFillPrice=0.0,
        lastFillPrice=0.0,
        mktCapPrice=0.0,
        parentId=0,
        whyHeld="",
    )


@pytest.fixture
def rig(request, monkeypatch, tmp_path):
    try:
        sdk = request.getfixturevalue("pinned_readiness_sdk")
    except pytest.FixtureLookupError:
        pytest.skip("Run the pinned SDK verifier under OS network denial")
    with pytest.raises(PermissionError):
        socket.socket()
    monkeypatch.setattr(runtime_lease, "LEASE_ROOT", tmp_path / "observer-leases")
    data = SimpleNamespace(
        boot=frame(209, "NextValidId", orderId=41) + account(),
        end=frame(253, "OpenOrdersEnd"),
        sdk=sdk,
    )
    data.body = data.end
    peer = FakeSocket(226, reply=lambda _, code: data.boot if code == 271 else data.body)
    data.peer = peer
    data.scope = ao.ObserverScope(ACCOUNT, 19)
    data.activation = SimpleNamespace(open_socket=lambda: peer, authorized_io=nullcontext)
    data.run = lambda: ao._observe(data.scope, sdk, data.activation, timeout_ns=700_000_000)
    return data


@pytest.mark.parametrize(
    "acct,cid",
    [("U12345", 1), (ACCOUNT, 0), (ACCOUNT, -1), (ACCOUNT, True), (ACCOUNT + ",DU123", 2)],
)
def test_invalid_identity(acct, cid):
    with pytest.raises(ValueError):
        ao.ObserverScope(acct, cid)


def launcher():
    path = Path(__file__).resolve().parents[1] / "tools" / "ibkr_active_orders_once.py"
    spec = importlib.util.spec_from_file_location("observer_cli", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_disabled(capsys, monkeypatch):
    cli = launcher()
    monkeypatch.setattr(cli, "stage_sdk", lambda *_: pytest.fail("unexpected SDK activation"))
    assert cli.main([]) == 0
    assert '"transport": "DISABLED"' in capsys.readouterr().out
    with pytest.raises(ValueError):
        cli.main(["--observe-once", "--client-id", "19"])


def test_exact_empty(rig):
    result = rig.run()
    assert result["OBSERVED_ACTIVE_ORDERS"] == 0
    assert result["ACCOUNT_WIDE_ORDER_COVERAGE"] == "UNVERIFIED"
    assert set(result) == {
        "OBSERVED_ACTIVE_ORDERS",
        "ACCOUNT_WIDE_ORDER_COVERAGE",
        "coverage_limits",
    }
    assert rig.peer.frames == [("hello", ao.HELLO), (271, b"\x08\x13"), (216, b"")]
    assert rig.peer.closed and rig.peer.endpoint == ("127.0.0.1", 7497)


def test_reordered_exact_repeats_multiple_clients(rig):
    rig.boot = account() + account() + frame(209, "NextValidId", orderId=41)
    rig.body = (
        status()
        + status()
        + order()
        + order()
        + order(cid=21, perm=9002)
        + status(cid=21, perm=9002)
        + rig.end
    )
    assert rig.run()["OBSERVED_ACTIVE_ORDERS"] == 2


@pytest.mark.parametrize(
    "bad",
    [
        "missing_end",
        "status_only",
        "open_only",
        "unknown",
        "unknown_callback",
        "account",
        "allocation",
        "status_conflict",
        "quantity_conflict",
        "duplicate_changed",
        "perm_collision",
        "terminal",
        "end_twice",
        "tail",
        "early_end",
        "boot_account",
        "boot_multi",
        "end_unknown_field",
        "missing_id",
        "missing_pair",
        "broker_error",
        "bad_version",
        "partial_eof",
    ],
)
def test_refused_without_count_or_retry(rig, bad, monkeypatch):
    if bad == "missing_end":
        rig.body = b""
    elif bad in {
        "status_only",
        "open_only",
        "unknown",
        "account",
        "allocation",
        "status_conflict",
        "quantity_conflict",
        "duplicate_changed",
        "perm_collision",
        "terminal",
    }:
        rig.body = {
            "status_only": status(),
            "open_only": order(),
            "unknown": frame(262, "PositionEnd"),
            "account": order(acct="DU999"),
            "allocation": order(clearingAccount="DU999"),
            "status_conflict": status() + order(state="PreSubmitted"),
            "quantity_conflict": order(qty="4") + status(),
            "duplicate_changed": order() + order(action="BUY") + status(),
            "perm_collision": order() + order(cid=20),
            "terminal": order(state="Filled") + status(state="Filled"),
        }[bad] + rig.end
    elif bad in {"end_twice", "tail"}:
        rig.peer.fragment = 4096
        rig.body = rig.end + (rig.end if bad == "end_twice" else b"\0")
    elif bad == "early_end":
        rig.boot += rig.end
    elif bad in {"boot_account", "boot_multi"}:
        rig.boot = account("U123" if bad == "boot_account" else ACCOUNT + ",DU999")
    elif bad == "end_unknown_field":
        rig.body = FakeSocket.framed(bytes.fromhex("000000fd0801"))
    elif bad == "missing_id":
        rig.boot = account() + frame(209, "NextValidId")
    elif bad == "broker_error":
        rig.boot += frame(
            204, "ErrorMessage", id=-1, errorTime=1, errorCode=999, errorMsg="synthetic"
        )
    elif bad in {"unknown_callback", "missing_pair"}:
        method = (
            (lambda self, payload: self.wrapper.tickPrice())
            if bad == "unknown_callback"
            else (lambda self, payload: self.wrapper.openOrderEnd())
        )
        monkeypatch.setattr(rig.sdk.decoder, "processOpenOrdersEndMsgProtoBuf", method)
    elif bad == "bad_version":
        rig.peer.version = 200
    elif bad == "partial_eof":
        rig.body = b"\0\0"
        recv = rig.peer.recv

        def truncate(size):
            if rig.peer.frames[-1][0] == 216 and not rig.peer.inbound:
                return b""
            return recv(size)

        monkeypatch.setattr(rig.peer, "recv", truncate)
    with pytest.raises(ValueError):
        rig.run()
    assert rig.peer.closed
    assert [code for code, _ in rig.peer.frames].count(216) <= 1
    if bad in {"boot_account", "boot_multi", "early_end", "bad_version"}:
        assert 216 not in dict(rig.peer.frames)


@pytest.mark.parametrize(
    "method",
    [
        "placeOrder",
        "cancelOrder",
        "reqOpenOrders",
        "reqAutoOpenOrders",
        "reqGlobalCancel",
        "reqPositions",
        "reqAccountSummary",
    ],
)
def test_sdk_call_denied(rig, monkeypatch, method):
    def injected(self):
        getattr(self, method)()

    monkeypatch.setattr(rig.sdk.client, "reqAllOpenOrders", injected)
    with pytest.raises(ValueError):
        rig.run()
    assert [code for code, _ in rig.peer.frames] == ["hello", 271] and rig.peer.closed


@pytest.mark.parametrize("mutation", ["replace", "append", "duplicate", "prefix", "start", "hello"])
def test_physical_gate_independent_of_expect_and_sdk(rig, monkeypatch, mutation):
    original = ao._Connection.sendMsg

    def send(conn, packet):
        if mutation == "hello" and not conn.writes:
            return original(conn, packet + b"x")
        pending = conn._pending
        if pending and pending[0] == ("startApi" if mutation == "start" else ao.QUERY):
            if mutation == "duplicate":
                original(conn, packet)
            fake = bytes.fromhex("00000004 000000cb")
            wrong = {
                "replace": fake,
                "append": packet + fake,
                "duplicate": packet,
                "prefix": packet[:-1],
                "start": packet[:-1] + b"\x00",
            }.get(mutation, packet)
            conn._pending = pending[0], wrong
            return original(conn, wrong)
        return original(conn, packet)

    monkeypatch.setattr(ao._Connection, "sendMsg", send)
    with pytest.raises(ValueError):
        rig.run()
    codes = [code for code, _ in rig.peer.frames]
    assert codes == {"hello": [], "start": ["hello"], "duplicate": ["hello", 271, 216]}.get(
        mutation, ["hello", 271]
    )
    assert rig.peer.closed


def test_interruption_closes_fences_and_releases_own_lease(rig, monkeypatch):
    def stop(events, packet):
        raise KeyboardInterrupt

    monkeypatch.setattr(ao._Callbacks, "decode", stop)
    with pytest.raises(KeyboardInterrupt):
        rig.run()
    assert rig.peer.closed and 216 not in dict(rig.peer.frames)
    with runtime_lease.LocalClientLease(19) as lease:
        lease.check()


@pytest.mark.parametrize("mistake", ["wrong_payload", "wrong_id", "classic", "again"])
def test_encoder_faults_latch(rig, monkeypatch, mistake):
    def encoder(self):
        if mistake == "classic":
            self.sendMsg(16, "1\0")
        else:
            self.sendMsgProtoBuf(
                203 if mistake == "wrong_id" else 216, b"x" if mistake == "wrong_payload" else b""
            )
            if mistake == "again":
                self.sendMsgProtoBuf(216, b"")

    monkeypatch.setattr(rig.sdk.client, "reqAllOpenOrders", encoder)
    with pytest.raises(ValueError):
        rig.run()
    assert [code for code, _ in rig.peer.frames] == ["hello", 271] + (
        [216] if mistake == "again" else []
    )
    assert rig.peer.closed


@pytest.mark.parametrize("outcome", ["approved", "refused", "wrong-source", "stop"])
def test_foreground_entry_with_fake_io(rig, monkeypatch, capsys, outcome):
    import signal

    cli = launcher()

    class Terminal:
        def read(self, prompt, **kwargs):
            if prompt.startswith("Enter "):
                return ACCOUNT
            if outcome == "stop":
                signal.raise_signal(signal.SIGTERM)
            return prompt.split("Type ")[1].strip() if outcome == "approved" else "no"

        def close(self):
            pass

    monkeypatch.setattr(cli, "OperatorTerminal", Terminal)
    monkeypatch.setattr(cli, "stage_sdk", lambda _: nullcontext(rig.sdk))
    monkeypatch.setattr(cli._ProbeActivation, "open_socket", lambda act: rig.peer)
    pin = cli.source_digest(cli.ROOT) if outcome != "wrong-source" else "0" * 64
    argv = ["--observe-once", "--approved-source-sha256", pin, "--client-id", "19"]
    if outcome == "approved":
        assert cli.main(argv) == 0
        output = capsys.readouterr().out
        assert '"OBSERVED_ACTIVE_ORDERS": 0' in output and ACCOUNT not in output
        assert rig.peer.closed
    else:
        with pytest.raises(KeyboardInterrupt if outcome == "stop" else ValueError):
            cli.main(argv)
        assert rig.peer.endpoint is None
