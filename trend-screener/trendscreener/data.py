"""Price and fundamentals providers.

Every provider returns daily prices as a DataFrame indexed by date with
columns ``close`` (split/dividend adjusted) and ``volume``, and quarterly
revenue as a Series indexed by quarter-end date (or None if unavailable).
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Protocol

import numpy as np
import pandas as pd


class Provider(Protocol):
    name: str

    def prices(self, ticker: str, start: str, end: str | None = None) -> pd.DataFrame: ...

    def quarterly_revenue(self, ticker: str) -> pd.Series | None: ...


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df[["close", "volume"]].copy()
    df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
    df = df[~df.index.duplicated(keep="last")].sort_index()
    return df.dropna(subset=["close"])


class YFinanceProvider:
    """Yahoo Finance via the ``yfinance`` package, with an on-disk CSV cache."""

    name = "yfinance"

    def __init__(self, cache_dir: str | Path = ".cache", max_age_hours: float = 12):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.max_age_hours = max_age_hours

    def _cache_path(self, kind: str, key: str) -> Path:
        return self.cache_dir / f"{kind}_{key}.csv"

    def _fresh(self, path: Path) -> bool:
        if not path.exists():
            return False
        age_h = (pd.Timestamp.now().timestamp() - path.stat().st_mtime) / 3600
        return age_h < self.max_age_hours

    def prices(self, ticker: str, start: str, end: str | None = None) -> pd.DataFrame:
        import yfinance as yf

        key = f"{ticker}_{start}_{end or 'latest'}"
        path = self._cache_path("px", key)
        # Fixed historical windows never change, so their cache never expires.
        if path.exists() and (end is not None or self._fresh(path)):
            return pd.read_csv(path, index_col=0, parse_dates=True)
        raw = yf.Ticker(ticker).history(start=start, end=end, auto_adjust=True)
        if raw.empty:
            raise ValueError(f"no price data for {ticker}")
        df = _clean(raw.rename(columns={"Close": "close", "Volume": "volume"}))
        df.to_csv(path)
        return df

    def quarterly_revenue(self, ticker: str) -> pd.Series | None:
        import yfinance as yf

        path = self._cache_path("rev", ticker)
        if self._fresh(path):
            s = pd.read_csv(path, index_col=0, parse_dates=True).iloc[:, 0]
            return s if len(s) else None
        try:
            stmt = yf.Ticker(ticker).quarterly_income_stmt
        except Exception:
            return None
        if stmt is None or stmt.empty or "Total Revenue" not in stmt.index:
            return None
        s = stmt.loc["Total Revenue"].dropna().astype(float)
        s.index = pd.to_datetime(s.index)
        s = s.sort_index().rename("revenue")
        s.to_frame().to_csv(path)
        return s if len(s) else None


class SyntheticProvider:
    """Deterministic fake data for offline demos and tests.

    Each ticker gets its own seeded random walk. A few tickers are given a
    strong upward drift so the screener has something to find. Output made
    from this provider is NOT market data.
    """

    name = "synthetic"

    def __init__(self, end: str = "2026-12-18", hot: set[str] | None = None):
        self.end = pd.Timestamp(end)
        self.hot = hot if hot is not None else {"NVDA", "VST", "PLTR", "RKLB", "CEG", "LLY"}

    @staticmethod
    def _seed(ticker: str) -> int:
        return int(hashlib.sha256(ticker.encode()).hexdigest()[:8], 16)

    def prices(self, ticker: str, start: str, end: str | None = None) -> pd.DataFrame:
        stop = pd.Timestamp(end) if end else self.end
        days = pd.bdate_range("1995-01-02", stop)
        rng = np.random.default_rng(self._seed(ticker))
        vol = rng.uniform(0.012, 0.035)
        drift = rng.normal(0.0003, 0.0004)
        rets = rng.normal(drift, vol, len(days))
        if ticker in self.hot:  # a strong trend over the most recent ~9 months
            rets[-190:] += 0.004
        close = 20 * np.exp(np.cumsum(rets))
        volume = rng.lognormal(14, 0.3, len(days))
        if ticker in self.hot:
            volume[-40:] *= 1.8
        df = pd.DataFrame({"close": close, "volume": volume}, index=days)
        return df.loc[pd.Timestamp(start):stop]

    def quarterly_revenue(self, ticker: str) -> pd.Series | None:
        rng = np.random.default_rng(self._seed(ticker) + 1)
        q = pd.date_range(end=self.end, periods=9, freq="QE")
        growth = rng.normal(0.02, 0.03, len(q))
        if ticker in self.hot:
            growth[-4:] += np.linspace(0.04, 0.12, 4)
        return pd.Series(1e9 * np.exp(np.cumsum(growth)), index=q, name="revenue")


def get_provider(name: str, **kwargs) -> Provider:
    if name == "yfinance":
        return YFinanceProvider(**kwargs)
    if name == "synthetic":
        return SyntheticProvider(**kwargs)
    raise ValueError(f"unknown provider {name!r}")
