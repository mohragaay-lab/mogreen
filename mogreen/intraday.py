"""Record today's 1-minute candles after the close, for future intraday (day-trading) tests.

The broker has no intraday history yet: only today's candles, rebuilt from the trade tape.
So every market day after 14:40 Mo Green saves them for the stocks that may be traded
same-day (the exchange's Intraday list) and are busy enough. After a few weeks this gives
real minute-by-minute prices to test day-trading rules on before risking money.
Reading the trade tape doesn't count toward the broker's rate limits.
"""

from __future__ import annotations

import time
from datetime import date, datetime, time as dtime
from pathlib import Path

import pandas as pd

MAX_SYMBOLS = 250  # 17 Dec: record the whole Intraday list, not just the 2-3 busiest stocks
PACE_SECONDS = 1.5  # gentle on the broker even though the trade tape isn't rate-limited


def due(now: datetime, folder: Path) -> bool:
    if now.weekday() in (4, 5) or now.time() < dtime(14, 40) or now.time() > dtime(23, 0):
        return False
    return (Path(folder) / "_last.txt").read_text().strip() != str(now.date()) if (Path(folder) / "_last.txt").exists() else True


def eligible(client, liquid: list[str]) -> list[str]:
    """Liquid stocks on the exchange's same-day (T0) list, busiest first."""
    same_day = {s.symbol for s in client.list_same_day_eligible() if s.symbol}
    return [s for s in liquid if s in same_day][:MAX_SYMBOLS]


def record_day(client, symbols: list[str], folder: Path, day: date, sleep=time.sleep) -> int:
    out = Path(folder) / str(day)
    out.mkdir(parents=True, exist_ok=True)
    saved = 0
    for sym in symbols:
        if (out / f"{sym}.csv").exists():
            continue  # already saved earlier today (Mo Green was closed half-way)
        candles = None
        for _ in range(2):  # one retry: a slow answer shouldn't lose the stock for the day
            try:
                candles = client.today_candles(sym, minutes=1, timeout=15)
                break
            except Exception:  # noqa: BLE001  one stock failing shouldn't stop the rest
                sleep(PACE_SECONDS)
        sleep(PACE_SECONDS)
        if not candles:
            continue
        rows = [{"time": c.timestamp, "open": c.open, "high": c.high, "low": c.low, "close": c.close,
                 "volume": c.volume} for c in candles if c.timestamp and c.close]
        if rows:
            pd.DataFrame(rows).to_csv(out / f"{sym}.csv", index=False)
            saved += 1
    (Path(folder) / "_last.txt").write_text(str(day))
    return saved


def days_recorded(folder: Path) -> int:
    f = Path(folder)
    return len([p for p in f.iterdir() if p.is_dir()]) if f.exists() else 0
