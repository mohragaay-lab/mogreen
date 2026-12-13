"""Price history: download from the broker once, keep it on disk, top it up daily.

The broker allows only 20 price-history calls a minute, so downloads are paced
and saved in the app's folder. After the first download only new days are fetched.
"""

from __future__ import annotations

import json
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

SPLIT_JUMP = 0.25  # EGX moves are capped near 20% a day; a bigger jump is a split or bonus
HISTORY_START = "2017-01-01"
PACE_SECONDS = 3.2  # stays under 20 calls a minute


def adjust_splits(df: pd.DataFrame) -> pd.DataFrame:
    """Make past prices comparable after splits and bonus shares."""
    if len(df) < 2:
        return df
    df = df.copy()
    ratio = df["close"] / df["close"].shift(1)
    for day in df.index[(ratio - 1).abs() > SPLIT_JUMP]:
        r = float(ratio.loc[day])
        before = df.index < day
        for col in ("open", "high", "low", "close"):
            df.loc[before, col] = df.loc[before, col] * r
        df.loc[before, "volume"] = df.loc[before, "volume"] / r
    return df


class History:
    def __init__(self, folder: Path, client=None, sleep=time.sleep):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.client = client
        self.sleep = sleep
        self.fresh_on: str | None = None  # date of the last full top-up

    def _path(self, symbol: str) -> Path:
        return self.folder / f"{symbol}.csv"

    def load(self, symbol: str) -> pd.DataFrame:
        p = self._path(symbol)
        if not p.exists():
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
        try:
            df = pd.read_csv(p, index_col=0, parse_dates=True)
        except (pd.errors.EmptyDataError, pd.errors.ParserError, ValueError, OSError):
            # A broken or empty file (e.g. a symbol the broker doesn't know): treat as no data.
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
        if not {"close", "volume"}.issubset(df.columns):
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
        return df

    def _fetch(self, symbol: str, date_from: str, date_to: str) -> pd.DataFrame:
        from younit import ChartPeriod  # only needed when online

        candles = self.client.historical_prices(
            symbol, period=ChartPeriod.DAY, date_from=date_from, date_to=date_to
        )
        rows = [
            {"date": pd.Timestamp(c.timestamp.date()), "open": c.open, "high": c.high,
             "low": c.low, "close": c.close, "volume": c.volume}
            for c in candles if c.timestamp and c.close
        ]
        if not rows:
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
        return pd.DataFrame(rows).drop_duplicates("date").set_index("date").sort_index()

    def update(self, symbol: str, today: date | None = None) -> pd.DataFrame:
        today = today or date.today()
        old = self.load(symbol)
        start = HISTORY_START if old.empty else str((old.index[-1] + timedelta(days=1)).date())
        if old.empty or old.index[-1].date() < today - timedelta(days=1):
            new = self._fetch(symbol, start, str(today))
            self.sleep(PACE_SECONDS)
            df = pd.concat([old, new]) if not old.empty else new
            df = df[~df.index.duplicated(keep="last")].sort_index()
            if not df.empty:  # never leave an empty file behind
                df.to_csv(self._path(symbol))
        else:
            df = old
        return df

    def universe(self) -> list[str]:
        """Local EGX stocks (no bonds, T-bills or OTC). Cached for a day."""
        p = self.folder / "_universe.json"
        if p.exists() and time.time() - p.stat().st_mtime < 86_400:
            return json.loads(p.read_text())
        stocks = self.client.list_by_class("LocalSecurity_IN")
        syms = sorted({s.symbol for s in stocks if s.symbol and (s.market_id in (None, 1))})
        p.write_text(json.dumps(syms))
        return syms

    def load_all(self, symbols: list[str]) -> dict[str, pd.DataFrame]:
        out = {}
        for s in symbols:
            df = self.load(s)
            if not df.empty:
                out[s] = adjust_splits(df)
        return out


def liquid_symbols(data: dict[str, pd.DataFrame], min_value: float, days: int = 60) -> list[str]:
    """Stocks whose recent average traded value is at least half the system's minimum.
    Only these need a daily update; the rest are checked once a week."""
    out = []
    for sym, df in data.items():
        if len(df) and float((df["close"] * df["volume"]).tail(days).mean()) >= min_value / 2:
            out.append(sym)
    return out
