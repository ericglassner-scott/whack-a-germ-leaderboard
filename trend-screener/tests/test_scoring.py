import numpy as np
import pandas as pd

import pytest

from trendscreener.scoring import rank_within_sector, score


def make(n_tech=5, n_util=2):
    rows = {}
    for i in range(n_tech):
        rows[f"T{i}"] = {"sector": "Tech", "ret_3m": i, "ret_6m": i, "mom_12_1": i, "rs_sector": i,
                         "rs_market": i, "trend_score": 1.0, "pct_from_high": -0.01 * (n_tech - i),
                         "volume_surge": 1 + i / 10, "rev_growth": i / 10, "rev_accel": i / 100}
    for i in range(n_util):
        rows[f"U{i}"] = {**rows["T0"], "sector": "Utilities", "ret_3m": 10 + i}
    return pd.DataFrame.from_dict(rows, orient="index")


def test_best_stock_ranks_first_and_scores_bounded():
    out = score(make())
    assert out.index[0] in {"T4", "U1"}
    assert out["score"].between(0, 100).all()
    assert out.loc["T4", "sector_rank"] == 1


def test_missing_fundamentals_are_reweighted_not_zeroed():
    df = make()
    df.loc["T4", ["rev_growth", "rev_accel"]] = np.nan
    out = score(df)
    assert np.isnan(out.loc["T4", "p_fundamentals"])
    # T4 still leads Tech on every other pillar, so it stays on top of its sector.
    assert out.loc["T4", "sector_rank"] == 1


def test_small_sector_ranked_against_universe():
    df = make(n_tech=5, n_util=2)
    # Utilities has 2 names (< MIN_PEERS): U0's ret_3m (10) is 6th of 7 in the
    # universe, not the 1st-of-2 split (0.5) a 2-stock sector would give.
    assert rank_within_sector(df, "ret_3m")["U0"] == pytest.approx(6 / 7)
    # Tech has 5 names, so T4 is ranked within Tech only.
    assert rank_within_sector(df, "ret_3m")["T4"] == pytest.approx(1.0)
