"""Native pinned SDK + FakeSocket fixtures, exclusively under socket denial."""

import importlib
import json
import socket
import time

import pytest
from test_ibkr_live_quote_probe import sample

import alphaforge.ibkr.live_quote_probe as probe
from alphaforge.ibkr.activation_io import OperatorTerminal, PrivateEvidence


@pytest.fixture
def sdk(request):
    try:
        return request.getfixturevalue("pinned_readiness_sdk")
    except pytest.FixtureLookupError:
        pytest.skip("requires pinned SDK/socket-denying verify_ibkr_supervised_lifecycle.py")


def frame(sdk, name, code, **fields):
    cls = getattr(importlib.import_module("ibapi.protobuf." + name + "_pb2"), name)
    return sdk.comm.make_msg_proto(code, cls(**fields).SerializeToString())


def quotes(
    sdk,
    *,
    market_type=1,
    request=probe.QUOTE_REQUEST,
    bid=99.0,
    ask=100.0,
    order="normal",
    omit="",
    delayed=None,
):
    live = frame(sdk, "MarketDataType", 258, reqId=request, marketDataType=market_type)
    bid_frame = frame(
        sdk, "TickPrice", 201, reqId=request, tickType=1, price=bid, size="10", attrMask=1
    )
    ask_frame = frame(
        sdk, "TickPrice", 201, reqId=request, tickType=2, price=ask, size="10", attrMask=1
    )
    items = {"live": live, "bid": bid_frame, "ask": ask_frame}
    result = b"".join(
        items[key]
        for key in (("bid", "live", "ask") if order == "early" else ("live", "bid", "ask"))
        if key != omit
    )
    if delayed is not None:
        result += frame(sdk, "TickSize", 202, reqId=request, tickType=delayed, size="1")
    return result


@pytest.fixture
def run(sdk, request, tmp_path, monkeypatch):
    import alphaforge.ibkr.runtime_lease as leases

    monkeypatch.setattr(leases, "LEASE_ROOT", tmp_path / "leases")
    fake_type = request.getfixturevalue("readiness_fake_socket")
    config = sample()
    attempts = []

    def perform(mode="live", payload=None, *, mutate=None):
        root = tmp_path / str(len(attempts))
        root.mkdir(mode=0o700)
        evidence = PrivateEvidence(root, "a" * 32)
        observed = {}
        original_init = probe._ProbeBoundary.__init__

        def initialize(self, *args, **kwargs):
            original_init(self, *args, **kwargs)
            observed["boundary"] = self

        monkeypatch.setattr(probe._ProbeBoundary, "__init__", initialize)

        def reply(peer, code):
            if code == 271:
                return frame(sdk, "NextValidId", 209, orderId=300) + frame(
                    sdk,
                    "ManagedAccounts",
                    215,
                    accountsList="U1234567" if mode == "wrong_account" else config.account,
                )
            if code == 209:
                from ibapi.protobuf.Contract_pb2 import Contract
                from ibapi.protobuf.ContractDetails_pb2 import ContractDetails

                return frame(
                    sdk,
                    "ContractData",
                    210,
                    reqId=probe.CONTRACT_REQUEST,
                    contract=Contract(
                        conId=756733,
                        symbol="QQQ" if mode == "wrong_contract" else "SPY",
                        secType="STK",
                        currency="USD",
                        exchange="SMART",
                        primaryExch="ARCA",
                    ),
                    contractDetails=ContractDetails(minTick="0.01"),
                ) + frame(sdk, "ContractDataEnd", 252, reqId=probe.CONTRACT_REQUEST)
            if code == 259:
                return b""
            if code == 201:
                if mode == "disconnect":
                    peer.close()
                    return b""
                if mode == "lease":
                    observed["boundary"].lease.epoch = "changed"
                if mode == "generation":
                    observed["boundary"].generation = "changed"
                if mode == "cancel_failure":
                    observed["cancel_fail"] = True
                return payload if payload is not None else quotes(sdk)
            if code == 202:
                if mode == "cancel_failure":
                    raise OSError("synthetic cancel failure")
                if mode == "tail_frozen":
                    return frame(
                        sdk, "MarketDataType", 258, reqId=probe.QUOTE_REQUEST, marketDataType=2
                    )
                return b""
            raise AssertionError(f"forbidden outbound {code}")

        peer = fake_type(version=226, reply=reply, fragment=4096, short=65536)
        if mode == "preloaded":
            peer.preloaded = quotes(sdk)
        peer.fail_close = mode == "close_failure"
        attempts.append(peer)

        def open_socket(self):
            self.check()
            assert not self.opened
            self.opened = True
            return peer

        monkeypatch.setattr(probe._ProbeActivation, "open_socket", open_socket)
        terminal = OperatorTerminal.__new__(OperatorTerminal)

        def read(self, prompt, **kwargs):
            if mode == "denied":
                return "NO"
            return prompt.split("Type exactly: ")[1].strip()

        monkeypatch.setattr(OperatorTerminal, "read", read)
        if mutate:
            mutate(observed, peer, evidence)

        def check_source():
            b = observed.get("boundary")
            if b is not None and (
                (mode == "final_source" and b.closed)
                or (mode == "source_before_quote" and b._active == "reqMktData")
            ):
                raise ValueError("synthetic source digest mismatch")

        try:
            result = probe.run_once(
                config,
                sdk,
                evidence=evidence,
                terminal=terminal,
                source_sha256="a" * 64,
                deployment_sha256="b" * 64,
                source_check=check_source,
            )
            saved = json.loads((root / ("a" * 32) / "result.json").read_text())
            assert saved["status"] == result["status"]
            if (root / ("a" * 32) / "raw.json").exists():
                raw = json.loads((root / ("a" * 32) / "raw.json").read_text())
                assert probe.digest(raw) == result["raw_sha256"]
            return result, peer, observed
        finally:
            evidence.close()
            # Test-only fault cleanup: never leak a synthetic reader/lease.
            if "boundary" in observed:
                b = observed["boundary"]
                peer.fail_close = False
                peer.close()
                if b.reader:
                    b.reader.join(timeout=1)
                b.lease.close()
            monkeypatch.setattr(probe._ProbeBoundary, "__init__", original_init)

    return perform


def test_network_denial_is_active(sdk):
    with pytest.raises(PermissionError):
        socket.socket()


def test_live_pair_and_exact_outbound_allowlist(run):
    result, peer, _ = run()
    assert result["status"] == "LIVE_QUOTE_OBSERVED", result
    assert result["cancel_write_completed"] and result["cleanup_complete"]
    assert result["exchange_timestamp"] is None
    assert result["execution_authorized"] is False
    assert result["order_freshness_established"] is False
    assert [code for code, _ in peer.frames] == ["hello", 271, 209, 259, 201, 202]
    from ibapi.protobuf.MarketDataRequest_pb2 import MarketDataRequest
    from ibapi.protobuf.MarketDataTypeRequest_pb2 import MarketDataTypeRequest

    m = MarketDataRequest.FromString(next(p for c, p in peer.frames if c == 201))
    assert m.reqId == probe.QUOTE_REQUEST and not m.snapshot and not m.regulatorySnapshot
    assert m.contract.symbol == "SPY" and m.contract.exchange == "SMART"
    t = MarketDataTypeRequest.FromString(next(p for c, p in peer.frames if c == 259))
    assert t.marketDataType == 1
    assert (
        result["prices"][1]["generation"]
        == result["prices"][2]["generation"]
        == result["generation"]
    )
    assert result["prices"][1]["lease_epoch"] == result["lease_epoch"]


@pytest.mark.parametrize("market_type", [2, 3, 4])
def test_non_live_fails(run, sdk, market_type):
    assert run(payload=quotes(sdk, market_type=market_type))[0]["status"] == "NOT_OBSERVED"


@pytest.mark.parametrize("tick", range(66, 77))
def test_every_delayed_tick_fails(run, sdk, tick):
    assert run(payload=quotes(sdk, delayed=tick))[0]["status"] == "NOT_OBSERVED"


@pytest.mark.parametrize(
    "changes",
    [
        {"request": 9999},
        {"omit": "live"},
        {"omit": "bid"},
        {"omit": "ask"},
        {"order": "early"},
        {"bid": 0},
        {"bid": -1},
        {"bid": float("nan")},
        {"ask": float("inf")},
        {"bid": 101},
        {"ask": 1.7976931348623157e308},
    ],
)
def test_bad_missing_or_out_of_order_quotes_fail(run, sdk, changes):
    assert run(payload=quotes(sdk, **changes))[0]["status"] == "NOT_OBSERVED"


@pytest.mark.parametrize(
    "mode",
    [
        "wrong_account",
        "wrong_contract",
        "disconnect",
        "lease",
        "generation",
        "preloaded",
        "cancel_failure",
        "close_failure",
        "tail_frozen",
        "denied",
    ],
)
def test_fail_closed_lifecycle(run, mode):
    result, peer, _ = run(mode)
    assert result["status"] == "NOT_OBSERVED"
    if mode == "denied":
        assert not peer.frames


def test_permission_error_fails(run, sdk):
    error = frame(
        sdk,
        "ErrorMessage",
        204,
        id=probe.QUOTE_REQUEST,
        errorTime=1,
        errorCode=354,
        errorMsg="Synthetic entitlement denied",
        advancedOrderRejectJson="",
    )
    assert run(payload=quotes(sdk) + error)[0]["status"] == "NOT_OBSERVED"


def test_missing_native_price_field_fails(run, sdk):
    missing = frame(
        sdk, "TickPrice", 201, reqId=probe.QUOTE_REQUEST, tickType=2, size="10", attrMask=1
    )
    assert run(payload=quotes(sdk, omit="ask") + missing)[0]["status"] == "NOT_OBSERVED"


def test_no_quote_timeout_cancels_and_disconnects(run):
    result, peer, _ = run(payload=b"")
    assert result["status"] == "NOT_OBSERVED" and peer.closed
    assert 202 in [code for code, _ in peer.frames]


@pytest.mark.parametrize(
    "operation",
    [
        "placeOrder",
        "cancelOrder",
        "reqGlobalCancel",
        "reqAutoOpenOrders",
        "reqAccountUpdates",
        "exerciseOptions",
        "replaceFA",
        "reqIds",
    ],
)
def test_forbidden_sdk_methods_and_boundary_calls(run, monkeypatch, operation):
    original = probe._ProbeBoundary.invoke

    def invoke(self, name, args=()):
        if name == "reqContractDetails":
            before = len(self.frames)
            with pytest.raises(ValueError):
                getattr(self._client, operation)()
            with pytest.raises(ValueError):
                original(self, operation, ())
            assert len(self.frames) == before
        return original(self, name, args)

    monkeypatch.setattr(probe._ProbeBoundary, "invoke", invoke)
    result, peer, _ = run()
    assert result["status"] == "NOT_OBSERVED"
    assert [code for code, _ in peer.frames] == ["hello", 271]


def test_durable_result_failure_never_returns_success(run, monkeypatch):
    original = PrivateEvidence.write

    def write(self, name, value):
        if name == "result.json":
            raise OSError("synthetic evidence disk failure")
        original(self, name, value)

    monkeypatch.setattr(PrivateEvidence, "write", write)
    with pytest.raises(OSError):
        run()


def test_changed_sdk_contract_cannot_be_encoded(run, monkeypatch):
    original = probe._ProbeBoundary.invoke

    def invoke(self, name, args=()):
        if name == "reqMktData":
            args[1].symbol = "QQQ"
        return original(self, name, args)

    monkeypatch.setattr(probe._ProbeBoundary, "invoke", invoke)
    result, peer, _ = run()
    assert result["status"] == "NOT_OBSERVED"
    assert 201 not in [code for code, _ in peer.frames]


@pytest.mark.parametrize("code", [401, 409, 601, 404, 57, 257])
def test_unknown_or_snapshot_message_id_fails(run, sdk, code):
    result, _, _ = run(payload=quotes(sdk) + sdk.comm.make_msg_proto(code, b"synthetic"))
    assert result["status"] == "NOT_OBSERVED"


def test_decoder_cannot_silently_drop_packet_after_valid_pair(run, sdk, monkeypatch):
    original = probe._ProbeBoundary.decode
    types = 0

    def decode(self, packet):
        nonlocal types
        if self._message(packet)[0] == 258:
            types += 1
            if types == 2:
                return
        original(self, packet)

    monkeypatch.setattr(probe._ProbeBoundary, "decode", decode)
    tail = frame(sdk, "MarketDataType", 258, reqId=probe.QUOTE_REQUEST, marketDataType=1)
    result, _, _ = run(payload=quotes(sdk) + tail)
    assert result["status"] == "NOT_OBSERVED"


def test_callback_without_native_packet_rejected(run, monkeypatch):
    original = probe._ProbeBoundary.invoke

    def invoke(self, name, args=()):
        if name == "reqContractDetails":
            self._client.wrapper.marketDataType(probe.QUOTE_REQUEST, 1)
        original(self, name, args)

    monkeypatch.setattr(probe._ProbeBoundary, "invoke", invoke)
    assert run()[0]["status"] == "NOT_OBSERVED"


@pytest.mark.parametrize("filename", ["intent.json", "approval.json", "raw.json"])
def test_evidence_failure_never_returns_success(run, monkeypatch, filename):
    original = PrivateEvidence.write

    def write(self, name, value):
        if name == filename:
            raise OSError("synthetic disk failure")
        original(self, name, value)

    monkeypatch.setattr(PrivateEvidence, "write", write)
    if filename == "raw.json":
        with pytest.raises(OSError):
            run()
    else:
        result, peer, _ = run()
        assert result["status"] == "NOT_OBSERVED" and not peer.frames


def test_full_observation_window_follows_completed_request(run, monkeypatch):
    original = probe._ProbeBoundary.invoke
    completed = {}

    def invoke(self, name, args=()):
        if name == "reqMktData":
            time.sleep(0.4)  # Synthetic source/encoding delay before physical write.
        if name == "cancelMktData":
            completed["cancel"] = time.monotonic_ns()
        original(self, name, args)
        if name == "reqMktData":
            completed["request"] = time.monotonic_ns()

    monkeypatch.setattr(probe._ProbeBoundary, "invoke", invoke)
    result, _, _ = run()
    assert result["status"] == "LIVE_QUOTE_OBSERVED"
    assert completed["cancel"] - completed["request"] >= 1_000_000_000


@pytest.mark.parametrize("mode", ["final_source", "source_before_quote"])
def test_source_change_fails_and_preserves_evidence(run, mode):
    result, peer, _ = run(mode)
    assert result["status"] == "NOT_OBSERVED" and result["raw_sha256"]
    if mode == "final_source":
        assert "probe_final_binding_or_source_failed" in result["problems"]
    else:
        assert 201 not in [code for code, _ in peer.frames]
