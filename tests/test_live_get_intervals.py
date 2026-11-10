"""Original receipt-interval mutations must fail before owned consumption."""

from dataclasses import replace
from datetime import timedelta

import pytest
from test_live_get_session import isolation, setup

from alphaforge.paper import live_get_session as module
from alphaforge.paper.alpaca_readonly import PaperHTTPTransport
from alphaforge.paper.readonly_models import ReadOnlyError


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    isolation.__wrapped__(monkeypatch)


def captured(monkeypatch):
    session, fake, clock, _, _ = setup(monkeypatch)

    def get(self, request, config):
        response = fake.get(request, config)
        clock.advance(timedelta(milliseconds=10))
        return response

    monkeypatch.setattr(PaperHTTPTransport, "get", get)
    return session, session.collect(), clock


@pytest.mark.parametrize("field", ["started_at", "completed_at", "started_ns", "completed_ns"])
def test_original_validly_bounded_interval_mutation_is_rejected(monkeypatch, field):
    session, handle, _ = captured(monkeypatch)
    original = session._receipts[1]
    delta = timedelta(microseconds=1) if field.endswith("_at") else 1
    changed = (
        getattr(original, field) + delta
        if field.startswith("started")
        else getattr(original, field) - delta
    )
    session._receipts[1] = replace(original, **{field: changed})
    with pytest.raises(ReadOnlyError):
        result = session.consume(handle)
        print({"mutated": field, "consumed": result.outcome.value})


@pytest.mark.parametrize("field", ["started_at", "completed_at", "started_ns", "completed_ns"])
@pytest.mark.parametrize(
    "kind", ["string", "tuple", "bool", "none", "naive_or_negative", "future_or_overflow"]
)
def test_interval_type_and_bound_substitutions_fail_closed(monkeypatch, field, kind):
    session, handle, clock = captured(monkeypatch)
    original = session._receipts[0]
    value = getattr(original, field)
    replacements = {
        "string": str(value),
        "tuple": ("timestamp", str(value)),
        "bool": True,
        "none": None,
        "naive_or_negative": value.replace(tzinfo=None) if field.endswith("_at") else -1,
        "future_or_overflow": clock.at + timedelta(days=1) if field.endswith("_at") else 2**63,
    }
    session._receipts[0] = replace(original, **{field: replacements[kind]})
    with pytest.raises(ReadOnlyError):
        session.consume(handle)
    assert session._revoked and session._handle is None
    assert not session._receipts and not session._acquisitions


def test_coordinated_but_plausible_receipt_interval_shift_is_not_accepted(monkeypatch):
    session, handle, _ = captured(monkeypatch)
    receipt = session._receipts[2]
    delta = timedelta(microseconds=1)
    session._receipts[2] = replace(
        receipt,
        started_at=receipt.started_at + delta,
        completed_at=receipt.completed_at + delta,
        started_ns=receipt.started_ns + 1000,
        completed_ns=receipt.completed_ns + 1000,
    )
    with pytest.raises(ReadOnlyError):
        session.consume(handle)


@pytest.mark.parametrize(
    "mutation", ["missing", "extra", "swapped", "bad_shape", "clock_order", "request"]
)
def test_original_capture_trace_is_complete_and_request_associated(monkeypatch, mutation):
    session, handle, _ = captured(monkeypatch)
    request, start, end = session._acquisitions[0]
    if mutation == "missing":
        session._acquisitions.pop()
    elif mutation == "extra":
        session._acquisitions.append(session._acquisitions[-1])
    elif mutation == "swapped":
        session._acquisitions[0], session._acquisitions[1] = (
            session._acquisitions[1],
            session._acquisitions[0],
        )
    elif mutation == "bad_shape":
        session._acquisitions[0] = (request, start)
    elif mutation == "clock_order":
        session._acquisitions[0] = (request, (start[0], start[2] + 1, start[2]), end)
    else:
        vars(request)["method"] = "POST"
    with pytest.raises(ReadOnlyError):
        session.consume(handle)


def test_receipt_request_is_detached_from_original_capture_request(monkeypatch):
    session, handle, _ = captured(monkeypatch)
    for receipt, (original, start, end) in zip(
        session._receipts, session._acquisitions, strict=True
    ):
        assert receipt.request == original and receipt.request is not original
        if original.query is not None:
            assert receipt.request.query is not original.query
        assert (
            receipt.started_at,
            receipt.completed_at,
            receipt.started_ns,
            receipt.completed_ns,
        ) == (start[0], end[0], start[1], end[2])
    assert session.consume(handle).outcome.value == "INDETERMINATE"
    session.close()
    assert not session._acquisitions


def test_interval_rejection_precedes_bridge_consumption(monkeypatch):
    session, handle, _ = captured(monkeypatch)
    receipt = session._receipts[-1]
    session._receipts[-1] = replace(receipt, completed_ns=receipt.completed_ns - 1)
    calls = []

    def forbidden(*args, **kwargs):
        calls.append(1)
        raise AssertionError("Bridge must not receive malformed receipt intervals")

    monkeypatch.setattr(module, "bridge_paper_observations", forbidden)
    with pytest.raises(ReadOnlyError):
        session.consume(handle)
    assert not calls


def test_invalid_interval_prevents_collection_handle_publication(monkeypatch):
    session, _, _, _, _ = setup(monkeypatch)
    original = session._verify

    def verify():
        receipt = session._receipts[0]
        session._receipts[0] = replace(receipt, started_ns=receipt.started_ns + 1)
        return original()

    session._verify = verify
    with pytest.raises(ReadOnlyError):
        session.collect()
    assert session._handle is None and not session._acquisitions
