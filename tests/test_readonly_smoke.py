"""Offline CLI checks; credentials and network responses are explicitly synthetic."""

import json
import socket
from datetime import UTC, datetime

import pytest

from alphaforge.paper import readonly_smoke as smoke
from alphaforge.paper.alpaca_readonly import AlpacaPaperReadOnly
from alphaforge.paper.readonly_models import Endpoint, ReadErrorCode, ReadOnlyError
from alphaforge.verification.alpaca import Credentials

ACCOUNT = "00000000-0000-0000-0000-000000000001"
DUMMY = Credentials("SMOKE-DUMMY-KEY", "SMOKE-DUMMY-SECRET")
OPT_IN = [
    "--allow-paper-get",
    "--paper-host",
    "paper-api.alpaca.markets",
    "--expected-account-id",
    ACCOUNT,
]


@pytest.fixture(autouse=True)
def no_real_access(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("real credentials/network forbidden")

    monkeypatch.setattr(smoke, "load_credentials", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)


def output(capsys):
    captured = capsys.readouterr()
    for sensitive in (ACCOUNT, DUMMY.key, DUMMY.secret, "PRIVATE-BODY", "2000.01"):
        assert sensitive not in captured.out + captured.err
    return json.loads(captured.out)


@pytest.mark.parametrize("args", [[], OPT_IN[1:]])
def test_default_dry_run_does_not_load_credentials_or_construct_client(monkeypatch, capsys, args):
    def forbidden(*args, **kwargs):
        pytest.fail("client constructed during dry-run")

    monkeypatch.setattr(smoke, "AlpacaPaperReadOnly", forbidden)
    assert smoke.main(args) == 0
    result = output(capsys)
    assert result["status"] == "DRY_RUN"
    assert result["credentials_loaded"] is False
    assert result["requests_attempted"] is False
    assert result["checks"] == []


@pytest.mark.parametrize(
    "args",
    [
        ["--allow-paper-get"],
        ["--allow-paper-get", "--paper-host", "paper-api.alpaca.markets"],
        OPT_IN[:-1] + ["invalid-PRIVATE-BODY"],
        OPT_IN[:2] + ["api.alpaca.markets"] + OPT_IN[3:],
        OPT_IN[:2] + ["https://paper-api.alpaca.markets"] + OPT_IN[3:],
        OPT_IN[:2] + ["paper-api.alpaca.markets.evil"] + OPT_IN[3:],
        OPT_IN[:2] + ["paper-api.alpaca.markets/"] + OPT_IN[3:],
    ],
)
def test_invalid_opt_in_fails_before_credential_loading(capsys, args):
    assert smoke.main(args) == 2
    result = output(capsys)
    assert result["failure_category"] == ReadErrorCode.CONFIGURATION.value
    assert result["checks"] == []


@pytest.mark.parametrize("args", [["--allow"], ["--secret=PRIVATE-BODY"], ["--paper-host"]])
def test_argument_errors_do_not_echo_values(capsys, args):
    with pytest.raises(SystemExit) as exc:
        smoke.main(args)
    assert exc.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "invalid_smoke_arguments; use --help\n"


def install_adapter(monkeypatch, *, fail=None, fail_endpoint=Endpoint.ORDERS):
    calls = []
    loads = []
    account = {
        "id": ACCOUNT,
        "status": "ACTIVE",
        "currency": "USD",
        "cash": "2000.01",
        "buying_power": "1999.99",
        "trading_blocked": False,
        "transfers_blocked": False,
        "account_blocked": False,
        "trade_suspended_by_user": False,
    }

    class FakeTransport:
        def get(self, request, config):
            assert request.method == "GET"
            assert config.enabled and config.account_id == ACCOUNT
            assert config.credentials is DUMMY
            calls.append(request.endpoint)
            if request.endpoint is fail_endpoint and fail is not None:
                raise fail
            data = account if request.endpoint is Endpoint.ACCOUNT else []
            return 200, json.dumps(data).encode()

    def load():
        loads.append(True)
        return DUMMY

    def client(config):
        return AlpacaPaperReadOnly(
            config, transport=FakeTransport(), clock=lambda: datetime(2026, 11, 10, tzinfo=UTC)
        )

    monkeypatch.setattr(smoke, "load_credentials", load)
    monkeypatch.setattr(smoke, "AlpacaPaperReadOnly", client)
    return calls, loads


def test_opt_in_reuses_real_adapter_with_only_fake_gets(monkeypatch, capsys):
    calls, loads = install_adapter(monkeypatch)
    assert smoke.main(OPT_IN) == 0
    assert loads == [True]
    assert calls == [
        Endpoint.ACCOUNT,
        Endpoint.ACCOUNT,
        Endpoint.ORDERS,
        Endpoint.ACCOUNT,
        Endpoint.ACCOUNT,
        Endpoint.POSITIONS,
        Endpoint.ACCOUNT,
    ]
    result = output(capsys)
    assert result["status"] == "READS_VALIDATED"
    assert result["atomic"] is False and result["reconciled"] is False
    assert [c["operation"] for c in result["checks"]] == ["account", "orders", "positions"]
    assert all(
        c["request_success"] and c["schema_validation"] == "passed" for c in result["checks"]
    )
    assert result["checks"][1]["pagination"] == "traversal_exhausted"


@pytest.mark.parametrize("code", list(ReadErrorCode))
def test_typed_failure_stops_without_printing_response(monkeypatch, capsys, code):
    # A fake client models every adapter error category without making authenticated calls.
    class FailedClient:
        def __init__(self, config):
            pass

        def read_account(self):
            raise ReadOnlyError(code)

        def read_orders(self):
            pytest.fail("must stop after failure")

        def read_positions(self):
            pytest.fail("must stop after failure")

    monkeypatch.setattr(smoke, "load_credentials", lambda: DUMMY)
    monkeypatch.setattr(smoke, "AlpacaPaperReadOnly", FailedClient)
    assert smoke.main(OPT_IN) == 1
    result = output(capsys)
    assert result["status"] == "FAILED"
    assert result["checks"][0]["failure_category"] == code.value
    assert result["checks"][0]["schema_validation"] == "not_confirmed"
    assert result["reconciled"] is False


@pytest.mark.parametrize("stage", ["credentials", "orders", "positions"])
def test_private_exceptions_never_reach_output(monkeypatch, capsys, stage):
    private = RuntimeError(f"{DUMMY.secret} {ACCOUNT} PRIVATE-BODY")
    endpoint = Endpoint.ORDERS if stage == "orders" else Endpoint.POSITIONS
    calls, _ = install_adapter(monkeypatch, fail=private, fail_endpoint=endpoint)
    if stage == "credentials":

        def failed_load():
            raise private

        monkeypatch.setattr(smoke, "load_credentials", failed_load)
    assert smoke.main(OPT_IN) == 1
    result = output(capsys)
    assert result["status"] == "FAILED"
    assert result["reconciled"] is False
    if stage == "credentials":
        assert calls == []
    else:
        assert result["checks"][-1]["failure_category"] == ReadErrorCode.CONNECTION.value
        if stage == "orders":
            assert Endpoint.POSITIONS not in calls


def test_cli_help_never_loads_credentials(capsys):
    with pytest.raises(SystemExit) as exc:
        smoke.main(["--help"])
    assert exc.value.code == 0
    assert "--allow-paper-get" in capsys.readouterr().out
