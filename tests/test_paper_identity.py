"""First-use identity tests: synthetic credentials and account responses, no network."""

import json
import os
import socket
import stat
import warnings
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from alphaforge.paper import paper_identity as pins
from alphaforge.paper import readonly_bootstrap as bootstrap
from alphaforge.paper import readonly_smoke as smoke
from alphaforge.paper.alpaca_readonly import AlpacaPaperReadOnly, PaperHTTPTransport
from alphaforge.paper.readonly_models import (
    Endpoint,
    PaperDiscoveryConfig,
    PaperReadConfig,
    ReadErrorCode,
    ReadOnlyError,
    ReadRequest,
)
from alphaforge.verification.alpaca import Credentials

ID = "00000000-0000-0000-0000-000000001234"
OTHER = "00000000-0000-0000-0000-000000005678"
NUMBER = "PA1234567"
CREDS = Credentials("IDENTITY-DUMMY-KEY", "IDENTITY-DUMMY-SECRET")
OPT_IN = ["--allow-account-discovery", "--paper-host", "paper-api.alpaca.markets"]
SMOKE_ARGS = [
    "--allow-paper-get",
    "--paper-host",
    "paper-api.alpaca.markets",
    "--use-local-paper-identity",
]


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    def forbidden(*args, **kwargs):
        pytest.fail("real credentials, terminal input and network forbidden")

    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(bootstrap, "load_credentials", forbidden)
    monkeypatch.setattr(smoke, "load_credentials", forbidden)
    monkeypatch.setattr(bootstrap.getpass, "getpass", forbidden)
    monkeypatch.setattr(pins.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0))


def assert_output(capsys):
    captured = capsys.readouterr()
    for private in (ID, OTHER, NUMBER, CREDS.key, CREDS.secret, "PRIVATE-RESPONSE"):
        assert private not in captured.out + captured.err
    return json.loads(captured.out)


def setup_response(monkeypatch, data=None, *, status=200, failure=None):
    calls, loads = [], []
    monkeypatch.setattr(bootstrap.getpass, "getpass", lambda prompt: NUMBER)

    def load():
        loads.append(True)
        return CREDS

    class Fake:
        def get(self, request, config):
            assert type(config) is PaperDiscoveryConfig
            assert config.expected_account_number == NUMBER
            assert config.credentials is CREDS and config.enabled
            assert request.endpoint is Endpoint.ACCOUNT
            assert request.method == "GET" and request.query is None
            calls.append(request)
            if failure:
                raise failure
            payload = {"id": ID, "account_number": NUMBER} if data is None else data
            return status, payload if type(payload) is bytes else json.dumps(payload).encode()

    monkeypatch.setattr(bootstrap, "load_credentials", load)
    monkeypatch.setattr(bootstrap, "PaperHTTPTransport", Fake)
    return calls, loads


def pin_file():
    from pathlib import Path

    return Path(pins.DIRECTORY) / pins.FILENAME


def test_default_bootstrap_and_smoke_never_prompt_load_or_create(capsys):
    assert bootstrap.main([]) == 0
    assert assert_output(capsys)["status"] == "DRY_RUN"
    assert smoke.main(["--use-local-paper-identity"]) == 0
    assert assert_output(capsys)["status"] == "DRY_RUN"
    assert not pin_file().parent.exists()


@pytest.mark.parametrize(
    "host",
    [
        None,
        "api.alpaca.markets",
        "https://paper-api.alpaca.markets",
        "paper-api.alpaca.markets:443",
        "paper-api.alpaca.markets.evil",
    ],
)
def test_host_rejected_before_prompt_and_credentials(capsys, host):
    args = ["--allow-account-discovery"] + (["--paper-host", host] if host else [])
    assert bootstrap.main(args) == 1
    assert assert_output(capsys)["status"] == "FAILED"
    assert not pin_file().exists()


def test_success_private_pin_and_explicit_cleanup(monkeypatch, capsys):
    calls, loads = setup_response(monkeypatch)
    assert bootstrap.main(OPT_IN) == 0
    assert assert_output(capsys)["status"] == "IDENTITY_PINNED"
    assert len(calls) == len(loads) == 1
    assert stat.S_IMODE(pin_file().stat().st_mode) == 0o600
    assert stat.S_IMODE(pin_file().parent.stat().st_mode) == 0o700
    assert pins.load_identity() == ID
    payload = pin_file().read_bytes()
    for private in (NUMBER, CREDS.key, CREDS.secret, "PRIVATE-RESPONSE"):
        assert private.encode() not in payload
    assert set(json.loads(payload)) == {
        "schema_version",
        "paper_host",
        "account_id",
        "identity_check",
    }
    assert not list(pin_file().parent.glob(".pending-*"))
    assert bootstrap.main(["--forget-local-identity"]) == 0
    assert assert_output(capsys)["status"] == "LOCAL_IDENTITY_REMOVED"
    assert not pin_file().exists() and len(calls) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"account_number": "PA7654321"},
        {"account_number": None},
        {"account_number": 1234567},
        {"account_number": "PA1234567 "},
        {"id": "invalid"},
        {"id": None},
        {"id": "00000000-0000-0000-0000-000000000000"},
        {"id": ID, "extra": CREDS.secret},
    ],
)
def test_bad_identities_and_sensitive_payload_never_publish(monkeypatch, capsys, changes):
    calls, _ = setup_response(monkeypatch, {"id": ID, "account_number": NUMBER, **changes})
    assert bootstrap.main(OPT_IN) == 1
    assert assert_output(capsys)["status"] == "FAILED"
    assert len(calls) == 1 and not pin_file().exists()


@pytest.mark.parametrize(
    "payload",
    [
        b"{}",
        b"[]",
        b"null",
        b"invalid",
        b'{"id":"bad","id":"bad2"}',
        b'{"account_number":"PA1234567"}',
        b'{"id":"00000000-0000-0000-0000-000000001234"}',
    ],
)
def test_missing_and_ambiguous_responses_fail_closed(monkeypatch, capsys, payload):
    setup_response(monkeypatch, payload)
    assert bootstrap.main(OPT_IN) == 1
    assert assert_output(capsys)["status"] == "FAILED"
    assert not pin_file().exists()


@pytest.mark.parametrize(
    "status,category",
    [
        (401, "authentication_failed"),
        (403, "authorization_failed"),
        (429, "rate_limited"),
        (503, "server_error"),
        (302, "redirect_rejected"),
    ],
)
def test_http_failures_single_attempt(monkeypatch, capsys, status, category):
    calls, _ = setup_response(monkeypatch, CREDS.secret.encode(), status=status)
    assert bootstrap.main(OPT_IN) == 1
    assert assert_output(capsys)["failure_category"] == category
    assert len(calls) == 1 and not pin_file().exists()


def test_network_exception_text_never_printed(monkeypatch, capsys):
    setup_response(monkeypatch, failure=OSError(f"{CREDS.secret} {ID}"))
    assert bootstrap.main(OPT_IN) == 1
    assert assert_output(capsys)["status"] == "FAILED"
    assert not pin_file().exists()


@pytest.mark.parametrize("number", ["", " PA1234567", "PA1234567\n", "x" * 33, "１２３", None])
def test_bad_operator_input_fails_before_credentials(monkeypatch, capsys, number):
    monkeypatch.setattr(bootstrap.getpass, "getpass", lambda prompt: number)
    assert bootstrap.main(OPT_IN) == 1
    assert assert_output(capsys)["status"] == "FAILED"
    assert not pin_file().exists()


def test_non_tty_echo_fallback_is_prohibited(monkeypatch, capsys):
    def no_echo(prompt):
        warnings.warn("echo unavailable", bootstrap.getpass.GetPassWarning, stacklevel=1)
        pytest.fail("must stop before echo fallback")

    monkeypatch.setattr(bootstrap.getpass, "getpass", no_echo)
    assert bootstrap.main(OPT_IN) == 1
    assert assert_output(capsys)["status"] == "FAILED"


def test_existing_pin_preserved_and_no_second_get(monkeypatch, capsys):
    calls, loads = setup_response(monkeypatch)
    assert bootstrap.main(OPT_IN) == 0
    assert_output(capsys)
    before = pin_file().read_bytes()
    assert bootstrap.main(OPT_IN) == 1
    assert assert_output(capsys)["status"] == "FAILED"
    assert len(calls) == len(loads) == 1
    assert pin_file().read_bytes() == before


@pytest.mark.parametrize("target", ["directory", "file"])
def test_symlink_rejected_before_network(monkeypatch, tmp_path, capsys, target):
    calls, loads = setup_response(monkeypatch)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir(mode=0o700)
    if target == "directory":
        pin_file().parent.symlink_to(elsewhere, target_is_directory=True)
    else:
        pin_file().parent.mkdir(mode=0o700)
        (elsewhere / "target").write_text("preserve")
        pin_file().symlink_to(elsewhere / "target")
    assert bootstrap.main(OPT_IN) == 1
    assert assert_output(capsys)["status"] == "FAILED"
    assert not calls and not loads


def test_not_ignored_fails_before_credentials(monkeypatch, capsys):
    calls, loads = setup_response(monkeypatch)
    monkeypatch.setattr(pins.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=1))
    assert bootstrap.main(OPT_IN) == 1
    assert assert_output(capsys)["status"] == "FAILED"
    assert not calls and not loads


@pytest.mark.parametrize("mode", [0o644, 0o666])
def test_insecure_file_permissions_rejected_by_smoke(monkeypatch, capsys, mode):
    setup_response(monkeypatch)
    assert bootstrap.main(OPT_IN) == 0
    assert_output(capsys)
    pin_file().chmod(mode)
    assert smoke.main(SMOKE_ARGS) == 2
    assert assert_output(capsys)["status"] == "FAILED"


def test_insecure_directory_rejected_before_get(monkeypatch, capsys):
    calls, loads = setup_response(monkeypatch)
    pin_file().parent.mkdir(mode=0o755)
    assert bootstrap.main(OPT_IN) == 1
    assert assert_output(capsys)["status"] == "FAILED"
    assert not calls and not loads


@pytest.mark.parametrize("payload", [b"{}", b"not-json", b'{"schema_version":true}', b"x" * 1025])
def test_corrupted_local_pin_does_not_load_credentials(monkeypatch, capsys, payload):
    setup_response(monkeypatch)
    assert bootstrap.main(OPT_IN) == 0
    assert_output(capsys)
    pin_file().write_bytes(payload)
    assert smoke.main(SMOKE_ARGS) == 2
    assert assert_output(capsys)["status"] == "FAILED"


@pytest.mark.parametrize("stage", ["file_fsync", "directory_fsync", "publish_link"])
def test_failed_publication_leaves_no_usable_pin(monkeypatch, capsys, stage):
    setup_response(monkeypatch)
    actual_fsync = pins.os.fsync

    def fail_fsync(fd):
        directory = stat.S_ISDIR(os.fstat(fd).st_mode)
        if (stage == "directory_fsync" and directory) or (stage == "file_fsync" and not directory):
            raise OSError(CREDS.secret)
        return actual_fsync(fd)

    monkeypatch.setattr(pins.os, "fsync", fail_fsync)
    if stage == "publish_link":

        def failed_link(*a, **k):
            raise OSError(CREDS.secret)

        monkeypatch.setattr(pins.os, "link", failed_link)
    assert bootstrap.main(OPT_IN) == 1
    assert assert_output(capsys)["status"] == "FAILED"
    assert not pin_file().exists()
    assert not list(pin_file().parent.glob(".pending-*"))


@pytest.mark.parametrize("match", [True, False])
def test_smoke_reuses_pin_and_still_checks_response_uuid(monkeypatch, capsys, match):
    setup_response(monkeypatch)
    assert bootstrap.main(OPT_IN) == 0
    assert_output(capsys)
    calls = []
    account = dict(
        id=ID if match else OTHER,
        status="ACTIVE",
        currency="USD",
        cash="2000",
        buying_power="2000",
        trading_blocked=False,
        transfers_blocked=False,
        account_blocked=False,
        trade_suspended_by_user=False,
    )

    class Fake:
        def get(self, request, config):
            assert type(config) is PaperReadConfig and config.account_id == ID
            calls.append(request)
            return 200, json.dumps(account if request.endpoint is Endpoint.ACCOUNT else []).encode()

    def client(config):
        return AlpacaPaperReadOnly(
            config, transport=Fake(), clock=lambda: datetime(2026, 11, 10, tzinfo=UTC)
        )

    monkeypatch.setattr(smoke, "load_credentials", lambda: CREDS)
    monkeypatch.setattr(smoke, "AlpacaPaperReadOnly", client)
    assert smoke.main(SMOKE_ARGS) == (0 if match else 1)
    result = assert_output(capsys)
    assert not result["reconciled"] and not result["atomic"]
    if not match:
        assert result["checks"][0]["failure_category"] == "account_identity_mismatch"
        assert len(calls) == 1


@pytest.mark.parametrize("endpoint", [Endpoint.ORDERS, Endpoint.POSITIONS])
def test_discovery_config_cannot_read_other_endpoints(endpoint):
    from alphaforge.paper.readonly_models import OrdersQuery

    config = PaperDiscoveryConfig(enabled=True, credentials=CREDS, expected_account_number=NUMBER)
    request = ReadRequest(endpoint, OrdersQuery() if endpoint is Endpoint.ORDERS else None)
    with pytest.raises(ReadOnlyError) as exc:
        PaperHTTPTransport().get(request, config)
    assert exc.value.code is ReadErrorCode.FORBIDDEN
    with pytest.raises(ReadOnlyError):
        AlpacaPaperReadOnly(config)


def test_discovery_default_offline():
    with pytest.raises(ReadOnlyError) as exc:
        PaperHTTPTransport().get(ReadRequest(Endpoint.ACCOUNT), PaperDiscoveryConfig())
    assert exc.value.code is ReadErrorCode.OFFLINE


@pytest.mark.parametrize("status", [200, 302])
def test_real_discovery_transport_uses_one_fixed_tls_get(monkeypatch, capsys, status):
    import ssl

    calls = []
    monkeypatch.setattr(bootstrap.getpass, "getpass", lambda prompt: NUMBER)
    monkeypatch.setattr(bootstrap, "load_credentials", lambda: CREDS)
    monkeypatch.setenv("HTTPS_PROXY", "https://untrusted.invalid")

    class Connection:
        def __init__(self, host, *, timeout, context):
            assert host == "paper-api.alpaca.markets" and timeout == 3.0
            assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
            self.sock = SimpleNamespace(settimeout=lambda value: None)

        def connect(self):
            pass

        def request(self, method, path, headers):
            assert method == "GET" and path == "/v2/account"
            assert headers["APCA-API-KEY-ID"] == CREDS.key
            assert headers["APCA-API-SECRET-KEY"] == CREDS.secret
            calls.append((method, path))

        def getresponse(self):
            def read(limit):
                assert status == 200
                return json.dumps({"id": ID, "account_number": NUMBER}).encode()

            def header(name):
                assert name != "Location"
                return None

            return SimpleNamespace(status=status, read=read, getheader=header)

        def close(self):
            pass

    monkeypatch.setattr("alphaforge.paper.alpaca_readonly.http.client.HTTPSConnection", Connection)
    assert bootstrap.main(OPT_IN) == (0 if status == 200 else 1)
    result = assert_output(capsys)
    assert result["status"] == ("IDENTITY_PINNED" if status == 200 else "FAILED")
    assert len(calls) == 1


@pytest.mark.parametrize(
    "change",
    [
        {"schema_version": 2},
        {"schema_version": True},
        {"paper_host": "api.alpaca.markets"},
        {"identity_check": "unchecked"},
        {"account_id": "invalid"},
        {"extra": "PRIVATE-RESPONSE"},
    ],
)
def test_local_identity_schema_changes_rejected(monkeypatch, capsys, change):
    setup_response(monkeypatch)
    assert bootstrap.main(OPT_IN) == 0
    assert_output(capsys)
    data = json.loads(pin_file().read_bytes())
    pin_file().write_text(json.dumps({**data, **change}))
    assert smoke.main(SMOKE_ARGS) == 2
    assert assert_output(capsys)["status"] == "FAILED"


def test_local_duplicate_keys_rejected(monkeypatch, capsys):
    setup_response(monkeypatch)
    assert bootstrap.main(OPT_IN) == 0
    assert_output(capsys)
    original = pin_file().read_text()
    pin_file().write_text('{"account_id":"invalid",' + original[1:])
    assert smoke.main(SMOKE_ARGS) == 2
    assert assert_output(capsys)["status"] == "FAILED"


@pytest.mark.parametrize("kind", ["hardlink", "symlink"])
def test_alias_identity_file_rejected_before_credentials(monkeypatch, capsys, kind):
    setup_response(monkeypatch)
    assert bootstrap.main(OPT_IN) == 0
    assert_output(capsys)
    alternate = pin_file().with_name("other.json")
    if kind == "hardlink":
        os.link(pin_file(), alternate)
    else:
        pin_file().rename(alternate)
        pin_file().symlink_to(alternate.name)
    assert smoke.main(SMOKE_ARGS) == 2
    assert assert_output(capsys)["status"] == "FAILED"


def test_missing_identity_file_does_not_load_credentials(capsys):
    assert smoke.main(SMOKE_ARGS) == 2
    assert assert_output(capsys)["status"] == "FAILED"


def test_exclusive_publish_preserves_first_pin():
    with pins.identity_directory(create=True) as fd:
        pins.publish_identity(fd, ID)
        before = pin_file().read_bytes()
        with pytest.raises(FileExistsError):
            pins.publish_identity(fd, OTHER)
        assert pin_file().read_bytes() == before
        assert not list(pin_file().parent.glob(".pending-*"))
    assert pins.load_identity() == ID


def test_uuid_and_account_number_never_needed_in_cli_history(monkeypatch, capsys):
    setup_response(monkeypatch)
    assert all(
        private not in " ".join(OPT_IN + SMOKE_ARGS) for private in (ID, NUMBER, CREDS.secret)
    )
    assert bootstrap.main(OPT_IN) == 0
    assert_output(capsys)
