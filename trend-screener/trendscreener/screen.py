"""End-to-end screen: fetch data, compute signals, score, attach themes."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import signals
from .data import Provider
from .scoring import score
from .universe import Universe

LOOKBACK_DAYS = 500     # calendar days of prices needed for 12m + 200d signals
REPORTING_LAG = 45      # days after quarter-end before revenue is assumed public


@dataclass
class ScreenResult:
    as_of: pd.Timestamp
    scored: pd.DataFrame
    prices: dict[str, pd.DataFrame] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)


def _fetch(provider: Provider, ticker: str, start: str, as_of: pd.Timestamp | None) -> pd.DataFrame:
    end = None if as_of is None else (as_of + pd.Timedelta(days=1)).date().isoformat()
    px = provider.prices(ticker, start, end)
    return px if as_of is None else px.loc[:as_of]


def run_screen(
    provider: Provider,
    universe: Universe,
    as_of: str | None = None,
    use_fundamentals: bool = True,
    weights: dict[str, float] | None = None,
) -> ScreenResult:
    as_of_ts = pd.Timestamp(as_of) if as_of else None
    ref = as_of_ts or pd.Timestamp.today().normalize()
    start = (ref - pd.Timedelta(days=LOOKBACK_DAYS)).date().isoformat()

    errors: dict[str, str] = {}
    bench = {}
    for etf in {universe.benchmark, *universe.sector_etfs.values()}:
        try:
            bench[etf] = _fetch(provider, etf, start, as_of_ts)
        except Exception as exc:
            errors[etf] = str(exc)

    rows, prices = {}, {}
    for t in universe.tickers:
        try:
            px = _fetch(provider, t, start, as_of_ts)
        except Exception as exc:
            errors[t] = str(exc)
            continue
        if len(px) < 130:
            errors[t] = f"only {len(px)} days of history"
            continue
        prices[t] = px
        sector = universe.sectors[t]
        row = {"sector": sector, "themes": ", ".join(universe.themes_for(t))}
        row.update(signals.price_signals(px))
        etf = universe.sector_etfs[sector]
        row["rs_sector"] = signals.relative_strength(px, bench[etf]) if etf in bench else np.nan
        row["rs_market"] = (
            signals.relative_strength(px, bench[universe.benchmark]) if universe.benchmark in bench else np.nan
        )
        if use_fundamentals:
            rev = provider.quarterly_revenue(t)
            if rev is not None and as_of_ts is not None:
                rev = rev[rev.index <= as_of_ts - pd.Timedelta(days=REPORTING_LAG)]
            row.update(signals.revenue_signals(rev))
        rows[t] = row

    if not rows:
        raise RuntimeError(f"no tickers could be scored; errors: {errors}")
    df = pd.DataFrame.from_dict(rows, orient="index")
    last_dates = [p.index[-1] for p in prices.values()]
    return ScreenResult(max(last_dates), score(df, weights), prices, errors)
