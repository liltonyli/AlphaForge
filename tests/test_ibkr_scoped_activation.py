"""Synthetic admission checks for the distinct real scoped launcher. Never launch TWS."""

import json
from datetime import UTC, datetime

import pytest
from test_ibkr_handshake import preflight
from test_ibkr_runtime import CONFIG, Clock

from alphaforge.ibkr import activation_gate
from alphaforge.ibkr.handshake import PaperHandshakeOnlyAdapter, _controlled_handshake_approval
from alphaforge.ibkr.observations import ObservationError
from alphaforge.ibkr.scoped_acquisition import (
    OPERATION,
    PaperScopedReadOnlyAdapter,
    _parse_scoped,
    main,
)


def data(**changes):
    return json.dumps(
        {
            "operation": OPERATION,
            "host": "127.0.0.1",
            "port": 7497,
            "profile": "paper_tws",
            "account": CONFIG.account,
            "client_id": CONFIG.client_id,
            "timeout_ns": 1_000_000_000,
            "observed_at_utc": datetime.now(UTC).isoformat(),
            "tws_build": "Synthetic TWS build",
            "paper_session": "OPERATOR_ATTESTED",
            "readonly_api": "OPERATOR_ATTESTED",
            "automatic_binding_disabled": True,
            "client_id_checked": True,
            "summary_req_id": 41,
            "order_client_ids": [CONFIG.client_id],
            "required_summary": [["NetLiquidation", "USD"]],
        }
        | changes
    ).encode()


def test_scoped_preflight_preserves_exact_request_scope():
    config, evidence = _parse_scoped(data())
    assert config.account == CONFIG.account
    assert config.client_id == CONFIG.client_id
    assert config.summary_req_id == 41
    assert config.required_summary == (("NetLiquidation", "USD"),)
    assert config.order_client_ids == (CONFIG.client_id,)
    evidence._validate(config, datetime.now(UTC))


@pytest.mark.parametrize(
    "changes",
    [
        {"operation": "ibkr_paper_handshake_only"},
        {"approved": True},
        {"client_id": 0},
        {"account": "DU1234567,DU7654321"},
        {"automatic_binding_disabled": False},
        {"readonly_api": "UNKNOWN"},
        {"order_client_ids": list(range(9))},
        {"required_summary": [["NetLiquidation", "USD"]] * 9},
        {"timeout_ns": True},
    ],
)
def test_uncertain_or_escalated_scope_is_rejected(changes):
    with pytest.raises(ObservationError):
        _parse_scoped(data(**changes))


def test_duplicate_scope_keys_are_rejected():
    duplicate = data()[:-1] + b',"client_id":7}'
    with pytest.raises(ObservationError, match="duplicate_preflight_field"):
        _parse_scoped(duplicate)


def test_handshake_approval_does_not_authorize_scoped_acquisition():
    scoped = PaperScopedReadOnlyAdapter(CONFIG, clock=Clock())
    handshake = PaperHandshakeOnlyAdapter(CONFIG, clock=Clock())
    approval = _controlled_handshake_approval(
        handshake,
        preflight(CONFIG),
        operator_approved=True,
        socket_factory=lambda: pytest.fail("Authorization opened a socket"),
    )
    # Isolate purpose binding even if other local ownership values are made equal.
    approval._generation = scoped.generation
    with pytest.raises(ObservationError, match="approval_purpose_mismatch"):
        scoped._start_with_approval(approval, reserved_lease=None)
    assert approval._used and scoped._port is None


@pytest.mark.parametrize("arguments", [[], ["--approved"], ["--socket-factory", "fake"]])
def test_public_launcher_has_no_approval_or_factory_flag(arguments, monkeypatch, capsys):
    def forbidden():
        pytest.fail("Invalid arguments reached terminal or activation")

    monkeypatch.setattr(activation_gate, "OperatorTerminal", forbidden)
    assert main(arguments) == 1
    assert json.loads(capsys.readouterr().out)["status"] == "BLOCKED"
