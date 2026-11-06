"""Market data boundary: no broker credentials or order submission."""

import logging
import time
from pathlib import Path
from typing import Protocol

import pandas as pd

LOGGER = logging.getLogger(__name__)


class ProviderError(RuntimeError):
    """The external provider could not return usable source data."""


class DailyProvider(Protocol):
    name: str

    def fetch(self, symbol: str, start: str, end: str) -> pd.DataFrame: ...


class YFinanceProvider:
    name = "yfinance"
    parameters = {
        "interval": "1d",
        "auto_adjust": False,
        "back_adjust": False,
        "actions": True,
        "repair": False,
        "keepna": True,
        "raise_errors": True,
        "timeout": 30,
    }

    def __init__(self, cache_dir: Path, attempts: int = 3):
        import yfinance as yf

        if attempts < 1:
            raise ValueError("attempts must be positive")
        cache_dir.mkdir(parents=True, exist_ok=True)
        yf.set_tz_cache_location(str(cache_dir))
        self.attempts = attempts

    def fetch(self, symbol: str, start: str, end: str) -> pd.DataFrame:
        import yfinance as yf

        last_error: Exception | None = None
        for attempt in range(self.attempts):
            try:
                frame = yf.Ticker(symbol).history(start=start, end=end, **self.parameters)
                if frame.empty:
                    raise ProviderError(f"Empty provider response for {symbol}")
                return frame
            except Exception as error:
                last_error = error
                LOGGER.warning(
                    "provider_request_failed",
                    extra={
                        "symbol": symbol,
                        "attempt": attempt + 1,
                        "error_type": type(error).__name__,
                        "error": str(error),
                    },
                )
                if attempt + 1 < self.attempts:
                    time.sleep(attempt + 1)
        raise ProviderError(
            f"{symbol}: download failed after {self.attempts} attempts: {last_error}"
        ) from last_error
