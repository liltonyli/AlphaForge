"""SDK-free source/provenance bounds; native generated types are tested opt-in."""

from dataclasses import replace
from decimal import Decimal, localcontext
from types import SimpleNamespace

import pytest
from test_ibkr_callback_bridge import POLICY, EWrapper, make

from alphaforge.ibkr.bootstrap import ProtobufEvidence, bootstrap_fields
from alphaforge.ibkr.callback_bridge import _decode, _encode, _project
from alphaforge.ibkr.observations import ObservationError


def test_packet_metadata_does_not_rewrite_original_source():
    bridge, wrapper, _ = make()
    wrapper.connectAck()
    bridge._begin_packet(9)
    wrapper.nextValidId(300)
    during = bridge.observation()
    bridge._end_packet()
    capture = bridge.observation().captures[-1]
    assert capture == during.captures[-1]
    assert (capture.packet_id, capture.message_id) == (1, 9)
    assert _decode(capture.source) == ((300,), {})
    assert capture.source == _encode(((300,), {}), 65536)
    assert bridge.observation().captures[0].packet_id is None


def test_packet_scopes_cannot_overlap_or_end_twice():
    bridge, _, _ = make()
    bridge._begin_packet(209)
    with pytest.raises(ObservationError, match="packet_overlap"):
        bridge._begin_packet(215)
    bridge._end_packet()
    with pytest.raises(ObservationError, match="packet_missing"):
        bridge._end_packet()


@pytest.mark.parametrize("message_id", [None, True, 0, -1, 2**31])
def test_packet_id_must_be_a_bounded_native_integer(message_id):
    bridge, _, _ = make()
    with pytest.raises(ObservationError):
        bridge._begin_packet(message_id)
    assert bridge._active_packet is None


def test_packet_count_has_the_same_finite_capture_bound():
    bridge, _, _ = make(policy=replace(POLICY, max_events=1))
    bridge._begin_packet(9)
    bridge._end_packet()
    with pytest.raises(ObservationError, match="packet_bound"):
        bridge._begin_packet(9)


def test_bootstrap_requires_typed_sdk_wrapper_and_cannot_be_enabled_after_capture():
    bridge, wrapper, _ = make()
    with pytest.raises(ObservationError, match="bootstrap_wrapper"):
        bridge._enable_bootstrap(EWrapper)
    assert bridge._bootstrap_types == {}
    wrapper.connectAck()
    with pytest.raises(ObservationError, match="already_used"):
        bridge._enable_bootstrap(EWrapper)


def test_unknown_protobuf_evidence_is_decodable_but_never_globally_supported():
    # Explicitly synthetic wire-like bytes, not a broker fixture or generated SDK type.
    source = b'["tuple",["tuple",["protobuf","Synthetic_pb2.Unknown","0801"]],["dict"]]'
    args, kwargs = _decode(source)
    assert args == (ProtobufEvidence("Synthetic_pb2.Unknown", b"\x08\x01"),)
    assert kwargs == {}
    with pytest.raises(ObservationError, match="unsupported_callback"):
        _project("unknownProtoBuf", source)
    with pytest.raises(ObservationError, match="message_type"):
        bootstrap_fields("nextValidIdProtoBuf", b"\x08\x01", object)


@pytest.mark.parametrize(
    "value",
    [
        None,
        True,
        False,
        0,
        -1,
        2**256 - 1,
        0.0,
        -0.0,
        float("inf"),
        float("nan"),
        Decimal("0.000"),
        Decimal("-0.000"),
        Decimal("1E+18"),
        Decimal(2**127 - 1),
        Decimal("NaN12"),
        Decimal("sNaN"),
        b"",
        b"\x00\xff",
        "non-ascii \u03bb",
        [True, {"nested": (None, Decimal("1.00"))}],
        SimpleNamespace(a=0, b=False),
    ],
)
def test_source_grammar_preserves_exact_encoder_output(value):
    source = _encode(value, 65536)
    restored = _decode(source)
    assert type(restored) is type(value)
    assert _encode(restored, 65536) == source


@pytest.mark.parametrize(
    "source",
    [
        b'["object",["x",["int","1"]],["x",["int","2"]]]',
        b'["dict",["x",["int","1"]],["x",["int","1"]]]',
        b'["object",["x",["int","1"]],["\\u0078",["int","2"]]]',
        b'["bool","not-a-bool"]',
        b'["bool","false"]',
        b'["bool",false]',
        b'["NoneType","not-none"]',
        b'["int",1]',
        b'["str",null]',
        b'["str"]',
        b'["str","x","ignored"]',
        b'["object",["x"]]',
        b'["dict",["x",["str","a"],["str","b"]]]',
        b'["object",[1,["str","x"]]]',
        b'["int","+1"]',
        b'["int","01"]',
        b'["int","-0"]',
        b'["int"," 1"]',
        b'["float","0"]',
        b'["float","0x1.0p-1075"]',
        b'["float","-nan"]',
        b'["float","0X0.0P+0"]',
        b'["Decimal"," 0"]',
        b'["Decimal","00"]',
        b'["Decimal","+0"]',
        b'["Decimal","1e0"]',
        b'["bytes","00 ff"]',
        b'["bytes","FF"]',
        b'["bytes","0"]',
        b'["protobuf","","00"]',
        b'["protobuf","T","00","ignored"]',
        b'["protobuf","T","00 01"]',
        b'["enum","T","member"]',
        b'["enum","T","member",1]',
        b'["enum","T","member",["int","1"],"ignored"]',
        b'["unknown","x"]',
        b"{}",
        b"0",
        b"1.0",
        b"NaN",
        b"true",
        b"null",
        b"[]",
        b'[["str","x"]]',
        b'["str","x"] ["str","y"]',
        b'\xef\xbb\xbf["str","x"]',
        b"\xff",
    ],
)
def test_source_grammar_rejects_lossy_or_unsupported_representations(source):
    with pytest.raises(ObservationError, match="^source_encoding_invalid$"):
        _decode(source)


@pytest.mark.parametrize("fault", ["depth", "nodes", "items", "key", "integer", "bytes"])
def test_source_grammar_has_encoder_structural_bounds(fault):
    import json

    if fault == "depth":
        tree = ["str", "x"]
        for _ in range(11):
            tree = ["tuple", tree]
    elif fault == "nodes":
        tree = ["tuple", *[["tuple", *[["str", "x"] for _ in range(512)]] for _ in range(8)]]
    elif fault == "items":
        tree = ["list", *[["str", "x"] for _ in range(513)]]
    elif fault == "key":
        tree = ["dict", ["x" * 129, ["str", "x"]]]
    elif fault == "integer":
        tree = ["int", str(2**256)]
    else:
        tree = ["str", "x" * 262144]
    with pytest.raises(ObservationError, match="^source_encoding_invalid$"):
        _decode(json.dumps(tree).encode())


def test_full_source_is_validated_before_constructing_any_object(monkeypatch):
    import alphaforge.ibkr.callback_bridge as module

    calls = []
    monkeypatch.setattr(module, "SimpleNamespace", lambda **kwargs: calls.append(kwargs))
    source = b'["tuple",["object",["a",["str","x"]]],["dict",["b",["bool","garbage"]]]]'
    with pytest.raises(ObservationError, match="^source_encoding_invalid$"):
        _decode(source)
    assert calls == []


def test_decimal_encoding_retains_both_legal_capitals_contexts():
    for capitals in (0, 1):
        with localcontext() as context:
            context.capitals = capitals
            value = Decimal("1.00E+30")
            source = _encode(value, 65536)
        with localcontext() as context:
            context.capitals = 1 - capitals
            assert _decode(source).as_tuple() == value.as_tuple()
