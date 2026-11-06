"""Deterministic calendar cutoffs; no provider observations or network access."""

from datetime import datetime

import pytest

from alphaforge.data.sessions import completed_session_end


@pytest.mark.parametrize(
    "cutoff,end",
    [
        ("2026-11-06T20:59:59+00:00", "2026-11-06"),
        ("2026-11-06T21:00:00+00:00", "2026-11-07"),
        ("2026-11-07T18:00:00+00:00", "2026-11-07"),
        ("2024-07-04T20:00:00+00:00", "2024-07-04"),
        ("2024-07-03T16:59:59+00:00", "2024-07-03"),
        ("2024-07-03T17:00:00+00:00", "2024-07-04"),
        ("2024-03-11T19:59:59+00:00", "2024-03-09"),
        ("2024-03-11T20:00:00+00:00", "2024-03-12"),
    ],
)
def test_completed_session_uses_actual_close(cutoff, end):
    assert completed_session_end(datetime.fromisoformat(cutoff)) == end


def test_naive_cutoff_is_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        completed_session_end(datetime(2026, 11, 6))
