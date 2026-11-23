"""Independent adversarial review of functional-profile deltas; synthetic inputs only."""

from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D

import pytest
from test_ibkr_paper_buy_financial import T, sample

from alphaforge.ibkr.paper_buy import (
    OwnerApproval,
    PaperBuySlot,
    QuoteObservation,
    RuntimeBinding,
    digest,
    recover_slot,
    replay_slot,
)
from alphaforge.ibkr.paper_buy_financial import (
    FUNCTIONAL_PREMISES,
    FUNCTIONAL_PROFILE,
    FUNCTIONAL_TAGS,
    PROFILE,
    assess_paper_cash,
)
from alphaforge.ibkr.paper_functional_acceptance import require_rth


def functional_sample(at=T):
    proposal, observation, premises = sample()
    proposal = replace(proposal, contract=replace(proposal.contract, con_id=756733))
    observation = replace(
        observation,
        started_at=at,
        completed_at=at,
        summary=tuple((tag, "USD", D(1000)) for tag in FUNCTIONAL_TAGS),
    )
    premises = replace(premises, observed_at=at, accepted=FUNCTIONAL_PREMISES)
    return proposal, observation, premises


def assess(proposal, observation, premises, **kwargs):
    return assess_paper_cash(
        proposal,
        observation,
        premises,
        profile=FUNCTIONAL_PROFILE,
        retained_reservations=D(0),
        now=kwargs.pop("now", T),
        **kwargs,
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("con_id", 123),
        ("symbol", "QQQ"),
        ("primary_exchange", "NYSE"),
        ("multiplier", "1"),
    ],
)
def test_audit_other_strictly_valid_contracts_cannot_enter_functional(field, value):
    p, o, c = functional_sample()
    p = replace(p, contract=replace(p.contract, **{field: value}))
    p.validate()  # The rejection must come from the new narrower profile.
    with pytest.raises(ValueError, match="^functional_spy_only$"):
        assess(p, o, c)


@pytest.mark.parametrize("tag", FUNCTIONAL_TAGS)
@pytest.mark.parametrize(
    "value,code", [(D(0), "functional_positive_native_funds"), (D(104), "buy_cash_insufficient")]
)
def test_audit_both_native_balances_must_independently_cover_full_debit(tag, value, code):
    p, o, c = functional_sample()
    o = replace(o, summary=tuple((t, u, value if t == tag else v) for t, u, v in o.summary))
    with pytest.raises(ValueError, match=f"^{code}$"):
        assess(p, o, c)


@pytest.mark.parametrize(
    "summary",
    [
        (("SettledCash", "USD", D(1000)), ("TotalCashValue", "USD", D(1000))),
        (("AvailableFunds", "USD", D(1000)), ("AvailableFunds", "USD", D(1000))),
        (("AvailableFunds", "BASE", D(1000)), ("TotalCashValue", "USD", D(1000))),
        (("AvailableFunds", "USD", D(1000)),),
        tuple((tag, "USD", D(1000)) for tag in (*FUNCTIONAL_TAGS, "SettledCash")),
    ],
)
def test_audit_no_alias_duplicate_base_currency_partial_or_extra_summary(summary):
    p, o, c = functional_sample()
    with pytest.raises(ValueError, match="^buy_cash_fields$"):
        assess(p, replace(o, summary=summary), c)


@pytest.mark.parametrize(
    "field,value,code",
    [
        ("account", "DU999999", "buy_cash_binding"),
        ("client_id", 18, "buy_cash_binding"),
        ("session", "previous-session", "buy_cash_binding"),
        ("started_at", T - timedelta(seconds=60), "buy_cash_stale"),
        ("completed_at", T + timedelta(microseconds=1), "buy_cash_stale"),
        ("summary_complete", False, "buy_cash_incomplete"),
        ("positions_complete", False, "buy_cash_incomplete"),
        ("orders_complete", False, "buy_cash_incomplete"),
        ("position_count", 1, "buy_existing_activity"),
        ("open_order_count", 1, "buy_existing_activity"),
    ],
)
def test_audit_functional_does_not_relax_existing_observation_bindings(field, value, code):
    p, o, c = functional_sample()
    with pytest.raises(ValueError, match=f"^{code}$"):
        assess(p, replace(o, **{field: value}), c)


def test_audit_fee_inclusive_ceiling_and_strict_default_remain_distinct():
    p, o, c = functional_sample()
    p = replace(p, limit=D(1995), maximum_risk=D(2000))
    o = replace(o, summary=tuple((t, u, D(10000)) for t, u, _ in o.summary))
    assert assess(p, o, c).planned_debit == D(2000)
    with pytest.raises(ValueError, match="^buy_cash_insufficient$"):
        assess(replace(p, limit=D("1995.0001")), o, c)
    with pytest.raises(ValueError, match="^buy_premises_required$"):
        assess_paper_cash(p, o, c, retained_reservations=D(0), now=T)
    strict_p, strict_o, strict_c = sample()
    strict = assess_paper_cash(strict_p, strict_o, strict_c, retained_reservations=D(0), now=T)
    assert strict.outcome == "ELIGIBLE_UNDER_PAPER_PREMISES"


@pytest.mark.parametrize(
    "stamp,allowed",
    [
        ("2026-11-26T15:00:00+00:00", False),  # Thanksgiving.
        ("2026-11-27T14:29:59.999999+00:00", False),
        ("2026-11-27T14:30:00+00:00", True),
        ("2026-11-27T17:59:59.999999+00:00", True),
        ("2026-11-27T18:00:00+00:00", False),  # Early close is exclusive.
        ("2026-11-28T15:00:00+00:00", False),
        ("2026-03-09T13:30:00+00:00", True),  # DST changes UTC open.
        ("2026-03-09T20:00:00+00:00", False),
    ],
)
def test_audit_xnys_exact_boundaries(stamp, allowed):
    at = datetime.fromisoformat(stamp)
    if allowed:
        require_rth(at)
    else:
        with pytest.raises(ValueError, match="^functional_rth_required$"):
            require_rth(at)


@pytest.fixture
def functional_slot(tmp_path):
    p, o, c = functional_sample()
    clock = [T]
    binding = RuntimeBinding(
        p.account, p.client_id, p.session, "e" * 32, "a" * 64, "b" * 64, "PAPER"
    )
    slot = PaperBuySlot.create(
        tmp_path / "synthetic-slot.sqlite3",
        p,
        binding,
        clock=lambda: clock[0],
        monotonic=lambda: 100,
        financial_profile=FUNCTIONAL_PROFILE,
    )
    quote = QuoteObservation(p.contract.con_id, D(99), D(100), T, "f" * 64)

    def review():
        return slot.review(o, c, quote, 5, ())

    yield slot, review, clock
    slot.close()


def approve(slot, review):
    value = review()
    slot.approve(value, OwnerApproval(digest(value), T, T + timedelta(seconds=10)))


@pytest.mark.parametrize(
    "mutation", ["strip_profile", "unknown_profile", "settlement_claim", "strict_pass"]
)
def test_audit_persisted_profile_and_claim_downgrades_fail_replay(functional_slot, mutation):
    slot, review, _ = functional_slot
    approve(slot, review)
    header, entries, state = deepcopy(slot._store.read())
    if mutation == "strip_profile":
        del header["financial_profile"]
        code = "buy_profile_changed"
    elif mutation == "unknown_profile":
        header["financial_profile"] = "unknown-profile"
        code = "buy_profile"
    else:
        approved_review = next(payload["review"] for _, payload in entries if "review" in payload)
        approved_review[
            "settlement_status" if mutation == "settlement_claim" else "strict_contract_pass"
        ] = "VERIFIED" if mutation == "settlement_claim" else True
        code = "functional_claims"
    with pytest.raises(ValueError, match=f"^{code}$"):
        replay_slot(header, entries, state)


def test_audit_runtime_profile_cannot_silently_switch(functional_slot):
    slot, review, _ = functional_slot
    slot._financial_profile = PROFILE
    with pytest.raises(ValueError, match="^buy_profile_changed$"):
        review()


def test_audit_rth_expiry_after_durable_declaration_is_consumed(tmp_path, monkeypatch):
    at = datetime(2026, 11, 27, 17, 59, 59, tzinfo=UTC)
    p, o, c = functional_sample(at)
    clock = [at]
    binding = RuntimeBinding(
        p.account, p.client_id, p.session, "e" * 32, "a" * 64, "b" * 64, "PAPER"
    )
    path = tmp_path / "synthetic-close.sqlite3"
    slot = PaperBuySlot.create(
        path,
        p,
        binding,
        clock=lambda: clock[0],
        monotonic=lambda: 100 + int((clock[0] - at).total_seconds() * 1_000_000_000),
        financial_profile=FUNCTIONAL_PROFILE,
    )
    quote = QuoteObservation(p.contract.con_id, D(99), D(100), at, "f" * 64)

    def review():
        return slot.review(o, c, quote, 5, ())

    value = review()
    slot.approve(value, OwnerApproval(digest(value), at, at + timedelta(seconds=10)))
    original = slot._store.append

    def cross_close(kind, payload, state):
        result = original(kind, payload, state)
        if payload.get("event") == "send_declaration":
            clock[0] += timedelta(seconds=1)
        return result

    monkeypatch.setattr(slot._store, "append", cross_close)
    sent = []
    try:
        with pytest.raises(ValueError, match="^functional_rth_required$"):
            slot.dispatch(review, sent.append)
        with pytest.raises(ValueError, match="^buy_unapproved_or_used$"):
            slot.dispatch(review, sent.append)
        assert not sent
    finally:
        slot.close()
    recovered = recover_slot(path)
    assert recovered["status"] == "UNKNOWN"
    assert recovered["transmission"] == "POTENTIALLY_SENT"
    assert recovered["reserved_cash"] == D(100) and recovered["reserved_fees"] == D(5)
    assert recovered["financial_profile"] == FUNCTIONAL_PROFILE
    assert recovered["settlement_status"] == recovered["financing_status"] == "NOT_VERIFIED"
    assert recovered["strict_contract_pass"] is False
    assert not recovered["reservation_released"] and not recovered["execution_authorized"]


@pytest.mark.parametrize(
    "successor,wrong_root,code",
    [
        (False, False, "functional_canonical_successor_required"),
        (True, True, "functional_canonical_root_required"),
    ],
)
def test_audit_new_profile_rejects_fresh_slot_and_alternate_runtime_root(
    tmp_path, monkeypatch, successor, wrong_root, code
):
    import alphaforge.ibkr.paper_buy_workflow as workflow
    from alphaforge.ibkr.paper_buy_runtime import run_once

    canonical = tmp_path / "synthetic-canonical"
    monkeypatch.setattr(workflow, "canonical_root", lambda: canonical)
    root = tmp_path / "synthetic-other" if wrong_root else canonical
    checks = []
    with pytest.raises(ValueError, match="^stage=RUNTIME code=unexpected_failure$") as caught:
        run_once(
            functional_sample()[0],
            None,
            root=root,
            source_sha256="a" * 64,
            deployment_sha256="b" * 64,
            terminal=None,
            source_check=lambda: checks.append(1),
            _successor=successor,
            financial_profile=FUNCTIONAL_PROFILE,
        )
    assert str(caught.value.__context__) == code
    assert not checks and not canonical.exists() and not root.exists()


@pytest.fixture
def sdk(request):
    try:
        return request.getfixturevalue("pinned_readiness_sdk")
    except pytest.FixtureLookupError:
        pytest.skip("requires the pinned-SDK socket-denying verifier")


@pytest.mark.parametrize(
    "attack",
    [
        "wrong_request",
        "wrong_account",
        "wrong_currency",
        "settled_alias",
        "duplicate",
        "after_end",
        "missing_end_tag",
        "wrong_end_request",
        "nan",
        "negative",
    ],
)
def test_audit_native_functional_callbacks_fail_closed_with_precise_diagnostics(sdk, attack):
    from alphaforge.ibkr.paper_buy_runtime import _CaptureSession

    p = functional_sample()[0]
    capture = _CaptureSession(sdk, p, financial_profile=FUNCTIONAL_PROFILE)
    good = (9001, p.account, "AvailableFunds", "1000", "USD")
    args, callback, code = good, "accountSummary", "buy_summary"
    if attack in {"duplicate", "after_end", "missing_end_tag", "wrong_end_request"}:
        capture.receive("accountSummary", good, {})
    if attack == "wrong_request":
        args = (9002, *good[1:])
    elif attack == "wrong_account":
        args = (9001, "DU999999", *good[2:])
    elif attack == "wrong_currency":
        args = (*good[:4], "BASE")
    elif attack == "settled_alias":
        args = (*good[:2], "SettledCash", *good[3:])
    elif attack == "after_end":
        capture.receive("accountSummary", (9001, p.account, "TotalCashValue", "1000", "USD"), {})
        capture.receive("accountSummaryEnd", (9001,), {})
    elif attack in {"missing_end_tag", "wrong_end_request"}:
        callback, code = "accountSummaryEnd", "buy_summary_end"
        args = (9002 if attack == "wrong_end_request" else 9001,)
    elif attack in {"nan", "negative"}:
        args = (*good[:3], "NaN" if attack == "nan" else "-1", "USD")
        code = "buy_summary_amount"
    with pytest.raises(ValueError, match=f"^{code}$"):
        capture.receive(callback, args, {})
    assert capture.failed and not capture.ready()


def test_audit_native_zero_is_not_promoted_to_positive_capacity(sdk):
    from alphaforge.ibkr.paper_buy_runtime import _CaptureSession

    p, _, c = functional_sample()
    capture = _CaptureSession(sdk, p, financial_profile=FUNCTIONAL_PROFILE)
    for tag in FUNCTIONAL_TAGS:
        capture.receive("accountSummary", (9001, p.account, tag, "0", "USD"), {})
    for callback, args in (
        ("accountSummaryEnd", (9001,)),
        ("positionEnd", ()),
        ("openOrderEnd", ()),
    ):
        capture.receive(callback, args, {})
    observation = capture.financial()
    now = observation.completed_at
    c = replace(c, observed_at=now)
    assert all(value == 0 for _, _, value in observation.summary)
    with pytest.raises(ValueError, match="^functional_positive_native_funds$"):
        assess(p, observation, c, now=now)


@pytest.mark.parametrize("partial", [False, True])
def test_audit_early_close_at_actual_physical_write_guard(
    sdk, request, tmp_path, monkeypatch, partial
):
    """Advance UTC at settimeout/send, after serialization and core admission."""
    import time

    import alphaforge.ibkr.runtime_lease as leases
    from alphaforge.ibkr.paper_buy_runtime import (
        _BuyActivation,
        _BuyBoundary,
        _CaptureSession,
        _Config,
        _sdk_order,
    )
    from alphaforge.ibkr.runtime_lease import LocalClientLease

    monkeypatch.setattr(leases, "LEASE_ROOT", tmp_path / "synthetic-leases")
    at = datetime(2026, 11, 27, 17, 59, 59, tzinfo=UTC)
    p, observation, premises = functional_sample(at)
    clock = [at]
    binding = RuntimeBinding(
        p.account, p.client_id, p.session, "e" * 32, "a" * 64, "b" * 64, "PAPER"
    )
    path = tmp_path / "synthetic-physical.sqlite3"
    slot = PaperBuySlot.create(
        path,
        p,
        binding,
        clock=lambda: clock[0],
        monotonic=lambda: 100 + int((clock[0] - at).total_seconds() * 1_000_000_000),
        financial_profile=FUNCTIONAL_PROFILE,
    )
    quote = QuoteObservation(p.contract.con_id, D(99), D(100), at, "f" * 64)

    def review():
        return slot.review(observation, premises, quote, 300, ())

    value = review()
    slot.approve(value, OwnerApproval(digest(value), at, at + timedelta(seconds=10)))
    peer = request.getfixturevalue("readiness_fake_socket")(
        version=226, account=p.account, reply=lambda *_: b""
    )
    lease = LocalClientLease(p.client_id)
    capture = _CaptureSession(sdk, p, financial_profile=FUNCTIONAL_PROFILE)
    boundary = _BuyBoundary(
        sdk,
        capture.wrapper(),
        lease,
        config=_Config(p.account, p.client_id),
        activation=_BuyActivation(lambda: None, test_factory=lambda: peer),
        deadline_ns=time.monotonic_ns() + 30_000_000_000,
        clock=time.monotonic_ns,
    )
    writes = []
    try:
        boundary.invoke("startApi")
        contract, order = _sdk_order(p, 300)
        args = (300, contract, order)
        boundary.order_args = args
        encode = sdk.client.placeOrder.__globals__["createPlaceOrderRequestProto"]
        boundary.order_payload = encode(*args).SerializeToString()
        boundary.activation.check = lambda: slot._check_approval(value)
        original_timeout, original_send = peer.settimeout, peer.send

        def timeout(seconds):
            if boundary._active == "placeOrder" and not partial:
                clock[0] = at + timedelta(seconds=1)
            return original_timeout(seconds)

        def send(packet):
            writes.append(packet[:1])
            count = original_send(packet[:1])
            clock[0] = at + timedelta(seconds=1)
            return count

        monkeypatch.setattr(peer, "settimeout", timeout)
        monkeypatch.setattr(peer, "send", send)
        with pytest.raises(ValueError, match="^buy_broker_error$") as caught:
            slot.dispatch(review, lambda _: boundary.invoke("placeOrder", args))
        causes = []
        error = caught.value
        while error is not None:
            causes.append(str(error))
            error = error.__context__
        assert "functional_rth_required" in causes
        assert len(writes) == int(partial)
        assert not [code for code, _ in peer.frames if code == 203]
        assert boundary.connection.writes["placeOrder"].completed_record is None
        with pytest.raises(ValueError, match="^buy_unapproved_or_used$"):
            slot.dispatch(review, lambda _: boundary.invoke("placeOrder", args))
    finally:
        boundary.close()
        lease.close()
        slot.close()
    recovered = recover_slot(path)
    assert recovered["transmission"] == "POTENTIALLY_SENT"
    assert recovered["reserved_cash"] == D(100) and recovered["reserved_fees"] == D(5)
    assert not recovered["reservation_released"] and not recovered["execution_authorized"]
