"""Historical chart analogs: "this stock's trend is just like ...".

For a target stock we take its trailing year of weekly closes and compare it
with every comparable point inside each analog's search window (see
config/analogs.yaml). Similarity mixes two things:

* shape  - correlation of the z-normalized log-price paths (the chart's
           pattern, independent of scale), over the full year and over the
           latest quarter;
* profile - closeness of magnitudes the shape ignores: how far it has run,
           how volatile it is, how far from its high, how deep its drawdowns.

For the best-matching point of each analog we then report what that analog
did NEXT. That forward record is the useful part: it shows the spread of
outcomes for charts like this one, including the ones that blew up.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .data import Provider
from .universe import Analog

WINDOW_W = 52   # trailing weeks compared
RECENT_W = 13   # weeks in the "recent shape" comparison
FWD_W = {"fwd_3m": 13, "fwd_6m": 26, "fwd_12m": 52}

SHAPE_WEIGHT = 0.6
# Typical spread of each profile feature, used to scale distances.
PROFILE_SCALES = {"run": 0.6, "recent_run": 0.3, "vol": 0.25, "from_high": 0.15, "max_dd": 0.15}


def weekly(px: pd.DataFrame) -> pd.Series:
    return px["close"].resample("W-FRI").last().dropna()


def _z(x: np.ndarray) -> np.ndarray:
    sd = x.std()
    return (x - x.mean()) / sd if sd > 0 else np.zeros_like(x)


def _corr(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(_z(a), _z(b)) / len(a))


def profile(window: pd.Series) -> dict[str, float]:
    lp = np.log(window.values)
    wk = np.diff(lp)
    running_max = np.maximum.accumulate(window.values)
    return {
        "run": lp[-1] - lp[0],
        "recent_run": lp[-1] - lp[-1 - RECENT_W],
        "vol": float(wk.std() * np.sqrt(52)),
        "from_high": float(window.values[-1] / running_max[-1] - 1),
        "max_dd": float((window.values / running_max - 1).min()),
    }


def similarity(target: pd.Series, candidate: pd.Series) -> tuple[float, float, float]:
    """Return (similarity 0-100, shape correlation, profile similarity 0-1)."""
    a, b = np.log(target.values), np.log(candidate.values)
    shape = 0.7 * _corr(a, b) + 0.3 * _corr(a[-RECENT_W:], b[-RECENT_W:])
    pa, pb = profile(target), profile(candidate)
    d = np.sqrt(np.mean([((pa[k] - pb[k]) / s) ** 2 for k, s in PROFILE_SCALES.items()]))
    prof = float(np.exp(-d))
    sim = 100 * (SHAPE_WEIGHT * max(shape, 0.0) + (1 - SHAPE_WEIGHT) * prof)
    return sim, shape, prof


@dataclass
class AnalogHistory:
    analog: Analog
    weekly: pd.Series


def load_analog_histories(provider: Provider, analogs: list[Analog]) -> tuple[list[AnalogHistory], dict[str, str]]:
    histories, errors = [], {}
    for a in analogs:
        start = (pd.Timestamp(a.search_start) - pd.Timedelta(days=WINDOW_W * 7 + 60)).date().isoformat()
        end = (pd.Timestamp(a.search_end) + pd.Timedelta(days=FWD_W["fwd_12m"] * 7 + 30)).date().isoformat()
        try:
            histories.append(AnalogHistory(a, weekly(provider.prices(a.ticker, start, end))))
        except Exception as exc:  # delisted ticker, no data, network
            errors[a.id] = str(exc)
    return histories, errors


def best_match(target: pd.Series, hist: AnalogHistory) -> dict | None:
    """Slide across the analog's search window; keep the best-matching week."""
    w = hist.weekly
    lo, hi = pd.Timestamp(hist.analog.search_start), pd.Timestamp(hist.analog.search_end)
    best = None
    for i in range(WINDOW_W, len(w)):
        t = w.index[i]
        if t < lo or t > hi:
            continue
        cand = w.iloc[i - WINDOW_W : i + 1]
        sim, shape, prof = similarity(target, cand)
        if best is None or sim > best["similarity"]:
            best = {"i": i, "similarity": sim, "shape": shape, "profile": prof}
    if best is None:
        return None
    i = best.pop("i")
    now = w.iloc[i]
    rec = {
        "analog": hist.analog.id,
        "ticker": hist.analog.ticker,
        "category": hist.analog.category,
        "story": hist.analog.story,
        "matched_date": w.index[i].date().isoformat(),
        **{k: round(v, 3) for k, v in best.items()},
    }
    for name, n in FWD_W.items():
        rec[name] = float(w.iloc[i + n] / now - 1) if i + n < len(w) else np.nan
    nxt = w.iloc[i + 1 : i + 1 + FWD_W["fwd_12m"]]
    rec["fwd_max_gain_12m"] = float(nxt.max() / now - 1) if len(nxt) else np.nan
    # Largest peak-to-trough fall during the next 12 months (entry counts as a peak).
    path = np.concatenate([[now], nxt.values])
    rec["fwd_max_dd_12m"] = float((path / np.maximum.accumulate(path) - 1).min()) if len(nxt) else np.nan
    return rec


def find_analogs(px: pd.DataFrame, histories: list[AnalogHistory], ticker: str | None = None) -> pd.DataFrame:
    """Rank every analog by how closely the stock's trailing year matches it."""
    w = weekly(px)
    if len(w) < WINDOW_W + 1:
        return pd.DataFrame()
    target = w.iloc[-WINDOW_W - 1 :]
    as_of = w.index[-1]
    rows = []
    for h in histories:
        rec = best_match(target, h)
        if rec is None:
            continue
        # Never compare a stock with an overlapping stretch of its own history.
        if h.analog.ticker == ticker and abs(pd.Timestamp(rec["matched_date"]) - as_of).days < 2 * 365:
            continue
        rows.append(rec)
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("similarity", ascending=False).reset_index(drop=True)


def summarize(matches: pd.DataFrame, k: int = 3) -> dict:
    """Similarity-weighted read of what the top-k analogs did next."""
    top = matches.head(k)
    if top.empty:
        return {}
    w = top["similarity"] / top["similarity"].sum()
    fwd = top["fwd_12m"]
    valid = fwd.notna()
    return {
        "top_analog": top.iloc[0]["analog"],
        "top_similarity": round(float(top.iloc[0]["similarity"]), 1),
        "share_mega_run": round(float(w[top["category"] == "mega_run"].sum()), 2),
        "wtd_fwd_12m": float((fwd[valid] * w[valid]).sum() / w[valid].sum()) if valid.any() else np.nan,
        "worst_fwd_dd_12m": float(top["fwd_max_dd_12m"].min()),
    }


def _pct(x: float) -> str:
    return "n/a" if pd.isna(x) else f"{x:+.0%}"


def match_strength(sim: float) -> str:
    return "strong" if sim >= 75 else "moderate" if sim >= 55 else "weak"


def narrative(ticker: str, matches: pd.DataFrame, k: int = 3) -> str:
    """Plain-English 'this stock's trend is just like ...' paragraph."""
    if matches.empty:
        return f"{ticker}: not enough history to compare."
    top = matches.head(k)
    first = top.iloc[0]
    date = pd.Timestamp(first["matched_date"]).strftime("%b %Y")
    strength = match_strength(first["similarity"])
    lead = {
        "strong": f"{ticker}'s last 12 months look a lot like",
        "moderate": f"{ticker}'s last 12 months look somewhat like",
        "weak": f"No close analog for {ticker}; the nearest is",
    }[strength]
    lines = [
        f"{lead} **{first['ticker']} in {date}** "
        f"(similarity {first['similarity']:.0f}/100, {strength} match). "
        f"From that point {first['ticker']} returned {_pct(first['fwd_6m'])} over 6 months and "
        f"{_pct(first['fwd_12m'])} over 12 months, with a worst peak-to-trough drop of {_pct(first['fwd_max_dd_12m'])} along the way. "
        f"Context for that run: {first['story']}."
    ]
    others = [
        f"{r['ticker']} {pd.Timestamp(r['matched_date']).strftime('%b %Y')} "
        f"({r['similarity']:.0f}, {r['category'].replace('_', ' ')}, next 12m {_pct(r['fwd_12m'])})"
        for _, r in top.iloc[1:].iterrows()
    ]
    if others:
        lines.append("Next closest: " + "; ".join(others) + ".")
    busts = top[top["category"] == "boom_bust"]
    if not busts.empty:
        verb = "is a" if len(busts) == 1 else "are"
        noun = "case" if len(busts) == 1 else "cases"
        lines.append(
            f"Caution: {len(busts)} of the top {len(top)} analogs {verb} boom-then-bust {noun} "
            f"({', '.join(busts['analog'])})."
        )
    return " ".join(lines)
