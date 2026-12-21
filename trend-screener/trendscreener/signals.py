"""Per-stock signal calculations from daily prices.

All functions use only data up to the last row of the frame passed in, so
they can be reused point-in-time for backtests later.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

TD_1M, TD_3M, TD_6M, TD_12M = 21, 63, 126, 252


def _ret(close: pd.Series, n: int, skip: int = 0) -> float:
    if len(close) <= n:
        return np.nan
    end = close.iloc[-1 - skip]
    start = close.iloc[-1 - n]
    return float(end / start - 1)


def price_signals(px: pd.DataFrame) -> dict[str, float]:
    close, vol = px["close"], px["volume"]
    out: dict[str, float] = {
        "price": float(close.iloc[-1]),
        "ret_1m": _ret(close, TD_1M),
        "ret_3m": _ret(close, TD_3M),
        "ret_6m": _ret(close, TD_6M),
        "ret_12m": _ret(close, TD_12M),
        # Classic 12-1 momentum: last year's return, skipping the latest month.
        "mom_12_1": _ret(close, TD_12M, skip=TD_1M),
    }
    high_52w = close.iloc[-TD_12M:].max()
    out["pct_from_high"] = float(close.iloc[-1] / high_52w - 1)

    sma50 = close.rolling(50).mean()
    sma200 = close.rolling(200).mean()
    if len(close) >= 220:
        checks = [
            close.iloc[-1] > sma50.iloc[-1],
            sma50.iloc[-1] > sma200.iloc[-1],
            sma200.iloc[-1] > sma200.iloc[-21],  # long-term trend rising
        ]
        out["trend_score"] = float(np.mean(checks))
    else:
        out["trend_score"] = np.nan

    if len(vol) >= 120 and vol.iloc[-120:].mean() > 0:
        out["volume_surge"] = float(vol.iloc[-20:].mean() / vol.iloc[-120:].mean())
    else:
        out["volume_surge"] = np.nan

    daily = np.log(close).diff().iloc[-TD_3M:]
    out["volatility"] = float(daily.std() * np.sqrt(252))
    return out


def relative_strength(px: pd.DataFrame, bench: pd.DataFrame, n: int = TD_6M) -> float:
    """Stock return minus benchmark return over the same dates."""
    joined = px[["close"]].join(bench[["close"]], rsuffix="_b", how="inner").dropna()
    if len(joined) <= n:
        return np.nan
    return _ret(joined["close"], n) - _ret(joined["close_b"], n)


def revenue_signals(rev: pd.Series | None) -> dict[str, float]:
    """Year-over-year revenue growth and its acceleration (change vs a quarter ago)."""
    out = {"rev_growth": np.nan, "rev_accel": np.nan}
    if rev is None or len(rev) < 5:
        return out
    rev = rev.sort_index()
    yoy = rev / rev.shift(4) - 1
    yoy = yoy.dropna()
    if len(yoy) >= 1:
        out["rev_growth"] = float(yoy.iloc[-1])
    if len(yoy) >= 2:
        out["rev_accel"] = float(yoy.iloc[-1] - yoy.iloc[-2])
    return out
