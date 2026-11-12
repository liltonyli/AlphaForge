"""SDK-free source/provenance bounds; native generated types are tested opt-in."""

from dataclasses import replace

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
