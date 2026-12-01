"""Isolated 1052.1/FakeSocket tests; the SDK verifier installs Python socket denial."""

import importlib
import importlib.util
import json
import os
import socket
from contextlib import nullcontext
from pathlib import Path
from threading import Event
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


def order(
    *, oid=12, cid=17, perm=9001, qty="3", acct=ACCOUNT, state="Submitted", details=None, **extra
):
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
        orderState=dict(status=state, **(details or {})),
    )


def status(*, oid=12, cid=17, perm=9001, qty="3", state="Submitted", filled="0", avg=0.0):
    return frame(
        203,
        "OrderStatus",
        orderId=oid,
        clientId=cid,
        permId=perm,
        status=state,
        filled=filled,
        remaining=qty,
        avgFillPrice=avg,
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
    with pytest.raises(ValueError, match="observer_disabled"):
        cli.main(["--save-private-original", "session.json"])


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


def test_all_six_native_callback_pairs_preserve_success(rig):
    rig.boot = (
        account()
        + frame(204, "ErrorMessage", id=-1, errorTime=1, errorCode=2106, errorMsg="synthetic")
        + frame(209, "NextValidId", orderId=41)
    )
    rig.body = status() + order() + rig.end
    result = rig.run()
    assert result["OBSERVED_ACTIVE_ORDERS"] == 1
    assert set(result) == {
        "OBSERVED_ACTIVE_ORDERS",
        "ACCOUNT_WIDE_ORDER_COVERAGE",
        "coverage_limits",
    }
    assert [code for code, _ in rig.peer.frames] == ["hello", 271, 216]
    assert rig.peer.closed


@pytest.mark.parametrize(
    ("failure", "phase", "query", "origin", "decode", "actual", "expected", "shape", "frames"),
    [
        (
            "connect",
            "HANDSHAKE",
            "NOT_STARTED",
            "SDK_LOCAL_ERROR",
            "OUTSIDE",
            "error",
            "NONE",
            "FOUR",
            [],
        ),
        (
            "bad_boot",
            "BEFORE_QUERY",
            "NOT_STARTED",
            "WIRE_DISPATCH",
            "ACTIVE",
            "error",
            "nextValidIdProtoBuf",
            "FOUR",
            ["hello", 271],
        ),
        (
            "partial",
            "QUERY_SEND",
            "UNCERTAIN",
            "SDK_LOCAL_ERROR",
            "OUTSIDE",
            "error",
            "NONE",
            "FOUR",
            ["hello", 271],
        ),
        (
            "bad_body",
            "AFTER_QUERY",
            "COMPLETE",
            "WIRE_DISPATCH",
            "ACTIVE",
            "error",
            "openOrdersEndProtoBuf",
            "FOUR",
            ["hello", 271, 216],
        ),
        (
            "wire_error",
            "BEFORE_QUERY",
            "NOT_STARTED",
            "WIRE_DISPATCH",
            "VERIFIED_PAIR",
            "error",
            "error",
            "FIVE",
            ["hello", 271],
        ),
        (
            "unknown",
            "AFTER_QUERY",
            "COMPLETE",
            "WIRE_DISPATCH",
            "ACTIVE",
            "OTHER",
            "openOrdersEndProtoBuf",
            "NONE",
            ["hello", 271, 216],
        ),
        (
            "reordered",
            "AFTER_QUERY",
            "COMPLETE",
            "WIRE_DISPATCH",
            "ACTIVE",
            "openOrderEnd",
            "openOrdersEndProtoBuf",
            "NONE",
            ["hello", 271, 216],
        ),
        (
            "close",
            "CLEANUP",
            "COMPLETE",
            "UNATTRIBUTED",
            "OUTSIDE",
            "NONE",
            "NONE",
            "NONE",
            ["hello", 271, 216],
        ),
    ],
)
def test_public_refusal(
    rig, monkeypatch, capsys, failure, phase, query, origin, decode, actual, expected, shape, frames
):
    private = "PRIVATE_" + ACCOUNT

    def fail(*args):
        raise OSError(private)

    code = "observer_unexpected_callback"
    if failure == "connect":
        monkeypatch.setattr(rig.peer, "connect", fail)
    elif failure in {"bad_boot", "bad_body"}:
        boot = failure == "bad_boot"
        malformed = (209 if boot else 253).to_bytes(4, "big") + b"\x80"
        setattr(rig, "boot" if boot else "body", FakeSocket.framed(malformed))
    elif failure == "partial":
        send = rig.peer.send

        def partial(packet):
            if len(rig.peer.frames) == 2:
                if rig.peer.received:
                    fail()
                return send(packet[:1])
            return send(packet)

        monkeypatch.setattr(rig.peer, "send", partial)
    elif failure == "wire_error":
        rig.boot += frame(204, "ErrorMessage", id=-1, errorTime=1, errorCode=999, errorMsg=private)
        code = "observer_broker_error"
    elif failure == "close":
        close = rig.peer.close

        def fail_after_close():
            close()
            fail()

        monkeypatch.setattr(rig.peer, "close", fail_after_close)
        code = "observer_incomplete_close"
    else:

        def wrong(decoder, payload):
            name = private if failure == "unknown" else "openOrderEnd"
            getattr(decoder.wrapper, name)(private)

        monkeypatch.setattr(rig.sdk.decoder, "processOpenOrdersEndMsgProtoBuf", wrong)

    with pytest.raises(ao.ObserverRefusal) as refused:
        rig.run()
    cleanup = "FAILED" if failure == "close" else "NO_FAILURE_REPORTED"
    branch = {
        "connect": " SDK_ERROR_BRANCH=OTHER",
        "partial": " SDK_ERROR_BRANCH=FAIL_SEND_OORDER",
    }.get(failure, "")
    reason = " CLEANUP_REASON=CLOSE_CALLBACK,SOCKET_FENCE" if failure == "close" else ""
    assert launcher()._refusal_message(refused.value) == (
        f"Observation refused ({code}). phase={phase} query={query} origin={origin} "
        f"decode={decode} actual={actual} expected={expected} error_shape={shape}{branch} "
        f"cleanup={cleanup}{reason}"
    )
    assert capsys.readouterr() == ("", "")
    assert [code for code, _ in rig.peer.frames] == frames and rig.peer.closed


@pytest.mark.parametrize("raises", [True, False])
def test_cleanup_failure_preserves_first_callback_evidence(rig, monkeypatch, raises):
    rig.body = FakeSocket.framed((253).to_bytes(4, "big") + b"\x80")
    close = ao._Boundary.close

    def failed_cleanup(boundary):
        close(boundary)
        if raises:
            raise RuntimeError(ACCOUNT)
        boundary.fail("wire_pending_ingress_at_close")

    monkeypatch.setattr(ao._Boundary, "close", failed_cleanup)
    with pytest.raises(ao.ObserverRefusal) as exc:
        rig.run()
    assert launcher()._refusal_message(exc.value) == (
        "Observation refused (observer_unexpected_callback). phase=AFTER_QUERY query=COMPLETE "
        "origin=WIRE_DISPATCH decode=ACTIVE actual=error expected=openOrdersEndProtoBuf "
        "error_shape=FOUR cleanup=FAILED "
        f"CLEANUP_REASON={'OTHER' if raises else 'RESIDUAL_INGRESS'}"
    )
    assert rig.peer.closed and [code for code, _ in rig.peer.frames] == ["hello", 271, 216]


def test_four_argument_error_in_expected_classic_slot_is_refused(rig, monkeypatch):
    from ibapi.protobuf.ErrorMessage_pb2 import ErrorMessage

    def wrong(decoder, payload):
        decoder.wrapper.errorProtoBuf(ErrorMessage.FromString(payload))
        # A recognized numeric code inside controlled decoding is not a local SDK branch.
        decoder.wrapper.error(-1, 1, 504, ACCOUNT)

    monkeypatch.setattr(rig.sdk.decoder, "processErrorMsgProtoBuf", wrong)
    rig.boot += frame(204, "ErrorMessage", id=-1, errorTime=1, errorCode=2104, errorMsg=ACCOUNT)
    with pytest.raises(ao.ObserverRefusal) as exc:
        rig.run()
    assert launcher()._refusal_message(exc.value) == (
        "Observation refused (observer_unexpected_callback). phase=BEFORE_QUERY query=NOT_STARTED "
        "origin=WIRE_DISPATCH decode=ACTIVE actual=error expected=error error_shape=FOUR "
        "cleanup=NO_FAILURE_REPORTED"
    )
    assert rig.peer.closed and [code for code, _ in rig.peer.frames] == ["hello", 271]


def test_swallowed_duplicate_ack_fences_query(rig, monkeypatch):
    ack = ao._Callbacks.connectAck

    def duplicate(events):
        ack(events)
        with pytest.raises(ao.ObserverRefusal):
            ack(events)

    monkeypatch.setattr(ao._Callbacks, "connectAck", duplicate)
    with pytest.raises(ao.ObserverRefusal, match="observer_connect_ack"):
        rig.run()
    assert rig.peer.closed and [code for code, _ in rig.peer.frames] == ["hello", 271]


@pytest.mark.parametrize("raises", [True, False])
def test_secondary_cleanup_preserves_account_refusal(rig, monkeypatch, raises):
    rig.boot = account("DU999")
    if raises:
        close = ao._Boundary.close

        def fail_close(boundary):
            close(boundary)
            raise RuntimeError(ACCOUNT)

        monkeypatch.setattr(ao._Boundary, "close", fail_close)
    else:
        rig.peer.fragment = 4096
        rig.boot += b"\x00"
    with pytest.raises(ao.ObserverRefusal, match="observer_account_mismatch") as exc:
        rig.run()
    message = launcher()._refusal_message(exc.value)
    assert "phase=BEFORE_QUERY query=NOT_STARTED" in message
    assert message.endswith(
        "cleanup=FAILED CLEANUP_REASON=" + ("OTHER" if raises else "RESIDUAL_INGRESS")
    )
    assert "origin=WIRE_DISPATCH decode=VERIFIED_PAIR actual=managedAccounts" in message
    assert ACCOUNT not in message and "DU999" not in message
    assert rig.peer.closed and [code for code, _ in rig.peer.frames] == ["hello", 271]


def test_private_exception_and_cli_argument_are_redacted(capsys):
    cli = launcher()
    private = "observer_unexpected_callback " + ACCOUNT
    assert (
        cli._refusal_message(ao.ObservationError(private))
        == "Observation stopped before completion."
    )
    with pytest.raises(SystemExit):
        cli.main(["--client-id", private])
    assert capsys.readouterr() == ("", "Observation stopped before completion.\n")


def test_unknown_decoder_failure_with_residual_ingress_reports_cleanup(rig):
    rig.peer.fragment = 4096
    rig.body = status(filled="private-invalid-decimal") + b"\x00"
    with pytest.raises(ao.ObserverRefusal) as exc:
        rig.run()
    assert launcher()._refusal_message(exc.value) == (
        "Observation refused (observer_incomplete_close). phase=CLEANUP query=COMPLETE "
        "origin=UNATTRIBUTED decode=OUTSIDE actual=NONE expected=orderStatus error_shape=NONE "
        "cleanup=FAILED CLEANUP_REASON=RESIDUAL_INGRESS"
    )
    assert rig.peer.closed and [code for code, _ in rig.peer.frames] == ["hello", 271, 216]


def test_primary_refusal_with_missing_close_callback(rig, monkeypatch):
    rig.boot = account("DU999")
    monkeypatch.setattr(ao._Callbacks, "connectionClosed", lambda self: None)
    with pytest.raises(ao.ObserverRefusal, match="observer_account_mismatch") as exc:
        rig.run()
    assert (
        launcher()
        ._refusal_message(exc.value)
        .endswith("cleanup=FAILED CLEANUP_REASON=CLOSE_CALLBACK")
    )
    assert rig.peer.closed and [code for code, _ in rig.peer.frames] == ["hello", 271]


@pytest.fixture
def force_native_query(monkeypatch):
    """Exercise the independent SDK send and cleanup fences with known pending ingress."""

    def invoke(boundary, check_stop):
        check_stop()
        boundary.invoke(ao.QUERY)
        return True

    monkeypatch.setattr(ao._Boundary, "invoke_query_if_idle", invoke)


@pytest.mark.parametrize(
    ("fault", "branch", "reasons"),
    [
        ("buffered", "FAIL_SEND_OORDER", "RESIDUAL_INGRESS"),
        ("eof", "NOT_CONNECTED", "RESIDUAL_INGRESS"),
        ("fence", "NOT_CONNECTED", "CLOSE_CALLBACK,SOCKET_FENCE"),
    ],
)
def test_query_branch_and_cleanup_facts(
    rig, monkeypatch, force_native_query, fault, branch, reasons
):
    from threading import Event

    eof = Event()
    recv = rig.peer.recv
    native_query = rig.sdk.client.reqAllOpenOrders
    rig.peer.fragment = 4096
    if fault != "fence":
        rig.boot += b"\x00"
    rig.peer.fail_close = fault == "fence"
    seen = []

    def controlled_recv(size):
        return b"" if eof.is_set() else recv(size)

    def query(self):
        b = self.wrapper.boundary
        seen.append(b)
        if fault == "eof":
            eof.set()
            b.reader.join(timeout=0.3)
            assert not b.reader.is_alive()
            assert self.connState == self.CONNECTED and not self.isConnected()
        elif fault == "fence":
            self.connState = self.DISCONNECTED
        else:
            assert self.isConnected() and b.connection.has_buffered_bytes
        return native_query(self)

    monkeypatch.setattr(rig.peer, "recv", controlled_recv)
    monkeypatch.setattr(rig.sdk.client, "reqAllOpenOrders", query)
    try:
        with pytest.raises(ao.ObserverRefusal) as exc:
            rig.run()
        assert launcher()._refusal_message(exc.value) == (
            "Observation refused (observer_unexpected_callback). phase=QUERY_SEND "
            "query=NOT_STARTED "
            "origin=SDK_LOCAL_ERROR decode=OUTSIDE actual=error expected=NONE error_shape=FOUR "
            f"SDK_ERROR_BRANCH={branch} cleanup=FAILED CLEANUP_REASON={reasons}"
        )
        (b,) = seen
        assert [code for code, _ in rig.peer.frames] == ["hello", 271]
        assert ao.QUERY not in b.connection.writes and b.reader_joined
        assert b.connection.fenced == (fault != "fence")
        assert (b.lease._fd is None) == (fault != "fence")
    finally:
        if fault == "fence" and seen:
            # Release only this synthetic fixture after verifying the retained lease.
            rig.peer.fail_close = False
            seen[0].connection.disconnect()
            seen[0].lease.close()


@pytest.fixture
def refused_query(rig, monkeypatch, capsys):
    """Exercise the native NOT_CONNECTED branch and capture its first refusal."""
    native_query = rig.sdk.client.reqAllOpenOrders
    invoke = ao._Boundary.invoke
    operations, first = [], []

    def counted_invoke(boundary, operation, args=()):
        operations.append(operation)
        return invoke(boundary, operation, args)

    monkeypatch.setattr(ao._Boundary, "invoke", counted_invoke)

    def observe(before_query=None):
        native_disconnect = rig.sdk.client.disconnect
        disconnect_calls = 0

        def disconnect(self):
            nonlocal disconnect_calls
            disconnect_calls += 1
            return native_disconnect(self)

        def query(self):
            b = self.wrapper.boundary
            if before_query is None:
                self.connState = self.DISCONNECTED
            else:
                before_query(b)
            try:
                return native_query(self)
            except ao.ObserverRefusal as exc:
                first.append((b, exc))
                raise

        monkeypatch.setattr(rig.sdk.client, "reqAllOpenOrders", query)
        monkeypatch.setattr(rig.sdk.client, "disconnect", disconnect)
        with pytest.raises(ao.ObserverRefusal) as exc:
            rig.run()
        ((b, initial),) = first
        assert exc.value is initial is b.events.first_refusal
        assert operations == ["startApi", ao.QUERY] and disconnect_calls == 1
        assert tuple(b.connection.writes) == ("api_hello", "startApi")
        assert [code for code, _ in rig.peer.frames] == ["hello", 271]
        assert rig.peer.closed and b.connection.fenced
        assert capsys.readouterr() == ("", "")
        return b, launcher()._refusal_message(exc.value)

    return observe


def expected_query_refusal(reasons):
    cleanup = f"FAILED CLEANUP_REASON={reasons}" if reasons else "NO_FAILURE_REPORTED"
    return (
        "Observation refused (observer_unexpected_callback). phase=QUERY_SEND query=NOT_STARTED "
        "origin=SDK_LOCAL_ERROR decode=OUTSIDE actual=error expected=NONE error_shape=FOUR "
        f"SDK_ERROR_BRANCH=NOT_CONNECTED cleanup={cleanup}"
    )


def test_cleanup_repeated_socket_failure(rig, monkeypatch, refused_query, force_native_query):
    eof = Event()
    recv, close = rig.peer.recv, rig.peer.close
    cleanup_closes = []
    seen = []
    rig.peer.fragment = 4096
    rig.boot += b"\x00"

    def physical_close():
        during_cleanup = seen[0].closing
        cleanup_closes.append(during_cleanup)
        if not during_cleanup or cleanup_closes.count(True) == 1:
            raise OSError(ACCOUNT)
        close()

    def disconnect_before_query(boundary):
        seen.append(boundary)
        eof.set()
        boundary.reader.join(timeout=0.4)
        assert not boundary.reader.is_alive() and not boundary.connection.fenced
        assert "wire_socket_close_failed" in boundary.problems

    monkeypatch.setattr(rig.peer, "recv", lambda size: b"" if eof.is_set() else recv(size))
    monkeypatch.setattr(rig.peer, "close", physical_close)
    b, message = refused_query(disconnect_before_query)
    assert False in cleanup_closes and cleanup_closes.count(True) == 2
    assert b.reader_joined and not b.reader.is_alive() and b.lease._fd is None
    assert message == expected_query_refusal("CLOSE_CALLBACK,RESIDUAL_INGRESS,SOCKET_FENCE")


@pytest.fixture
def held_reader(rig, monkeypatch):
    release = Event()
    run = rig.sdk.reader.run

    def hold_reader(reader):
        run(reader)
        release.wait(timeout=3)

    monkeypatch.setattr(rig.sdk.reader, "run", hold_reader)
    try:
        yield release
    finally:
        release.set()


@pytest.mark.parametrize("raises", [True, False], ids=["exception", "timeout"])
def test_cleanup_first_join_failure_then_reader_exits(
    rig, monkeypatch, refused_query, held_reader, raises
):
    join = rig.sdk.reader.join
    joins = []

    def fail_first_join(reader, timeout=None):
        joins.append(timeout)
        if len(joins) == 1:
            if raises:
                raise RuntimeError(ACCOUNT)
            join(reader, timeout=timeout)
            assert reader.is_alive()
            return
        held_reader.set()
        return join(reader, timeout=timeout)

    monkeypatch.setattr(rig.sdk.reader, "join", fail_first_join)
    b, message = refused_query()
    assert len(joins) == 2
    assert b.reader_joined and not b.reader.is_alive() and b.lease._fd is None
    assert message == expected_query_refusal("READER")


def test_cleanup_sdk_exception_and_reader_timeout(rig, monkeypatch, refused_query, held_reader):
    disconnect = rig.sdk.client.disconnect
    seen = []

    def fail_after_disconnect(self):
        seen.append(self.wrapper.boundary)
        disconnect(self)
        raise RuntimeError(ACCOUNT)

    monkeypatch.setattr(rig.sdk.client, "disconnect", fail_after_disconnect)
    try:
        b, message = refused_query()
        assert seen == [b] and b.events.closed
        assert not b.reader_joined and b.reader.is_alive() and b.lease._fd is not None
        assert message == expected_query_refusal("OTHER,READER")
    finally:
        held_reader.set()
        if seen:
            seen[0].reader.join(timeout=1)
            assert not seen[0].reader.is_alive()
            seen[0].lease.close()


def test_cleanup_sdk_translates_socket_failure(rig, monkeypatch, refused_query):
    disconnect, close = rig.sdk.client.disconnect, rig.peer.close
    attempts = []

    def fail_first_close():
        attempts.append("close")
        if len(attempts) == 1:
            raise OSError(ACCOUNT)
        close()

    def translate_disconnect(self):
        try:
            disconnect(self)
        except OSError:
            raise RuntimeError(ACCOUNT) from None

    monkeypatch.setattr(rig.peer, "close", fail_first_close)
    monkeypatch.setattr(rig.sdk.client, "disconnect", translate_disconnect)
    b, message = refused_query()
    assert attempts == ["close", "close"]
    assert b.reader_joined and not b.reader.is_alive() and b.lease._fd is None
    assert message == expected_query_refusal("CLOSE_CALLBACK,OTHER,SOCKET_FENCE")


def test_cleanup_lease_reader_probe_fails(rig, monkeypatch, refused_query, force_native_query):
    rig.peer.fragment = 4096
    rig.boot += b"\x00"
    close = ao._Boundary.close
    probes = []

    def close_then_fail_probe(boundary):
        close(boundary)
        assert boundary.reader_joined and not boundary.reader.is_alive()

        def fail_probe():
            probes.append(boundary)
            raise RuntimeError(ACCOUNT)

        monkeypatch.setattr(boundary.reader, "is_alive", fail_probe)

    monkeypatch.setattr(ao._Boundary, "close", close_then_fail_probe)
    try:
        b, message = refused_query()
        assert probes == [b] and b.lease._fd is not None
        assert message == expected_query_refusal("READER,RESIDUAL_INGRESS")
    finally:
        if probes:
            probes[0].lease.close()


@pytest.mark.parametrize("prior_refusal", [False, True], ids=["completed-query", "sdk-refusal"])
@pytest.mark.parametrize(
    "socket_fenced,reader_alive,reasons",
    [
        (True, False, ""),
        (True, True, "READER"),
        (False, False, "SOCKET_FENCE"),
        (False, True, "READER,SOCKET_FENCE"),
    ],
    ids=["clean", "reader", "socket", "both"],
)
def test_final_lease_fences_at_cli_exit(
    rig, monkeypatch, capfd, prior_refusal, socket_fenced, reader_alive, reasons
):
    import json
    import multiprocessing
    import runpy
    import sys

    from alphaforge.ibkr import activation_io, sdk_source

    cli = launcher()
    rig.body = order() + status() + rig.end
    native_query = rig.sdk.client.reqAllOpenOrders
    check_fences = ao._Boundary.can_release_lease
    queries, first, probes = [], [], []

    class Terminal:
        def read(self, prompt, **kwargs):
            return ACCOUNT if prompt.startswith("Enter ") else prompt.split("Type ")[1].strip()

        def close(self):
            pass

    def query(self):
        queries.append(self.wrapper.boundary)
        if prior_refusal:
            self.connState = self.DISCONNECTED
        try:
            return native_query(self)
        except ao.ObserverRefusal as exc:
            first.append(exc)
            raise

    def final_probe(b):
        # Change only the final lease check, after normal close and both joins.
        assert b.connection.fenced and b.reader_joined and not b.reader.is_alive()
        probes.append(b)
        b.connection.fenced = socket_fenced
        monkeypatch.setattr(b.reader, "is_alive", lambda: reader_alive)
        return check_fences(b)

    monkeypatch.setattr(ao._Boundary, "can_release_lease", final_probe)
    monkeypatch.setattr(rig.sdk.client, "reqAllOpenOrders", query)
    monkeypatch.setattr(activation_io, "OperatorTerminal", Terminal)
    monkeypatch.setattr(sdk_source, "stage_sdk", lambda _: nullcontext(rig.sdk))
    monkeypatch.setattr(cli._ProbeActivation, "open_socket", lambda act: rig.peer)
    args = ["--observe-once", "--approved-source-sha256", cli.source_digest(cli.ROOT)]
    monkeypatch.setattr(sys, "argv", [cli.__file__, *args, "--client-id", "19"])

    def run_cli():
        try:
            runpy.run_path(cli.__file__, run_name="__main__")
        except SystemExit as exit_status:
            (b,) = probes
            try:
                assert (b.lease._fd is not None) == bool(reasons)
                assert queries == [b] and rig.peer.closed
                assert [code for code, _ in rig.peer.frames] == (
                    ["hello", 271] if prior_refusal else ["hello", 271, 216]
                )
                if prior_refusal:
                    (original,) = first
                    assert exit_status.__context__ is original is b.events.first_refusal
                else:
                    assert b.events.end and len(b.events.orders) == 1
            finally:
                b.lease.close()
            raise

    # The child inherits both network denials and the synthetic SDK fixtures.
    # Running __main__ gives a process exit status for sys.exit(message).
    child = multiprocessing.get_context("fork").Process(target=run_cli)
    child.start()
    child.join(timeout=8)
    if child.is_alive():
        child.kill()
        child.join()
        pytest.fail("Synthetic observer CLI did not exit")
    out, err = capfd.readouterr()
    if not prior_refusal and not reasons:
        assert child.exitcode == 0 and err == ""
        assert json.loads(out)["OBSERVED_ACTIVE_ORDERS"] == 1
        return
    assert child.exitcode == 1 and out == ""
    if prior_refusal:
        expected = expected_query_refusal(reasons)
    else:
        expected = (
            "Observation refused (observer_incomplete_close). phase=CLEANUP query=COMPLETE "
            "origin=UNATTRIBUTED decode=OUTSIDE actual=NONE expected=NONE error_shape=NONE "
            f"cleanup=FAILED CLEANUP_REASON={reasons}"
        )
    assert err == expected + "\n"


def test_reader_and_residual_facts_survive_later_lease_failure(
    rig, monkeypatch, force_native_query
):
    rig.peer.fragment = 4096
    rig.boot += b"\x00"
    close = ao._Boundary.close
    release = runtime_lease.LocalClientLease.close

    def failed_reader_join(boundary):
        close(boundary)
        boundary.reader_joined = False
        boundary.fail("wire_reader_not_joined")

    def failed_release(lease):
        release(lease)
        raise OSError(ACCOUNT)

    monkeypatch.setattr(ao._Boundary, "close", failed_reader_join)
    monkeypatch.setattr(runtime_lease.LocalClientLease, "close", failed_release)
    with pytest.raises(ao.ObserverRefusal) as exc:
        rig.run()
    message = launcher()._refusal_message(exc.value)
    assert message.endswith(
        "SDK_ERROR_BRANCH=FAIL_SEND_OORDER cleanup=FAILED "
        "CLEANUP_REASON=OTHER,READER,RESIDUAL_INGRESS"
    )
    assert ACCOUNT not in message and [code for code, _ in rig.peer.frames] == ["hello", 271]


def test_local_branch_ignores_error_text_and_untyped_code(rig, monkeypatch):
    def ambiguous(self):
        self.wrapper.error(-1, 1, ["504"], "NOT_CONNECTED FAIL_SEND_OORDER " + ACCOUNT)

    monkeypatch.setattr(rig.sdk.client, "reqAllOpenOrders", ambiguous)
    with pytest.raises(ao.ObserverRefusal) as exc:
        rig.run()
    message = launcher()._refusal_message(exc.value)
    assert message.endswith("SDK_ERROR_BRANCH=OTHER cleanup=NO_FAILURE_REPORTED")
    assert ACCOUNT not in message and "504" not in message
    assert [code for code, _ in rig.peer.frames] == ["hello", 271] and rig.peer.closed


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


@pytest.mark.parametrize(
    "outcome", ["approved", "refused", "wrong-source", "stop", "stop_restoring"]
)
def test_foreground_entry_with_fake_io(rig, monkeypatch, capsys, outcome):
    import signal

    cli = launcher()

    class Terminal:
        def read(self, prompt, **kwargs):
            if prompt.startswith("Enter "):
                return ACCOUNT
            if outcome == "stop":
                signal.raise_signal(signal.SIGTERM)
            return (
                prompt.split("Type ")[1].strip()
                if outcome in {"approved", "stop_restoring"}
                else "no"
            )

        def close(self):
            pass

    if outcome == "stop_restoring":
        initial = signal.getsignal(signal.SIGINT)
        install = signal.signal

        def restore(sig, handler):
            previous = install(sig, handler)
            if sig == signal.SIGINT and handler == initial:
                signal.raise_signal(signal.SIGTERM)
            return previous

        monkeypatch.setattr(signal, "signal", restore)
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
        with pytest.raises(
            KeyboardInterrupt if outcome in {"stop", "stop_restoring"} else ValueError
        ):
            cli.main(argv)
        if outcome == "stop_restoring":
            assert rig.peer.closed and not capsys.readouterr().out
        else:
            assert rig.peer.endpoint is None


@pytest.fixture
def private_cli(rig, monkeypatch, tmp_path):
    cli = launcher()
    root = tmp_path.resolve() / "separate-sources"
    pin = cli.source_digest(cli.ROOT)
    monkeypatch.setattr(cli, "_original_root", lambda: root)
    monkeypatch.setattr(cli, "stage_sdk", lambda _: nullcontext(rig.sdk))
    monkeypatch.setattr(cli._ProbeActivation, "open_socket", lambda act: rig.peer)

    class Terminal:
        def read(self, prompt, **kwargs):
            if prompt.startswith("Enter "):
                return ACCOUNT
            assert f"Retain the private raw broker wire at {root}/" in prompt
            return prompt.split("Type ")[1].strip()

        def close(self):
            pass

    monkeypatch.setattr(cli, "OperatorTerminal", Terminal)

    def run(name="session.json"):
        return cli.main(
            [
                "--observe-once",
                "--approved-source-sha256",
                pin,
                "--client-id",
                "19",
                "--save-private-original",
                name,
            ]
        )

    return SimpleNamespace(cli=cli, run=run, root=root, pin=pin)


@pytest.mark.parametrize("count", [0, 1])
def test_private_original_keeps_wire_and_public_scope(private_cli, rig, capsys, count):
    if count:
        rig.body = status() + order() + rig.end
    assert private_cli.run() == 0
    out, err = capsys.readouterr()
    public = json.loads(out)
    assert ACCOUNT not in out and "session.json" not in out and not err
    assert set(public) == {
        "OBSERVED_ACTIVE_ORDERS",
        "ACCOUNT_WIDE_ORDER_COVERAGE",
        "coverage_limits",
    }
    root = private_cli.root
    path = root / "session.json"
    assert os.listdir(root) == [path.name] and root.stat().st_mode & 0o777 == 0o700
    assert path.stat().st_mode & 0o777 == 0o600 and path.stat().st_nlink == 1
    captured = json.loads(path.read_bytes())
    assert captured["schema"] == "alphaforge-t0-wire-v1"
    assert captured["OBSERVED_ACTIVE_ORDERS"] == public["OBSERVED_ACTIVE_ORDERS"] == count
    assert captured["ACCOUNT_WIDE_ORDER_COVERAGE"] == "UNVERIFIED"
    assert captured["account"] == ACCOUNT and captured["client_id"] == 19
    assert captured["source_sha256"] == private_cli.pin and captured["server_version"] == 226
    wire = captured["wire"]
    sent = [bytes.fromhex(r["data"]) for r in wire if r["direction"] == "outbound"]
    assert sent == [
        ao.HELLO,
        FakeSocket.framed(bytes.fromhex("0000010f0813")),
        FakeSocket.framed(bytes.fromhex("000000d8")),
    ]
    received = b"".join(bytes.fromhex(r["data"]) for r in wire if r["direction"] == "inbound")
    assert received.endswith(rig.boot + rig.body)
    assert captured["query_completed_at"] == wire[captured["query_end_record"] - 1]["acquired_utc"]
    assert captured["query_write_record"] < captured["query_end_record"] and rig.peer.closed


@pytest.mark.parametrize("fault", ["account", "cleanup", "lease", "stop", "write"])
def test_private_original_refuses_incomplete_capture(private_cli, rig, monkeypatch, capsys, fault):
    if fault == "account":
        rig.boot = account("DU999")
    elif fault == "cleanup":
        monkeypatch.setattr(ao._Callbacks, "connectionClosed", lambda self: None)
    elif fault == "lease":
        close = runtime_lease.LocalClientLease.close

        def fail_close(lease):
            close(lease)
            raise ValueError("synthetic lease cleanup failure")

        monkeypatch.setattr(runtime_lease.LocalClientLease, "close", fail_close)
    elif fault == "stop":

        def fail_terminal_close(self):
            raise KeyboardInterrupt()

        monkeypatch.setattr(private_cli.cli.OperatorTerminal, "close", fail_terminal_close)
    else:

        def fail_dump(original, stream, **_):
            stream.write("incomplete")
            raise OSError("synthetic write failure")

        monkeypatch.setattr(private_cli.cli.json, "dump", fail_dump)
    with pytest.raises((ValueError, KeyboardInterrupt, OSError)):
        private_cli.run()
    assert not capsys.readouterr().out
    assert not private_cli.root.exists() or not list(private_cli.root.iterdir())


@pytest.mark.parametrize("fault", ["existing", "name", "symlink", "permissions"])
def test_private_original_refuses_unsafe_destination(private_cli, rig, tmp_path, capsys, fault):
    root = private_cli.root
    name = "session.json"
    if fault == "existing":
        root.mkdir(mode=0o700)
        (root / name).write_bytes(b"preserved")
    elif fault == "name":
        name = "../session.json"
    elif fault == "symlink":
        root.symlink_to(tmp_path, target_is_directory=True)
    else:
        root.mkdir(mode=0o700)
        root.chmod(0o755)
    with pytest.raises(ValueError):
        private_cli.run(name)
    assert not capsys.readouterr().out
    if fault == "existing":
        assert (root / name).read_bytes() == b"preserved"
    else:
        assert not (root / name).exists()


@pytest.mark.parametrize(
    "details",
    [
        {"completedStatus": "Cancelled"},
        {"completedTime": "synthetic"},
        {"rejectReason": "synthetic"},
    ],
)
def test_explicit_terminal_state_rejects_active_echo(rig, details):
    rig.body = order(details=details) + status() + rig.end
    with pytest.raises(ValueError, match="observer_terminal_or_rejected_order"):
        rig.run()
    assert rig.peer.closed


@pytest.mark.parametrize("reverse", [True, False])
def test_fill_correspondence(rig, reverse):
    packets = [order(filledQuantity="2"), status(qty="2", filled="1")]
    rig.body = b"".join(reversed(packets) if reverse else packets) + rig.end
    with pytest.raises(ValueError, match="observer_order_status_conflict"):
        rig.run()
    assert rig.peer.closed


def test_consistent_partial_fill(rig):
    rig.body = status(qty="2", filled="1", avg=100.0) + order(filledQuantity="1") + rig.end
    assert rig.run()["OBSERVED_ACTIVE_ORDERS"] == 1


def test_fill_price_without_any_fill(rig):
    rig.body = order() + status(avg=100.0) + rig.end
    with pytest.raises(ValueError, match="observer_fill_price_conflict"):
        rig.run()
    assert rig.peer.closed


@pytest.mark.parametrize("extra", [{"faMethod": "PctChange"}, {"faPercentage": "100"}])
def test_ambiguous_allocation(rig, extra):
    rig.body = order(**extra) + status() + rig.end
    with pytest.raises(ValueError, match="observer_order_account_or_allocation"):
        rig.run()


def test_trace_exhaustion_during_close_cannot_publish_empty(rig, monkeypatch):
    from threading import Event

    # Six send markers and 2042 one-byte reads exactly exhaust the real trace.
    rig.peer.fragment = 1
    needed = 2042 - len(FakeSocket.framed(b"226\0Synthetic UTC\0")) - len(rig.boot) - len(rig.end)

    def notice(width):
        return frame(204, "ErrorMessage", id=-1, errorTime=1, errorCode=2104, errorMsg="x" * width)

    rig.body = notice(needed - len(notice(256)) + 256) + rig.end
    waiting, closing = Event(), Event()
    recv, close, decode = rig.peer.recv, rig.peer.close, ao._Callbacks.decode

    def late_recv(size):
        if rig.peer.frames and rig.peer.frames[-1][0] == 216 and not rig.peer.inbound:
            waiting.set()
            assert closing.wait(0.6)
            return b"tail"
        return recv(size)

    def begin_close():
        closing.set()
        close()

    def before_close(events, packet):
        decode(events, packet)
        if events.end:
            assert len(events.boundary.trace.records) == 2048
            assert waiting.wait(0.5)

    monkeypatch.setattr(rig.peer, "recv", late_recv)
    monkeypatch.setattr(rig.peer, "close", begin_close)
    monkeypatch.setattr(ao._Callbacks, "decode", before_close)
    with pytest.raises(ValueError, match="observer_incomplete_close"):
        rig.run()
    assert rig.peer.closed


def test_sigterm_at_cleanup_refuses_after_descriptor_and_reader_fence(rig, monkeypatch, capsys):
    import signal

    from alphaforge.ibkr.wire import _PacketQueue

    cli = launcher()
    wake = _PacketQueue.wake
    seen = []

    def interrupt(queue):
        seen.append(queue.owner)
        signal.raise_signal(signal.SIGTERM)
        wake(queue)

    monkeypatch.setattr(_PacketQueue, "wake", interrupt)
    with pytest.raises(KeyboardInterrupt), cli._foreground() as stop:
        ao._observe(rig.scope, rig.sdk, rig.activation, check_stop=stop.check)
    assert rig.peer.closed and len(seen) == 1 and seen[0].reader_joined
    assert seen[0].lease._fd is None and not capsys.readouterr().out


@pytest.mark.parametrize("pause", ["partial_frame", "before_queue_publication"])
@pytest.mark.parametrize(
    ("message", "refusal"),
    [
        pytest.param("farm_connected", None, id="farm_connected"),
        pytest.param("farm_disconnected", "observer_broker_error", id="farm_disconnected"),
        pytest.param("open_orders_end", "observer_before_request", id="early_end"),
    ],
)
def test_post_handshake_ingress_is_drained_before_query(rig, monkeypatch, pause, message, refusal):
    from alphaforge.ibkr.wire import _PacketQueue

    incoming = (
        rig.end
        if message == "open_orders_end"
        else frame(
            204,
            "ErrorMessage",
            id=-1,
            errorTime=1,
            errorCode=2106 if message == "farm_connected" else 2103,
            errorMsg="synthetic",
        )
    )
    split = 6
    rig.peer.fragment = 4096
    if pause == "partial_frame":
        rig.boot += incoming[:split]

    extracted, release = Event(), Event()
    take, put = _PacketQueue.take, _PacketQueue.put
    decode, native_query = ao._Callbacks.decode, rig.sdk.client.reqAllOpenOrders
    empty_polls, queries, decoded, boundaries = [], [], [], []

    def observe_decode(events, packet):
        was_ready = events.ready
        if packet.data == incoming[4:]:
            decoded.append(packet)
        decode(events, packet)
        if not was_ready and events.ready:
            boundaries.append(events.boundary)
            if pause == "before_queue_publication":
                rig.peer.push(incoming)
                assert extracted.wait(1)

    def delay_publication(queue, data):
        if data == incoming[4:] and pause == "before_queue_publication":
            extracted.set()
            assert release.wait(1)
        put(queue, data)

    def observe_take(queue):
        packet = take(queue)
        if packet is None and queue.owner.events.ready and not release.is_set():
            empty_polls.append(queue.owner.connection.has_buffered_bytes)
            if len(empty_polls) == 2:
                if pause == "partial_frame":
                    rig.peer.push(incoming[split:])
                release.set()
        return packet

    def query(self):
        queries.append(self.wrapper.boundary.events.last_packet)
        try:
            return native_query(self)
        finally:
            release.set()

    monkeypatch.setattr(ao._Callbacks, "decode", observe_decode)
    monkeypatch.setattr(_PacketQueue, "put", delay_publication)
    monkeypatch.setattr(_PacketQueue, "take", observe_take)
    monkeypatch.setattr(rig.sdk.client, "reqAllOpenOrders", query)
    try:
        if refusal is None:
            result = rig.run()
            assert result["OBSERVED_ACTIVE_ORDERS"] == 0
        else:
            with pytest.raises(ao.ObserverRefusal, match=f"^{refusal}$"):
                rig.run()
    finally:
        release.set()

    assert empty_polls == [pause == "partial_frame"] * 2
    (packet,) = decoded
    (boundary,) = boundaries
    writes = boundary.connection.writes
    assert writes["startApi"].completed_record < packet.first_record
    assert (packet.first_record < packet.last_record) == (pause == "partial_frame")
    expected_frames = [("hello", ao.HELLO), (271, b"\x08\x13")]
    if refusal is None:
        (last_decoded,) = queries
        assert last_decoded is packet
        assert packet.last_record < writes[ao.QUERY].begin_record
        expected_frames.append((216, b""))
    else:
        assert not queries and ao.QUERY not in writes
    assert rig.peer.frames == expected_frames
    assert rig.peer.closed and boundary.connection.fenced and boundary.reader_joined
    assert not boundary.reader.is_alive() and boundary.lease._fd is None


def test_truncated_post_handshake_frame_times_out_before_query(rig, monkeypatch):
    from alphaforge.ibkr.wire import _PacketQueue

    prefix = rig.end[:6]
    rig.boot += prefix
    rig.peer.fragment = 4096
    now = 100
    real_clock = ao.monotonic_ns
    test_deadline = real_clock() + 1_000_000_000
    take, native_query = _PacketQueue.take, rig.sdk.client.reqAllOpenOrders
    polls, queries = [], []

    def observe_take(queue):
        packet = take(queue)
        if packet is None and queue.owner.events.ready:
            assert queue.owner.connection.has_buffered_bytes
            polls.append(queue.owner)
        return packet

    def expire_after_defer():
        nonlocal now
        if len(polls) == 2:
            now = polls[-1].deadline

    def query(self):
        queries.append(self.wrapper.boundary)
        return native_query(self)

    monkeypatch.setattr(
        ao, "monotonic_ns", lambda: now if real_clock() < test_deadline else 6_000_000_000
    )
    monkeypatch.setattr(_PacketQueue, "take", observe_take)
    monkeypatch.setattr(rig.sdk.client, "reqAllOpenOrders", query)
    with pytest.raises(ao.ObserverRefusal, match="^observer_timeout$") as refused:
        ao._observe(rig.scope, rig.sdk, rig.activation, check_stop=expire_after_defer)

    boundary, repeated = polls
    assert boundary is repeated
    assert "RESIDUAL_INGRESS" in refused.value.cleanup_reasons
    assert not queries and ao.QUERY not in boundary.connection.writes
    assert rig.peer.frames == [("hello", ao.HELLO), (271, b"\x08\x13")]
    assert rig.peer.closed and boundary.connection.fenced and boundary.reader_joined
    assert not boundary.reader.is_alive() and boundary.lease._fd is None
