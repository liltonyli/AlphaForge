"""Provider boundary tests use mocked, explicitly synthetic responses only."""

import pandas as pd
import pytest
import yfinance as yf

from alphaforge.data import providers
from alphaforge.data.providers import ProviderError, YFinanceProvider


def install_mock(monkeypatch, responses):
    calls, sleeps = [], []
    results = iter(responses)

    class SyntheticTicker:
        def __init__(self, symbol):
            self.symbol = symbol

        def history(self, **kwargs):
            calls.append((self.symbol, kwargs))
            result = next(results)
            if isinstance(result, Exception):
                raise result
            return result

    monkeypatch.setattr(yf, "Ticker", SyntheticTicker)
    monkeypatch.setattr(yf, "set_tz_cache_location", lambda path: None)
    monkeypatch.setattr(providers.time, "sleep", sleeps.append)
    return calls, sleeps


def test_provider_requests_unadjusted_source_columns_and_preserves_missing_rows(
    tmp_path, monkeypatch
):
    synthetic = pd.DataFrame({"Close": [100.0, float("nan")]})
    calls, sleeps = install_mock(monkeypatch, [synthetic])
    provider = YFinanceProvider(tmp_path / "cache")
    result = provider.fetch("SPY", "2024-01-01", "2024-02-01")
    assert result is synthetic
    symbol, options = calls[0]
    assert symbol == "SPY"
    assert options["start"] == "2024-01-01" and options["end"] == "2024-02-01"
    assert options["auto_adjust"] is options["back_adjust"] is options["repair"] is False
    assert options["keepna"] is options["actions"] is options["raise_errors"] is True
    assert options["interval"] == "1d"
    assert sleeps == []


def test_transient_error_retried_with_bounded_backoff(tmp_path, monkeypatch):
    synthetic = pd.DataFrame({"Close": [100.0]})
    calls, sleeps = install_mock(monkeypatch, [TimeoutError("synthetic timeout"), synthetic])
    assert (
        YFinanceProvider(tmp_path, attempts=2).fetch("SPY", "2024-01-01", "2024-02-01") is synthetic
    )
    assert len(calls) == 2
    assert sleeps == [1]


@pytest.mark.parametrize("response", [pd.DataFrame(), RuntimeError("synthetic outage")])
def test_exhausted_errors_and_empty_responses_raise_provider_error(tmp_path, monkeypatch, response):
    calls, sleeps = install_mock(monkeypatch, [response, response, response])
    with pytest.raises(ProviderError, match="after 3 attempts"):
        YFinanceProvider(tmp_path).fetch("SPY", "2024-01-01", "2024-02-01")
    assert len(calls) == 3
    assert sleeps == [1, 2]


def test_attempt_count_must_be_positive(tmp_path):
    with pytest.raises(ValueError, match="positive"):
        YFinanceProvider(tmp_path, attempts=0)
