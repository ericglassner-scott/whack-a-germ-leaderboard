"""Markdown report and CSV exports."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .analogs import narrative

DISCLAIMER = (
    "Research tool output, not investment advice. Scores rank recent price and revenue "
    "trends; they do not predict returns. Historical analogs show what similar-looking "
    "charts did next, a small and hand-picked sample that includes both big winners and "
    "collapses."
)


def _fmt_pct(x) -> str:
    return "" if pd.isna(x) else f"{x:+.0%}"


def _table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join("" if pd.isna(v) else str(v) for v in r.values) + " |")
    return "\n".join(lines)


def stock_table(scored: pd.DataFrame, n: int) -> str:
    t = scored.head(n).reset_index(names="ticker")
    view = pd.DataFrame({
        "Ticker": t["ticker"],
        "Score": t["score"],
        "Sector (rank)": t["sector"] + " (" + t["sector_rank"].astype(str) + ")",
        "3m": t["ret_3m"].map(_fmt_pct),
        "12m": t["ret_12m"].map(_fmt_pct),
        "vs sector 6m": t["rs_sector"].map(_fmt_pct),
        "From 52w high": t["pct_from_high"].map(_fmt_pct),
        "Rev growth": t.get("rev_growth", pd.Series(dtype=float)).map(_fmt_pct),
        "Themes": t["themes"],
    })
    return _table(view)


def theme_table(heat: pd.DataFrame) -> str:
    view = pd.DataFrame({
        "Theme": heat["theme"],
        "Avg score": heat["avg_score"],
        "Median 3m": heat["median_ret_3m"].map(_fmt_pct),
        "Median 12m": heat["median_ret_12m"].map(_fmt_pct),
        "Breadth": heat["breadth"].map(lambda x: f"{x:.0%}"),
        "Leaders": heat["leaders"],
    })
    return _table(view)


def analog_table(matches: pd.DataFrame, k: int) -> str:
    m = matches.head(k)
    view = pd.DataFrame({
        "Analog": m["analog"],
        "Matched week": m["matched_date"],
        "Similarity": m["similarity"].round(0).astype(int),
        "Type": m["category"].str.replace("_", " "),
        "Next 6m": m["fwd_6m"].map(_fmt_pct),
        "Next 12m": m["fwd_12m"].map(_fmt_pct),
        "Worst drop (12m)": m["fwd_max_dd_12m"].map(_fmt_pct),
    })
    return _table(view)


def build_report(
    result,
    heat: pd.DataFrame,
    analog_results: dict[str, pd.DataFrame],
    provider_name: str,
    top_n: int = 15,
    k: int = 3,
    analog_errors: dict[str, str] | None = None,
) -> str:
    scored = result.scored
    parts = [f"# Trend Screener Report: {result.as_of.date()}", ""]
    if provider_name == "synthetic":
        parts += ["> **SYNTHETIC DATA.** Generated offline for testing; these are not real prices.", ""]
    parts += [f"_Data: {provider_name}. {len(scored)} stocks scored. {DISCLAIMER}_", ""]

    parts += ["## Theme Heat", "", theme_table(heat), ""]
    parts += [f"## Top {min(top_n, len(scored))} Stocks", "", stock_table(scored, top_n), ""]

    parts += ["## Sector Leaders", ""]
    for sector, g in scored.groupby("sector"):
        lead = g.sort_values("score", ascending=False).head(3)
        parts.append(f"- **{sector}:** " + ", ".join(f"{t} ({s:.0f})" for t, s in lead["score"].items()))
    parts.append("")

    if analog_results:
        parts += ["## This Stock's Trend Is Just Like ...", "",
                  "> Read the forward returns with care: every analog is in the library *because* it made a "
                  "huge move, so \"what happened next\" is biased upward. Plenty of stocks with similar charts "
                  "went nowhere and aren't listed. Use the matches for context, not as odds.", ""]
        for t, matches in analog_results.items():
            parts += [f"### {t}", "", narrative(t, matches, k), ""]
            if not matches.empty:
                parts += [analog_table(matches, k), ""]

    errs = {**result.errors, **(analog_errors or {})}
    if errs:
        parts += ["## Data Gaps", ""] + [f"- {k}: {v}" for k, v in errs.items()] + [""]
    return "\n".join(parts)


def write_outputs(out_dir: Path, report_md: str, result, heat: pd.DataFrame, analog_results: dict) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = result.as_of.date().isoformat()
    paths = [out_dir / f"report_{stamp}.md", out_dir / f"scores_{stamp}.csv", out_dir / f"themes_{stamp}.csv"]
    paths[0].write_text(report_md)
    result.scored.to_csv(paths[1], index_label="ticker")
    heat.to_csv(paths[2], index=False)
    if analog_results:
        p = out_dir / f"analogs_{stamp}.csv"
        pd.concat({t: m for t, m in analog_results.items() if not m.empty}, names=["target"]).to_csv(p)
        paths.append(p)
    return paths
