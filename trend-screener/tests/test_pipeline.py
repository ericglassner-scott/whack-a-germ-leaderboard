import pandas as pd

from trendscreener.analogs import find_analogs, load_analog_histories
from trendscreener.data import SyntheticProvider
from trendscreener.report import build_report
from trendscreener.screen import run_screen
from trendscreener.themes import theme_heat
from trendscreener.universe import load_analogs, load_universe


def test_configs_load():
    u = load_universe()
    assert u.benchmark == "SPY" and "NVDA" in u.tickers
    assert "AI Compute & Semis" in u.themes_for("NVDA")
    cats = {a.category for a in load_analogs()}
    assert cats == {"mega_run", "boom_bust"}


def test_synthetic_screen_surfaces_hot_names():
    p = SyntheticProvider()
    u = load_universe()
    r = run_screen(p, u)
    top = set(r.scored.index[:8])
    assert len(top & p.hot) >= 4
    heat = theme_heat(r.scored, u)
    assert set(heat["theme"]) == set(u.themes)

    hist, errors = load_analog_histories(p, load_analogs())
    assert not errors
    t = r.scored.index[0]
    m = find_analogs(r.prices[t], hist, ticker=t)
    assert len(m) == len(hist)
    md = build_report(r, heat, {t: m}, p.name)
    assert "SYNTHETIC DATA" in md and "Just Like" in md


def test_as_of_is_point_in_time():
    p = SyntheticProvider()
    r = run_screen(p, load_universe(), as_of="2025-06-30")
    assert r.as_of <= pd.Timestamp("2025-06-30")
    assert all(px.index[-1] <= pd.Timestamp("2025-06-30") for px in r.prices.values())
