"""Theme heat: how strong each cross-sector theme is right now."""

from __future__ import annotations

import pandas as pd

from .universe import Universe


def theme_heat(scored: pd.DataFrame, universe: Universe, leaders: int = 3) -> pd.DataFrame:
    rows = []
    for theme, d in universe.themes.items():
        members = scored[scored.index.isin(d["tickers"])]
        if members.empty:
            continue
        rows.append({
            "theme": theme,
            "n": len(members),
            "avg_score": round(members["score"].mean(), 1),
            "median_ret_3m": members["ret_3m"].median(),
            "median_ret_12m": members["ret_12m"].median(),
            # Breadth: share of members in a full uptrend and up over 3 months.
            "breadth": ((members["trend_score"] == 1) & (members["ret_3m"] > 0)).mean(),
            "leaders": ", ".join(members.sort_values("score", ascending=False).index[:leaders]),
        })
    return pd.DataFrame(rows).sort_values("avg_score", ascending=False).reset_index(drop=True)
