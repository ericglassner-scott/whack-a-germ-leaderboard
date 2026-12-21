"""Turn raw signals into within-sector percentile ranks and a composite score."""

from __future__ import annotations

import numpy as np
import pandas as pd

# Pillar -> signals that feed it. Higher is better for every signal here.
PILLARS: dict[str, list[str]] = {
    "momentum": ["ret_3m", "ret_6m", "mom_12_1"],
    "relative_strength": ["rs_sector", "rs_market"],
    "trend_quality": ["trend_score", "pct_from_high"],
    "participation": ["volume_surge"],
    "fundamentals": ["rev_growth", "rev_accel"],
}

DEFAULT_WEIGHTS = {
    "momentum": 0.30,
    "relative_strength": 0.25,
    "trend_quality": 0.20,
    "participation": 0.10,
    "fundamentals": 0.15,
}

MIN_PEERS = 4  # below this, rank against the whole universe instead of the sector


def _pct_rank(s: pd.Series) -> pd.Series:
    return s.rank(pct=True, na_option="keep")


def rank_within_sector(df: pd.DataFrame, col: str) -> pd.Series:
    universe_rank = _pct_rank(df[col])
    sizes = df.groupby("sector")[col].transform("count")
    sector_rank = df.groupby("sector")[col].transform(_pct_rank)
    return sector_rank.where(sizes >= MIN_PEERS, universe_rank)


def score(df: pd.DataFrame, weights: dict[str, float] | None = None) -> pd.DataFrame:
    """Add a 0-100 score per pillar and a weighted composite.

    A pillar with no data for a stock is left out and the remaining weights
    are rescaled, so missing fundamentals do not sink a stock to zero.
    """
    weights = weights or DEFAULT_WEIGHTS
    out = df.copy()
    for pillar, cols in PILLARS.items():
        present = [c for c in cols if c in out]
        if not present:
            out[f"p_{pillar}"] = np.nan
            continue
        ranks = pd.concat([rank_within_sector(out, c) for c in present], axis=1)
        out[f"p_{pillar}"] = 100 * ranks.mean(axis=1, skipna=True)

    pcols = [f"p_{p}" for p in PILLARS]
    w = pd.Series({f"p_{p}": weights.get(p, 0.0) for p in PILLARS})
    vals = out[pcols]
    mask = vals.notna()
    eff_w = mask.mul(w, axis=1)
    out["score"] = (vals.fillna(0).mul(w, axis=1).sum(axis=1) / eff_w.sum(axis=1)).round(1)
    out["sector_rank"] = out.groupby("sector")["score"].rank(ascending=False, method="min").astype(int)
    return out.sort_values("score", ascending=False)
