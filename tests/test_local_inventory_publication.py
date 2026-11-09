"""Synthetic publication-boundary probes; no broker or real database access."""

from dataclasses import replace
from datetime import timedelta

import pytest
import test_local_inventory as inventory
from test_local_inventory_security import closed_fixture

import alphaforge.paper.local_inventory as subject


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    inventory.offline.__wrapped__(monkeypatch)


@pytest.mark.parametrize("constructor", ["LocalReadinessEvidence", "InventoryReport"])
@pytest.mark.parametrize("limit", ["registration", "owner", "duration"])
def test_constructor_delay_discards_expired_candidate(tmp_path, monkeypatch, constructor, limit):
    s, expected = closed_fixture(tmp_path)
    start = s.at
    if limit == "owner":
        start = s.core._adapter._owner.expires_at - timedelta(seconds=0.3)
        expected = replace(expected, verified_at=start, expires_at=start + timedelta(seconds=10))
    elif limit == "registration":
        expected = replace(expected, expires_at=start + timedelta(seconds=0.3))
    else:
        expected = replace(expected, max_collection_span=timedelta(seconds=0.3))
    now = [start]
    original = getattr(subject, constructor)
    delays = []

    def delayed(*args, **kwargs):
        candidate = original(*args, **kwargs)
        # Delay only the evidence-bearing candidate, not a failure report.
        if constructor == "LocalReadinessEvidence" or candidate.evidence is not None:
            delays.append(True)
            now[0] += timedelta(seconds=0.4)
        return candidate

    monkeypatch.setattr(subject, constructor, delayed)
    before = inventory.manifest(tmp_path)
    report = subject.inspect_local_inventory(expected, clock=lambda: now[0])
    assert delays == [True]
    assert report.evidence is None
    assert report.code is subject.InventoryCode.INVALID
    assert inventory.manifest(tmp_path) == before


@pytest.mark.parametrize("constructor", ["LocalReadinessEvidence", "InventoryReport"])
@pytest.mark.parametrize("limit", ["registration", "owner", "duration"])
@pytest.mark.parametrize("wall_advances", [False, True])
def test_real_monotonic_constructor_delay(tmp_path, monkeypatch, constructor, limit, wall_advances):
    import time

    s, expected = closed_fixture(tmp_path)
    start = s.at
    if limit == "owner":
        start = s.core._adapter._owner.expires_at - timedelta(seconds=0.3)
        expected = replace(expected, verified_at=start, expires_at=start + timedelta(seconds=10))
    elif limit == "registration":
        expected = replace(expected, expires_at=start + timedelta(seconds=0.3))
    else:
        expected = replace(expected, max_collection_span=timedelta(seconds=0.3))
    original = getattr(subject, constructor)
    delays = []

    def delayed(*args, **kwargs):
        result = original(*args, **kwargs)
        if constructor == "LocalReadinessEvidence" or result.evidence is not None:
            delays.append(True)
            time.sleep(0.4)
        return result

    monkeypatch.setattr(subject, constructor, delayed)
    origin = time.monotonic()
    before = inventory.manifest(tmp_path)
    report = subject.inspect_local_inventory(
        expected,
        clock=lambda: start + timedelta(seconds=time.monotonic() - origin if wall_advances else 0),
    )
    assert delays == [True]
    assert report.evidence is None and report.code is subject.InventoryCode.INVALID
    assert inventory.manifest(tmp_path) == before


@pytest.mark.parametrize("stage", ["final_source", "cleanup", "terminal_clock"])
def test_every_late_blocking_operation_is_before_terminal_gate(tmp_path, monkeypatch, stage):
    import os

    s, expected = closed_fixture(tmp_path)
    expected = replace(expected, expires_at=s.at + timedelta(seconds=0.3))
    now = [s.at]
    operations = []
    if stage == "final_source":
        original = subject._file_digest

        def digest(*args):
            result = original(*args)
            operations.append(True)
            if len(operations) == 3:  # Revalidation after both constructors.
                now[0] += timedelta(seconds=0.4)
            return result

        monkeypatch.setattr(subject, "_file_digest", digest)
    elif stage == "cleanup":
        original = os.close

        def close(fd):
            original(fd)
            operations.append(True)
            now[0] += timedelta(seconds=0.4)

        monkeypatch.setattr(os, "close", close)
    calls = []

    def clock():
        calls.append(True)
        if stage == "terminal_clock" and len(calls) == 4:
            operations.append(True)
            now[0] += timedelta(seconds=0.4)
        return now[0]

    before = inventory.manifest(tmp_path)
    report = subject.inspect_local_inventory(expected, clock=clock)
    assert operations and report.evidence is None
    assert inventory.manifest(tmp_path) == before


@pytest.mark.parametrize("boundary", ["registration", "owner", "duration"])
@pytest.mark.parametrize("delta", [-1, 0, 1])
@pytest.mark.parametrize("domain", ["utc", "monotonic"])
def test_exact_publication_boundaries(tmp_path, monkeypatch, boundary, delta, domain):
    s, expected = closed_fixture(tmp_path)
    start = s.at
    if boundary == "owner":
        start = s.core._adapter._owner.expires_at - timedelta(seconds=2)
        expected = replace(expected, verified_at=start, expires_at=start + timedelta(seconds=10))
    elif boundary == "registration":
        expected = replace(expected, expires_at=start + timedelta(seconds=2))
    samples = []

    def clock():
        samples.append(True)
        return (
            start + timedelta(seconds=2, microseconds=delta)
            if domain == "utc" and len(samples) == 4
            else start
        )

    times = iter((0, 0, 2_000_000_000 + delta if domain == "monotonic" else 0))
    monkeypatch.setattr(subject, "monotonic_ns", lambda: next(times))
    report = subject.inspect_local_inventory(expected, clock=clock)
    allowed = delta < 0 or (boundary == "duration" and delta == 0)
    assert (report.evidence is not None) is allowed
    assert report.code is (
        subject.InventoryCode.OBSERVED if allowed else subject.InventoryCode.INVALID
    )


@pytest.mark.parametrize("anomaly", ["utc_rollback", "monotonic_rollback", "naive", "raises"])
def test_publication_clock_anomalies_fail_closed(tmp_path, monkeypatch, anomaly):
    s, expected = closed_fixture(tmp_path)
    samples = []

    def clock():
        samples.append(True)
        if len(samples) == 4:
            if anomaly == "utc_rollback":
                return s.at - timedelta(microseconds=1)
            if anomaly == "naive":
                return s.at.replace(tzinfo=None)
            if anomaly == "raises":
                raise RuntimeError("synthetic clock failure")
        return s.at

    if anomaly == "monotonic_rollback":
        times = iter((1, 1, 0))
        monkeypatch.setattr(subject, "monotonic_ns", lambda: next(times))
    report = subject.inspect_local_inventory(expected, clock=clock)
    assert report.evidence is None and report.code is subject.InventoryCode.INVALID


@pytest.mark.parametrize("change", ["database", "lease", "epoch", "fence"])
def test_candidate_construction_cannot_bypass_final_source_and_owner_checks(
    tmp_path, monkeypatch, change
):
    import os
    from pathlib import Path

    from test_local_inventory_security import wal_replacement

    s, expected = closed_fixture(tmp_path)
    replacement = wal_replacement(tmp_path)
    inspect = subject.DurableExecutionCore._inspect_history
    captured = []

    def replay(*args):
        result = inspect(*args)
        captured.append(result[0])
        return result

    monkeypatch.setattr(subject.DurableExecutionCore, "_inspect_history", replay)
    original = subject.InventoryReport

    def changed(*args, **kwargs):
        report = original(*args, **kwargs)
        if report.evidence is not None:
            if change in ("database", "lease"):
                os.replace(
                    replacement, s.path if change == "database" else Path(str(s.path) + ".lock")
                )
            elif change == "epoch":
                captured[0]._epoch += 1
            else:
                adapter = captured[0]._adapter
                adapter._authority._fenced.add(adapter._owner.account_id)
        return report

    monkeypatch.setattr(subject, "InventoryReport", changed)
    report = subject.inspect_local_inventory(expected, clock=lambda: s.at)
    assert report.evidence is None
    assert not any(p.name.endswith(("-wal", "-shm", "-journal")) for p in tmp_path.iterdir())


def test_success_has_no_callbacks_or_cleanup_after_terminal_sample(tmp_path, monkeypatch):
    import os

    s, expected = closed_fixture(tmp_path)
    events = []
    for name in ("LocalReadinessEvidence", "InventoryReport", "_file_digest"):
        original = getattr(subject, name)

        def observed(*args, _fn=original, _name=name, **kwargs):
            events.append(_name)
            return _fn(*args, **kwargs)

        monkeypatch.setattr(subject, name, observed)
    close = os.close

    def closed(fd):
        events.append("close")
        close(fd)

    monkeypatch.setattr(os, "close", closed)
    samples = []

    def monotonic():
        samples.append(True)
        events.append("terminal" if len(samples) == 3 else "start")
        return 0

    monkeypatch.setattr(subject, "monotonic_ns", monotonic)

    def clock():
        events.append("utc")
        return s.at

    report = subject.inspect_local_inventory(expected, clock=clock)
    assert report.code is subject.InventoryCode.OBSERVED
    assert events[-1] == "terminal"
    assert events.index("close") > events.index("LocalReadinessEvidence")


def test_slow_clock_cannot_return_an_early_sample_as_current(tmp_path, monkeypatch):
    s, expected = closed_fixture(tmp_path)
    expected = replace(
        expected, expires_at=s.at + timedelta(seconds=2.3), max_collection_span=timedelta(seconds=5)
    )
    calls = []

    def clock():
        calls.append(True)
        return s.at + timedelta(seconds=2 if len(calls) == 4 else 0)

    # Terminal UTC callback takes .4s but returns its early sample, leaving
    # only .3s of registration validity. Total call duration alone misses this.
    samples = iter((0, 0, 400_000_000))
    monkeypatch.setattr(subject, "monotonic_ns", lambda: next(samples))
    report = subject.inspect_local_inventory(expected, clock=clock)
    assert report.evidence is None and report.code is subject.InventoryCode.INVALID
