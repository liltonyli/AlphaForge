"""Fictional Classic wire replies through the reusable pinned-SDK entry."""

import pytest
import test_ibkr_reusable_execution as reusable
from test_ibkr_reusable_execution import P, Side, inspect
from test_ibkr_reusable_execution import book as book
from test_ibkr_reusable_execution import run as run
from test_ibkr_reusable_execution import sdk as sdk
from test_ibkr_reusable_execution import tty as tty


def _fields(code, payload, oid, position_version):
    from ibapi.protobuf.AccountSummary_pb2 import AccountSummary
    from ibapi.protobuf.OrderStatus_pb2 import OrderStatus
    from ibapi.protobuf.TickPrice_pb2 import TickPrice

    if code == 209:
        return 9, ["1", str(oid)]
    if code == 215:
        return 15, ["1", P.account]
    if code == 258:
        return 58, ["1", "9003", "1"]
    if code == 263:
        summary = AccountSummary.FromString(payload)
        return 63, ["1", "9001", P.account, summary.tag, summary.value, "USD"]
    if code == 261:
        fields = [
            str(position_version),
            P.account,
            "756733",
            "SPY",
            "STK",
            "",
            "0",
            "",
            "",
            "SMART",
            "USD",
            "SPY",
        ]
        if position_version >= 2:
            fields.append("SPY")
        fields.append("1")
        if position_version >= 3:
            fields.append("100")
        return 61, fields
    if code == 210:
        return 10, [
            "9002",
            "SPY",
            "STK",
            "",
            "",
            "0",
            "",
            "SMART",
            "USD",
            "SPY",
            "SPY",
            "SPY",
            "756733",
            "0.01",
            "",
            "LMT",
            "SMART",
            "1",
            "0",
            "SPY",
            "ARCA",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "0",
            "0",
            "0",
            "",
            "",
            "",
            "",
            "",
            "1",
            "1",
            "1",
            "0",
        ]
    if code == 201:
        tick = TickPrice.FromString(payload)
        return 1, ["3", "9003", str(tick.tickType), str(tick.price), "10", "1"]
    if code == 203:
        status = OrderStatus.FromString(payload)
        return 3, [
            str(oid),
            "Filled",
            "1",
            "0",
            "100",
            str(status.permId),
            "0",
            "100",
            str(P.client_id),
            "",
            "0",
        ]
    if code in (11, 59):
        return code, payload[:-1].decode("ascii").split("\0")
    return code, None


@pytest.mark.parametrize(
    "version,mutation",
    [
        (1, None),
        (2, None),
        (3, None),
        (3, (9, 1, "3_01")),
        (3, (15, 1, r"\x44" + P.account[1:])),
        (3, (58, 2, "0_1")),
        (3, (63, 4, r"\x31900")),
        (1, (61, 12, "1_")),
        (2, (61, 13, "1_")),
        (3, (61, 13, "1_")),
        (3, (61, 14, "")),
        (3, (1, 3, "9_9")),
        (3, (10, 13, "0.0_1")),
        (3, (10, 13, "0.100000000000000001")),
        (3, (11, 19, "99.999999999999999999")),
        (3, (3, 7, "99.999999999999999999")),
        (3, (59, 2, "5.000000000000000001")),
    ],
)
def test_original_classic_terms_control_admission_and_archive(
    book, run, monkeypatch, version, mutation
):
    order, peers = run
    assert order()["phase"] == "ARCHIVED"
    base = reusable.make_peer

    def make_peer(sdk, side, oid, mode, stop):
        peer = base(sdk, side, oid, mode, stop)
        original = peer.reply

        def reply(peer, code):
            remaining = original(peer, code)
            output = bytearray()
            while remaining:
                _, frame, remaining = sdk.comm.read_msg(remaining)
                kind, fields = _fields(int.from_bytes(frame[:4], "big"), frame[4:], oid, version)
                if fields is not None:
                    if mutation and kind == mutation[0]:
                        fields[mutation[1]] = mutation[2]
                    frame = kind.to_bytes(4, "big") + ("\0".join(fields) + "\0").encode("ascii")
                output.extend(peer.framed(frame))
            return bytes(output)

        peer.reply = reply
        return peer

    monkeypatch.setattr(reusable, "make_peer", make_peer)
    if mutation is None:
        assert order(Side.SELL, 301)["phase"] == "ARCHIVED"
        return
    with pytest.raises(ValueError):
        order(Side.SELL, 301)
    sent = mutation[0] in (3, 11, 59)
    assert sum(code == 203 for code, _ in peers[-1].frames) == int(sent)
    claim = inspect(book)["active"]
    assert claim["phase"] == ("POTENTIALLY_SENT" if sent else "CLAIMED")
    assert (claim["cash_hold"], claim["share_hold"]) == (5, 1)
    with pytest.raises(ValueError, match="previous_session_frozen"):
        order(Side.SELL, 302)
    assert not peers[-1].frames
