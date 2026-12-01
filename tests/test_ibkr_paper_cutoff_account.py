"""Synthetic offline projections of the native Paper cash observer's output."""

import hashlib
import json
from decimal import Decimal

import pytest
import test_ibkr_cash_readonly_wire as cash_tests

from alphaforge.ibkr.live_quote_probe import digest
from alphaforge.ibkr.paper_cutoff_account import read_cutoff_cash

ACCOUNT = cash_tests.ACCOUNT
run = cash_tests.run
sdk = cash_tests.sdk


@pytest.mark.parametrize("mode", ["complete", "info", "missing"])
def test_summary_projection_uses_native_values_and_original_bytes(run, sdk, tmp_path, mode):
    run(mode)
    folder = next(tmp_path.rglob("result.json")).parent.resolve()
    got = read_cutoff_cash(sdk, folder, account=ACCOUNT)
    assert got.account == ACCOUNT
    assert got.available_funds == got.total_cash_value == Decimal("1234.50")
    assert got.completed_at >= got.started_at and got.completed_ns >= got.started_ns
    assert got.raw_sha256 == hashlib.sha256((folder / "raw.json").read_bytes()).hexdigest()
    assert got.result_sha256 == hashlib.sha256((folder / "result.json").read_bytes()).hexdigest()
    assert got.intent_sha256 == hashlib.sha256((folder / "intent.json").read_bytes()).hexdigest()
    assert (
        got.approval_sha256 == hashlib.sha256((folder / "approval.json").read_bytes()).hexdigest()
    )
    assert got.source_sha256 == "a" * 64 and got.deployment_sha256 == "b" * 64
    assert got.scope_sha256 == digest(json.loads((folder / "intent.json").read_bytes()))
    assert got.session == json.loads((folder / "intent.json").read_bytes())["generation"]
    assert got.client_id == 70001 and got.generation == 1 and got.cleanup_detail_available
    assert ACCOUNT not in repr(got)


@pytest.mark.parametrize(
    "mode",
    [
        "no_end",
        "duplicate",
        "error",
        "cancel_failure",
        "partial_cancel",
        "currency",
        "request",
        "negative",
    ],
)
def test_broken_source_refused(run, sdk, tmp_path, mode):
    run(mode)
    folder = next(tmp_path.rglob("result.json")).parent.resolve()
    with pytest.raises(ValueError):
        read_cutoff_cash(sdk, folder, account=ACCOUNT)


@pytest.mark.parametrize(
    "fault",
    [
        "account",
        "cross_mode",
        "packet",
        "raw_digest",
        "wire_digest",
        "source",
        "clock",
        "close",
        "funding",
        "symlink",
        "result",
    ],
)
def test_inconsistent_artifacts_refused(run, sdk, tmp_path, fault):
    run()
    folder = next(tmp_path.rglob("result.json")).parent.resolve()
    original = folder / "raw.json"
    receipt = folder / "result.json"
    raw = json.loads(original.read_bytes())
    result = json.loads(receipt.read_bytes())
    if fault == "cross_mode":
        raw["scope"]["config"]["account_updates"] = True
    if fault == "packet":
        raw["callbacks"][1]["source"] = "00"
    if fault == "source":
        raw["scope"]["sdk_source_sha256"] = "1" * 64
    if fault == "clock":
        raw["binding"]["started_ns"] -= 2_000_000_000
    if fault == "close":
        raw["lifecycle"].pop()
    if fault == "result":
        result["status"] = "NOT_COMPLETED"
    if fault == "funding":
        result["funding_admitted"] = True
    if fault == "wire_digest":
        result["wire_sha256"] = "f" * 64
    result["raw_sha256"] = "e" * 64 if fault == "raw_digest" else digest(raw)
    original.write_text(json.dumps(raw))
    receipt.write_text(json.dumps(result))
    if fault == "symlink":
        moved = folder / "other.json"
        original.rename(moved)
        original.symlink_to(moved)
    with pytest.raises((ValueError, OSError)):
        read_cutoff_cash(sdk, folder, account="DU0000022" if fault == "account" else ACCOUNT)


def test_private_reads_reject_duplicate_fields_without_sdk(tmp_path):
    directory = tmp_path.resolve()
    for name, value in [
        ("raw.json", '{"scope":{},"scope":{}}'),
        ("result.json", "{}"),
        ("intent.json", "{}"),
        ("approval.json", "{}"),
    ]:
        file = directory / name
        file.write_text(value)
        file.chmod(0o600)
    with pytest.raises(ValueError, match="duplicate_preflight_field"):
        read_cutoff_cash(None, directory, account=ACCOUNT)


@pytest.mark.parametrize("missing", ["AvailableFunds", "TotalCashValue"])
def test_completed_summary_missing_trial_field_is_rejected(
    run, sdk, monkeypatch, tmp_path, missing
):
    def partial(sdk, mode):
        return b"".join(
            cash_tests.frame(
                sdk,
                "AccountSummary",
                263,
                reqId=9001,
                account=ACCOUNT,
                tag=tag,
                value="1234.50",
                currency="USD",
            )
            for tag in cash_tests.TAGS
            if tag != missing
        ) + cash_tests.frame(sdk, "AccountSummaryEnd", 264, reqId=9001)

    monkeypatch.setattr(cash_tests, "summary", partial)
    result, *_ = run()
    assert result["status"] == "DIAGNOSTIC_READY"
    with pytest.raises(ValueError, match="cash_capture_replay"):
        read_cutoff_cash(sdk, next(tmp_path.rglob("result.json")).parent.resolve(), account=ACCOUNT)


@pytest.mark.parametrize(
    "fault",
    [
        "intent_source",
        "missing_approval",
        "scope_digest",
        "attestation",
        "after_start",
        "scope_client",
        "scope_generation",
        "scope_lease",
        "lifecycle_clock",
        "lifecycle_sequence",
        "partial_cleanup",
        "removed_detail",
        "fence_flag",
        "reader_flag",
        "false_native_close",
        "queue",
        "mixed_result",
        "unexpected_unsubscribe",
    ],
)
def test_capture_scope_and_close_faults(run, sdk, tmp_path, fault):
    run()
    folder = next(tmp_path.rglob("result.json")).parent.resolve()

    def load(name):
        return json.loads((folder / (name + ".json")).read_bytes())

    raw, result, intent, approval = (load(n) for n in ("raw", "result", "intent", "approval"))
    if fault == "intent_source":
        intent["source_sha256"] = "f" * 64
    if fault == "scope_digest":
        approval["scope_sha256"] = "f" * 64
    if fault == "attestation":
        approval["paper_identity_and_data_ready"] = "UNKNOWN"
    if fault == "after_start":
        approval["approved_at_utc"] = raw["binding"]["completed_at"]
    if fault in {"scope_client", "scope_generation", "scope_lease"}:
        if fault == "scope_client":
            intent["config"]["client_id"] += 1
        if fault == "scope_generation":
            intent["generation"] = "f" * 32
        if fault == "scope_lease":
            intent["lease_epoch"] = ""
        raw["scope"] = intent
        approval["scope_sha256"] = digest(intent)
    if fault == "lifecycle_clock":
        raw["lifecycle"][-1]["acquired_utc"] = "2000-01-01T00:00:00+00:00"
    if fault == "lifecycle_sequence":
        raw["lifecycle"][0]["acquired_ns"] = raw["lifecycle"][-1]["acquired_ns"]
    if fault == "partial_cleanup":
        result.pop("reader_joined")
    if fault == "removed_detail":
        for data in (raw, result):
            for key in ("socket_fenced", "reader_joined", "native_close_seen", "residual_ingress"):
                del data[key]
    if fault in {"fence_flag", "reader_flag", "false_native_close", "queue"}:
        for data in (raw, result):
            if fault == "queue":
                data["residual_ingress"]["waiting_packets"] = 1
            else:
                data[
                    {
                        "fence_flag": "socket_fenced",
                        "reader_flag": "reader_joined",
                        "false_native_close": "native_close_seen",
                    }[fault]
                ] = False
    if fault == "mixed_result":
        result["residual_ingress"]["capacity_waits"] += 1
    if fault == "unexpected_unsubscribe":
        result["unsubscribe_acknowledged"] = True
    result["raw_sha256"] = digest(raw)
    for name, data in (
        ("raw", raw),
        ("result", result),
        ("intent", intent),
        ("approval", approval),
    ):
        (folder / (name + ".json")).write_text(json.dumps(data))
    if fault == "missing_approval":
        (folder / "approval.json").unlink()
    with pytest.raises((ValueError, OSError)):
        read_cutoff_cash(sdk, folder, account=ACCOUNT)


@pytest.mark.parametrize(
    "fault", ["classic", "old_server", "missing_next", "late_next", "late_account"]
)
def test_projection_accepts_only_producer_handshake_and_protobuf(run, sdk, fault):
    from dataclasses import replace

    from alphaforge.ibkr.callback_bridge import Capture
    from alphaforge.ibkr.paper_cutoff_account import _summary_values

    _, _, _, observed = run()
    records = list(observed["boundary"].trace.records)
    captures = [
        Capture(**(row | {"source": bytes.fromhex(row["source"])}))
        for row in observed["raw"]["callbacks"]
    ]
    if fault == "classic":
        idx = next(
            i
            for i, r in enumerate(records)
            if r.operation == "startApi" and r.direction == "outbound"
        )
        records[idx] = replace(records[idx], data=sdk.comm.make_msg(71, True, "2\x0070001\x00\x00"))
    if fault == "old_server":
        idx = next(i for i, r in enumerate(records) if r.direction == "inbound")
        records[idx] = replace(
            records[idx], data=records[idx].data.replace(b"226\x00", b"218\x00", 1)
        )
    if fault == "missing_next":
        captures = [c for c in captures if c.name != "nextValidId"]
    if fault in {"late_next", "late_account"}:
        name = "nextValidId" if fault == "late_next" else "managedAccounts"
        captures = [
            replace(c, received_ns=records[-1].acquired_ns) if c.name == name else c
            for c in captures
        ]
    with pytest.raises(ValueError):
        _summary_values(sdk, records, captures, 70001)
