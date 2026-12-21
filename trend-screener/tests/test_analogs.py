import numpy as np
import pandas as pd
import pytest

from trendscreener.analogs import AnalogHistory, find_analogs, narrative, similarity, summarize
from trendscreener.universe import Analog


def daily_from_weekly(w: pd.Series) -> pd.DataFrame:
    d = w.resample("B").ffill()
    return pd.DataFrame({"close": d, "volume": 1e6})


def walk(seed, n=400, drift=0.0):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2010-01-01", periods=n, freq="W-FRI")
    return pd.Series(50 * np.exp(np.cumsum(rng.normal(drift, 0.05, n))), index=idx)


def test_identical_window_scores_100():
    w = walk(1)
    win = w.iloc[100:153]
    sim, shape, prof = similarity(win, win)
    assert sim == pytest.approx(100)
    assert shape == pytest.approx(1)


def test_scaled_copy_has_same_shape_but_lower_profile():
    w = walk(2).iloc[:53]
    steeper = np.exp(2 * np.log(w))  # same pattern, double the moves
    sim, shape, prof = similarity(w, steeper)
    assert shape == pytest.approx(1)
    assert prof < 1 and sim < 100


def test_finds_planted_match_and_reports_forward_returns():
    hist = walk(3)
    # Target = a past stretch of the analog's own history, shifted to "today".
    seg = hist.iloc[150:203]
    target = pd.Series(seg.values * 3, index=pd.date_range("2026-01-02", periods=53, freq="W-FRI"))
    lib = [
        AnalogHistory(Analog("A", "AAA", "2012-06-01", "2015-01-01", "mega_run", "test"), hist),
        AnalogHistory(Analog("B", "BBB", "2012-06-01", "2015-01-01", "boom_bust", "noise"), walk(4)),
    ]
    m = find_analogs(daily_from_weekly(target), lib, ticker="ZZZ")
    best = m.iloc[0]
    assert best["analog"] == "A"
    assert best["matched_date"] == hist.index[202].date().isoformat()
    assert best["similarity"] > 99
    assert best["fwd_12m"] == pytest.approx(hist.iloc[254] / hist.iloc[202] - 1)
    s = summarize(m, k=2)
    assert s["top_analog"] == "A"
    assert "AAA" in narrative("ZZZ", m)


def test_self_overlap_is_excluded():
    hist = walk(5)
    seg = hist.iloc[150:203]
    lib = [AnalogHistory(Analog("A", "AAA", "2012-06-01", "2015-01-01", "mega_run"), hist)]
    assert find_analogs(daily_from_weekly(seg), lib, ticker="AAA").empty


def test_forward_drawdown_is_peak_to_trough_and_never_positive():
    idx = pd.date_range("2010-01-01", periods=200, freq="W-FRI")
    # Rises 100 -> 200 after the window, then falls to 120: drop = -40% from the peak.
    vals = np.r_[np.linspace(50, 100, 120), np.linspace(100, 200, 20), np.linspace(200, 120, 20), np.full(40, 120.0)]
    hist = pd.Series(vals, index=idx)
    lib = [AnalogHistory(Analog("A", "AAA", idx[119].date().isoformat(), idx[119].date().isoformat(), "boom_bust"), hist)]
    target = pd.Series(vals[67:120], index=pd.date_range("2026-01-02", periods=53, freq="W-FRI"))
    m = find_analogs(daily_from_weekly(target), lib, ticker="ZZZ")
    assert m.iloc[0]["fwd_max_dd_12m"] == pytest.approx(-0.4, abs=0.02)
    assert (m["fwd_max_dd_12m"] <= 0).all()
