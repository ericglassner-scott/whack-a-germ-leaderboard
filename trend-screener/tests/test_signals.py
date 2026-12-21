import numpy as np
import pandas as pd
import pytest

from trendscreener import signals


def frame(close, volume=None):
    idx = pd.bdate_range("2020-01-01", periods=len(close))
    vol = np.full(len(close), 1e6) if volume is None else volume
    return pd.DataFrame({"close": close, "volume": vol}, index=idx)


def test_returns_on_steady_growth():
    close = 100 * 1.001 ** np.arange(300)
    s = signals.price_signals(frame(close))
    assert s["ret_3m"] == pytest.approx(1.001**63 - 1)
    assert s["ret_12m"] == pytest.approx(1.001**252 - 1)
    assert s["mom_12_1"] == pytest.approx(1.001 ** (252 - 21) - 1)
    assert s["pct_from_high"] == pytest.approx(0)
    assert s["trend_score"] == 1.0


def test_downtrend_has_zero_trend_score():
    s = signals.price_signals(frame(100 * 0.999 ** np.arange(300)))
    assert s["trend_score"] == 0.0
    assert s["pct_from_high"] < 0


def test_short_history_gives_nan():
    s = signals.price_signals(frame(np.linspace(10, 11, 100)))
    assert np.isnan(s["ret_12m"]) and np.isnan(s["trend_score"])


def test_volume_surge():
    vol = np.full(300, 1e6)
    vol[-20:] = 3e6
    s = signals.price_signals(frame(np.linspace(10, 20, 300), vol))
    assert s["volume_surge"] == pytest.approx(3e6 / ((100 * 1e6 + 20 * 3e6) / 120))


def test_relative_strength():
    stock = frame(100 * 1.002 ** np.arange(200))
    bench = frame(100 * 1.001 ** np.arange(200))
    rs = signals.relative_strength(stock, bench, n=126)
    assert rs == pytest.approx((1.002**126 - 1) - (1.001**126 - 1))


def test_revenue_acceleration():
    q = pd.date_range("2023-03-31", periods=6, freq="QE")
    rev = pd.Series([100, 100, 100, 100, 110, 125], index=q)
    out = signals.revenue_signals(rev)
    assert out["rev_growth"] == pytest.approx(0.25)
    assert out["rev_accel"] == pytest.approx(0.15)
    assert np.isnan(signals.revenue_signals(None)["rev_growth"])
