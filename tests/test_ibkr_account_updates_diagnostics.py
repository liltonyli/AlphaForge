"""Synthetic Account Updates only; pinned official SDK plus denied real sockets."""

import json

import pytest
import test_ibkr_cash_readonly_wire as cash_tests
from test_ibkr_cash_readonly_wire import ACCOUNT, frame

run = cash_tests.run
sdk = cash_tests.sdk


def response(sdk, mode):
    def value(key, text, currency="USD", account=ACCOUNT):
        return frame(
            sdk, "AccountValue", 206, key=key, value=text, currency=currency, accountName=account
        )

    result = b""
    if mode != "missing_ready":
        result += value("AccountReady", "false" if mode == "not_ready" else "true", "")
    if mode != "missing_cash":
        key = "$LEDGER-SettledCashByDate-S" if mode == "ledger" else "SettledCashByDate"
        result += value(
            key,
            "20261124:1200;20261125:1400",
            account="DU0000002" if mode == "wrong_account" else ACCOUNT,
        )
        if mode == "duplicate":
            result += value(key, "20261124:1200;20261125:1400")
        if mode == "segments":
            result += value("SettledCashByDate-S", "20261124:1200")
            result += value("SettledCashByDate-C", "20261124:100")
            result += value("SettledCashByDate", "20261124:1200", "BASE")
            result += value("SettledCashByDate", "20261124:100", "EUR")
    result += frame(sdk, "AccountUpdateTime", 208, timeStamp="12:01")
    if mode == "portfolio":
        from ibapi.protobuf.Contract_pb2 import Contract

        result += frame(
            sdk,
            "PortfolioValue",
            207,
            contract=Contract(conId=756733, symbol="SPY", secType="STK", currency="USD"),
            position="2",
            marketPrice=10,
            marketValue=20,
            averageCost=9,
            unrealizedPNL=2,
            realizedPNL=0,
            accountName=ACCOUNT,
        )
    if mode != "no_end":
        result += frame(sdk, "AccountDataEnd", 254, accountName=ACCOUNT)
    return result


@pytest.mark.parametrize(
    "mode, finding",
    [
        ("complete", "SETTLEMENT_DATES_NOT_INTERPRETED"),
        ("portfolio", "PORTFOLIO_OBSERVED_ONLY"),
        ("missing_ready", "ACCOUNT_READY_MISSING"),
        ("not_ready", "ACCOUNT_NOT_READY_OR_INVALID"),
        ("missing_cash", "SETTLED_CASH_BY_DATE_MISSING"),
        ("wrong_account", "ACCOUNT_UPDATES_SCOPE_OR_ORDER_CONFLICT"),
        ("duplicate", "SETTLEMENT_KEY_CURRENCY_REPEATED"),
        ("segments", "SETTLEMENT_MULTIPLE_CURRENCIES_PRESENT"),
        ("ledger", "SETTLEMENT_LEDGER_PREFIX_PRESENT"),
        ("no_end", "ACCOUNT_DOWNLOAD_END_MISSING_OR_REPEATED"),
    ],
)
def test_bounded_updates_preserve_and_diagnose(run, sdk, mode, finding):
    calls = []

    def reply(peer, observed):
        from ibapi.protobuf.AccountDataRequest_pb2 import AccountDataRequest

        request = AccountDataRequest.FromString(peer.frames[-1][1])
        calls.append(request.subscribe)
        assert request.acctCode == ACCOUNT
        return response(sdk, mode) if request.subscribe else b""

    result, peer, opened, observed = run(account_updates=True, updates_reply=reply)
    assert calls == [True, False]
    assert opened == [True]
    assert [code for code, _ in peer.frames] == ["hello", 271, 206, 206]
    assert result["cleanup_complete"] and result["unsubscribe_write_completed"]
    assert result["unsubscribe_acknowledged"] is False
    assert finding in result["diagnostic"]["findings"], result
    assert result["status"] == ("NOT_COMPLETED" if mode == "no_end" else "DIAGNOSTIC_READY")
    assert result["execution_authorized"] is False and result["funding_admitted"] is False
    assert "20261124" not in json.dumps(result) and ACCOUNT not in json.dumps(result)
    assert observed["lease_released"]

    if mode == "portfolio":
        callbacks = observed["raw"]["callbacks"]
        assert {"updatePortfolioProtoBuf", "updatePortfolio"} <= {row["name"] for row in callbacks}
        assert all(row["source"] for row in callbacks)


@pytest.mark.parametrize("failure", ["unsubscribe", "partial_unsubscribe", "tail", "forbidden"])
def test_updates_failures_cannot_claim_completion(run, sdk, failure):
    calls = []

    def reply(peer, observed):
        calls.append(True)
        if len(calls) == 1:
            if failure == "forbidden":
                with pytest.raises(ValueError):
                    observed["boundary"]._client.reqPositions()
            if failure == "partial_unsubscribe":
                original_send = peer.send
                sent = []

                def send(data):
                    if observed["boundary"]._active == "unsubscribeAccountUpdates":
                        if sent:
                            raise OSError("synthetic partial unsubscribe")
                        sent.append(True)
                        peer.short = 7
                    return original_send(data)

                peer.send = send
            return response(sdk, "complete")
        if failure == "unsubscribe":
            raise OSError("synthetic unsubscribe failure")
        if failure == "tail":
            return b"\0\0\0\x20partial"
        return b""

    result, peer, opened, observed = run(account_updates=True, updates_reply=reply)
    assert opened == [True] and len(calls) <= 2
    assert result["status"] == "NOT_COMPLETED"
    assert not result["cleanup_complete"]
    assert all(code in {"hello", 271, 206} for code, _ in peer.frames)
    assert result["unsubscribe_acknowledged"] is False


def test_updates_describe_is_offline_in_fresh_process():
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-I", str(root / "tools/ibkr_cash_readonly_once.py"), "--account-updates"],
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )
    data = json.loads(result.stdout)
    assert data["profile"] == "ibkr-paper-account-updates-diagnostic-v1"
    assert data["default"] == "OFFLINE_NO_NETWORK"
    assert data["broker_connected"] is False
    assert data["execution_authorized"] is False


def test_updates_replay_rejects_altered_subscribe_account(run, sdk):
    from dataclasses import replace
    from datetime import datetime

    from alphaforge.ibkr.account_updates_diagnostics import analyze_account_updates
    from alphaforge.ibkr.callback_bridge import Capture
    from alphaforge.ibkr.cash_diagnostics import CashEvidenceBinding

    calls = []

    def reply(peer, observed):
        calls.append(True)
        return response(sdk, "complete") if len(calls) == 1 else b""

    result, peer, opened, observed = run(account_updates=True, updates_reply=reply)
    raw = observed["raw"]
    context = raw["binding"] | {
        key: datetime.fromisoformat(raw["binding"][key]) for key in ("started_at", "completed_at")
    }
    binding = CashEvidenceBinding(**context)
    captures = tuple(
        Capture(**(row | {"source": bytes.fromhex(row["source"])})) for row in raw["callbacks"]
    )
    records = tuple(observed["boundary"].trace.records)
    records = tuple(
        replace(record, data=record.data.replace(ACCOUNT.encode(), b"DU0000002"))
        if record.operation == "reqAccountUpdates" and record.direction == "outbound"
        else record
        for record in records
    )
    diagnostic = analyze_account_updates(
        sdk=sdk,
        records=records,
        captures=captures,
        binding=binding,
        expected=binding,
        now=binding.completed_at,
    )
    assert diagnostic.status == "EVIDENCE_REJECTED"
    assert diagnostic.funding_admitted is False


def test_direct_sdk_helper_denial_poisons_updates_session(run, sdk, monkeypatch):
    import alphaforge.ibkr.cash_readonly as cash

    invoke = cash._CashBoundary.invoke
    denied = []

    def inject(self, operation, args=()):
        if operation == "reqAccountUpdates":
            with pytest.raises(ValueError):
                self._client.reqAccountUpdatesProtoBuf(None)
            denied.append(True)
        return invoke(self, operation, args)

    monkeypatch.setattr(cash._CashBoundary, "invoke", inject)
    result, peer, opened, _ = run(account_updates=True, updates_reply=lambda *_: b"")
    assert denied == [True] and opened == [True]
    assert result["status"] == "NOT_COMPLETED"
    assert [code for code, _ in peer.frames] == ["hello", 271]
    assert result["funding_admitted"] is False


@pytest.mark.parametrize("fragment, retained_shape", [(4096, False), (113, False), (4096, True)])
def test_updates_burst_waits_for_consumer_without_losing_packet_sources(
    run, sdk, monkeypatch, fragment, retained_shape
):
    from threading import Event

    import alphaforge.ibkr.cash_readonly as cash
    from alphaforge.ibkr.wire import _PacketQueue

    saturated = Event()
    original_put, original_pump = _PacketQueue.put, cash._pump
    attempts = 0

    def put(self, data):
        nonlocal attempts
        attempts += 1
        if attempts == (72 if retained_shape else 67):
            saturated.set()
        return original_put(self, data)

    held = False

    def pump(boundary, capture):
        nonlocal held
        if "reqAccountUpdates" in boundary._invoked and not held:
            held = True
            assert saturated.wait(2), "synthetic producer did not reach queue capacity"
        return original_pump(boundary, capture)

    monkeypatch.setattr(_PacketQueue, "put", put)
    monkeypatch.setattr(cash, "_pump", pump)
    monkeypatch.setattr(cash, "SUMMARY_SECONDS", 0.2 if retained_shape else 2)
    calls = []

    def reply(peer, observed):
        calls.append(True)
        peer.fragment = fragment
        if len(calls) != 1:
            return b""
        return b"".join(
            frame(
                sdk,
                "AccountValue",
                206,
                key=f"Synthetic{i}",
                value="1",
                currency="USD",
                accountName=ACCOUNT,
            )
            for i in range(110 if retained_shape else 140)
        ) + response(sdk, "no_end" if retained_shape else "complete").replace(
            frame(sdk, "AccountUpdateTime", 208, timeStamp="12:01"),
            b"" if retained_shape else frame(sdk, "AccountUpdateTime", 208, timeStamp="12:01"),
        )

    def add_information(observed, peer):
        if not retained_shape:
            return
        original_reply = peer.reply

        def with_information(peer, code):
            result = original_reply(peer, code)
            if code == 271:
                result += b"".join(
                    frame(
                        sdk,
                        "ErrorMessage",
                        204,
                        id=-1,
                        errorCode=code,
                        errorMsg="synthetic information",
                    )
                    for code in [2104, 2104, 2106, 2106, 2158]
                )
            return result

        peer.reply = with_information

    result, peer, opened, observed = run(
        mutate=add_information, account_updates=True, updates_reply=reply
    )
    assert result["status"] == ("NOT_COMPLETED" if retained_shape else "DIAGNOSTIC_READY"), result
    assert result["cleanup_complete"] and observed["lease_released"]
    assert opened == [True] and calls == [True, True]
    assert [code for code, _ in peer.frames] == ["hello", 271, 206, 206]
    callbacks = observed["raw"]["callbacks"]
    values = [row for row in callbacks if row["name"] == "updateAccountValue"]
    assert len(values) == (112 if retained_shape else 142)
    assert len({row["packet_id"] for row in values}) == len(values)
    assert all(row["source"] for row in values)
    residual = result["residual_ingress"]
    assert residual["high_water_packets"] == 64 and residual["capacity_waits"] > 0
    assert residual["queued_packets"] == residual["waiting_packets"] == 0
    assert residual["rejection_reason"] is None
    assert result["socket_fenced"] and result["reader_joined"]
    if retained_shape:
        assert result["problems"] == ["collection_failed"]
        assert len({row["packet_id"] for row in callbacks if row["packet_id"]}) == 119


@pytest.mark.parametrize("mode", ["source", "close_failure", "close_once", "acquisition_interrupt"])
def test_updates_fault_cleanup_is_independently_reported(run, sdk, mode):
    calls = []

    def reply(peer, observed):
        calls.append(True)
        return response(sdk, "complete") if len(calls) == 1 else b""

    result, peer, opened, observed = run(mode, account_updates=True, updates_reply=reply)
    assert result["status"] == "NOT_COMPLETED"
    assert opened == [True]
    assert result["socket_fenced"] is (mode != "close_failure")
    assert result["reader_joined"]
    assert result["residual_ingress"] is not None
    assert [code for code, _ in peer.frames].count(206) <= 2
    if mode == "close_failure":
        assert not result["native_close_seen"]
        assert not result["cleanup_complete"] and not observed["lease_released"]


@pytest.mark.parametrize("failure", ["callback", "reader"])
def test_updates_receive_failure_closes_socket_and_preserves_failed_evidence(
    run, sdk, monkeypatch, failure
):
    import alphaforge.ibkr.cash_readonly as cash

    calls = []

    def reply(peer, observed):
        calls.append(True)
        return response(sdk, "complete") if len(calls) == 1 else b""

    if failure == "callback":
        receive = cash._Callbacks.receive

        def fail_callback(self, name, args, kwargs):
            if name == "updateAccountValue":
                raise ValueError("synthetic callback failure")
            return receive(self, name, args, kwargs)

        monkeypatch.setattr(cash._Callbacks, "receive", fail_callback)

    def mutate(observed, peer):
        if failure == "reader":
            recv = peer.recv

            def fail_read(size):
                boundary = observed.get("boundary")
                if boundary and "reqAccountUpdates" in boundary._invoked:
                    raise OSError("synthetic reader failure")
                return recv(size)

            peer.recv = fail_read

    result, peer, opened, observed = run(mutate=mutate, account_updates=True, updates_reply=reply)
    assert opened == [True] and calls == [True]
    assert result["status"] == "NOT_COMPLETED"
    assert result["socket_fenced"] and result["reader_joined"]
    assert not result["cleanup_complete"] and not result["unsubscribe_write_completed"]
    assert [code for code, _ in peer.frames] == ["hello", 271, 206]
    assert observed["raw"]["wire"]
    assert "synthetic callback" not in json.dumps(result)
    assert "synthetic reader" not in json.dumps(result)
    if failure == "callback":
        assert "capture_failed" in result["problems"]
        assert result["residual_ingress"]["queued_packets"] > 0
        assert not result["transport_fenced"]
