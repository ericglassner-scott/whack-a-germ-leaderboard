# Trend Screener (Phase 1)

Ranks stocks **within their sector** on trend strength, groups them into
cross-sector **themes**, and for the leaders answers **"this stock's trend is
just like ..."** by matching its last 12 months against famous historical runs,
then showing what those stocks did next.

> Research tool, not investment advice. Scores describe recent trends; they do
> not predict returns.

## Quick start

```bash
pip install -e ".[dev]"
python -m trendscreener screen                      # live data (Yahoo Finance)
python -m trendscreener screen --provider synthetic # offline demo with fake data
python -m trendscreener analog NVDA --all           # analogs for any ticker
python -m trendscreener screen --as-of 2023-06-30   # point-in-time snapshot
python -m pytest
```

Outputs go to `output/`: a Markdown report plus CSVs of scores, theme heat and analogs.

## How a stock is scored

Each signal is turned into a percentile rank **within the stock's sector**
(sectors with fewer than 4 names are ranked against the whole universe).
Pillars are averaged into a 0 to 100 composite.

| Pillar | Weight | Signals |
|---|---|---|
| Momentum | 30% | 3m and 6m return, 12-1 month momentum |
| Relative strength | 25% | 6m return minus sector ETF; minus SPY |
| Trend quality | 20% | price > 50d > 200d with the 200d rising; distance from 52-week high |
| Participation | 10% | 20-day vs 120-day average volume |
| Fundamentals | 15% | YoY revenue growth and its acceleration |

A missing pillar (e.g. no revenue data) is dropped and the other weights are
rescaled. Weights live in `trendscreener/scoring.py`.

**Theme heat** = average member score, median returns, and breadth (share of
members in a full uptrend and up over 3 months).

## "This stock's trend is just like ..."

`config/analogs.yaml` lists stretches of famous charts: **mega runs** (NVDA
2016 and 2023, TSLA 2020, AMD 2016, NFLX 2010, AAPL 2004, ENPH 2019, SMCI 2023,
VST 2024, PLTR 2024) and **boom-then-bust** cases (CSCO 2000, ZM 2020, PTON 2020,
PLUG 2021, MRNA 2021, CVNA 2021, SPCE 2021).

For a target stock the matcher:

1. takes its trailing 52 weekly closes;
2. slides across each analog's window, scoring every week on
   - **shape (60%)**: correlation of normalized log-price paths, over the full
     year and the latest quarter, and
   - **profile (40%)**: how close the size of the run, volatility, distance from
     the high and drawdown depth are (the parts shape ignores);
3. keeps each analog's best week and reports the analog's next 3, 6 and 12
   month returns and worst drawdown from there.

Boom-then-bust cases are in the library on purpose: a chart that looks like
NVDA 2016 often looks just as much like ZM 2020. The report flags when the
closest matches are mostly busts. Add your own analogs by appending to the YAML.

## Customizing

- **Universe and themes:** edit `config/universe.yaml` (every ticker needs a
  sector; every sector needs a benchmark ETF).
- **Data:** `trendscreener/data.py` defines a small provider interface. Yahoo
  is the default; add Polygon, FMP etc. by implementing `prices()` and
  `quarterly_revenue()`.

## Known limitations

- Yahoo data is unofficial and can have gaps; delisted tickers can't be fetched,
  which hides some of the failures (survivorship bias).
- Revenue history from Yahoo covers only about 5 quarters, so acceleration is
  approximate. With `--as-of`, revenue is lagged 45 days after quarter-end.
- The analog library is small and hand-picked. Treat it as context, not odds.

## Roadmap

Phase 2 backtest, Phase 3 news and catalyst tagging, Phase 4 theme detection, Phase 5 dashboard and alerts.
