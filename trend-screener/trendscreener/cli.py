"""Command line entry point.

    python -m trendscreener screen [--provider yfinance|synthetic] [--as-of DATE]
    python -m trendscreener analog TICKER [--provider ...] [--as-of DATE]
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from .analogs import find_analogs, load_analog_histories, narrative
from .data import get_provider
from .report import analog_table, build_report, write_outputs
from .screen import LOOKBACK_DAYS, run_screen
from .themes import theme_heat
from .universe import load_analogs, load_universe


def _provider(args):
    if args.provider == "yfinance":
        return get_provider("yfinance", cache_dir=args.cache)
    return get_provider("synthetic")


def cmd_screen(args) -> None:
    provider = _provider(args)
    universe = load_universe(args.universe)
    result = run_screen(provider, universe, as_of=args.as_of, use_fundamentals=not args.no_fundamentals)
    heat = theme_heat(result.scored, universe)

    analog_results, analog_errors = {}, {}
    if args.analogs > 0:
        histories, analog_errors = load_analog_histories(provider, load_analogs(args.analog_library))
        for t in result.scored.index[: args.analogs]:
            analog_results[t] = find_analogs(result.prices[t], histories, ticker=t)

    md = build_report(result, heat, analog_results, provider.name, args.top, args.k, analog_errors)
    paths = write_outputs(Path(args.out), md, result, heat, analog_results)
    print(md)
    print("\nWrote:", *[str(p) for p in paths], sep="\n  ")


def cmd_analog(args) -> None:
    provider = _provider(args)
    ref = pd.Timestamp(args.as_of) if args.as_of else pd.Timestamp.today().normalize()
    start = (ref - pd.Timedelta(days=LOOKBACK_DAYS)).date().isoformat()
    end = None if args.as_of is None else (ref + pd.Timedelta(days=1)).date().isoformat()
    px = provider.prices(args.ticker, start, end).loc[:ref]
    histories, errors = load_analog_histories(provider, load_analogs(args.analog_library))
    matches = find_analogs(px, histories, ticker=args.ticker)
    print(narrative(args.ticker, matches, args.k), "\n")
    if not matches.empty:
        print(analog_table(matches, len(matches) if args.all else args.k))
    for k, v in errors.items():
        print(f"(skipped analog {k}: {v})")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="trendscreener", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--provider", choices=["yfinance", "synthetic"], default="yfinance")
    common.add_argument("--as-of", help="point-in-time date (YYYY-MM-DD); uses only data up to then")
    common.add_argument("--cache", default=".cache", help="price cache directory")
    common.add_argument("--analog-library", help="path to an analogs.yaml (default: config/analogs.yaml)")
    common.add_argument("-k", type=int, default=3, help="analogs to show per stock")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("screen", parents=[common], help="rank the universe and write a report")
    s.add_argument("--universe", help="path to a universe.yaml (default: config/universe.yaml)")
    s.add_argument("--top", type=int, default=15)
    s.add_argument("--analogs", type=int, default=8, help="run analog matching for the top N stocks")
    s.add_argument("--no-fundamentals", action="store_true")
    s.add_argument("--out", default="output")
    s.set_defaults(func=cmd_screen)

    a = sub.add_parser("analog", parents=[common], help="'this stock's trend is just like ...' for one ticker")
    a.add_argument("ticker")
    a.add_argument("--all", action="store_true", help="show every analog, not just the top k")
    a.set_defaults(func=cmd_analog)

    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
