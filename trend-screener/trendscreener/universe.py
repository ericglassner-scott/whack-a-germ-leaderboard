"""Loading the universe (sectors, themes, tickers) and the analog library."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


@dataclass
class Universe:
    benchmark: str
    sector_etfs: dict[str, str]
    themes: dict[str, dict]
    sectors: dict[str, str]  # ticker -> sector

    def themes_for(self, ticker: str) -> list[str]:
        return [t for t, d in self.themes.items() if ticker in d["tickers"]]

    @property
    def tickers(self) -> list[str]:
        return list(self.sectors)


@dataclass
class Analog:
    id: str
    ticker: str
    search_start: str
    search_end: str
    category: str
    story: str = ""
    extra: dict = field(default_factory=dict)


def load_universe(path: str | Path | None = None) -> Universe:
    cfg = yaml.safe_load(Path(path or CONFIG_DIR / "universe.yaml").read_text())
    sectors = cfg["tickers"]
    for theme, d in cfg["themes"].items():
        missing = [t for t in d["tickers"] if t not in sectors]
        if missing:
            raise ValueError(f"theme {theme!r} lists tickers with no sector: {missing}")
    unknown = {s for s in sectors.values() if s not in cfg["sectors"]}
    if unknown:
        raise ValueError(f"tickers use sectors with no benchmark ETF: {sorted(unknown)}")
    return Universe(cfg["benchmark"], cfg["sectors"], cfg["themes"], sectors)


def load_analogs(path: str | Path | None = None) -> list[Analog]:
    cfg = yaml.safe_load(Path(path or CONFIG_DIR / "analogs.yaml").read_text())
    out = []
    for a in cfg["analogs"]:
        a = {k: (str(v) if k in ("search_start", "search_end") else v) for k, v in a.items()}
        known = {k: a.pop(k) for k in ("id", "ticker", "search_start", "search_end", "category", "story") if k in a}
        out.append(Analog(**known, extra=a))
    return out
