"""Demo broker: lets you try all of Mo Green without a real broker key.

Type `demo` as the Trading ID (and anything as the API key). Prices and stocks are
MADE UP (names DEMOA, DEMOB…), orders fill at once, and the robot works at any hour,
so you can watch it plan, buy and sell straight away. Nothing real is traded.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from .broker import Broker, Holding, OrderInfo, Quote

SYMBOLS = ["DEMOA", "DEMOB", "DEMOC", "DEMOD", "DEMOE", "DEMOF", "DEMOG", "DEMOH", "DEMOI", "DEMOJ"]
BREAKOUTS = {"DEMOA", "DEMOC", "DEMOF", "DEMOH"}  # these end on a fresh high with big volume


def make_history(symbol: str, end: date) -> pd.DataFrame:
    seed = sum(map(ord, symbol))
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2017-01-02", end)
    n = len(idx)
    if symbol == "EGX30":
        c = 10_000 * np.exp(np.cumsum(rng.normal(0.0006, 0.009, n)))
        return pd.DataFrame({"open": c, "high": c * 1.005, "low": c * 0.995, "close": c, "volume": 1e9}, index=idx)
    drift = 0.0009 if symbol in BREAKOUTS else rng.uniform(-0.0003, 0.0007)
    r = rng.normal(drift, 0.016, n)
    if symbol in BREAKOUTS:
        r[-60:-1] = rng.normal(0.0009, 0.015, 59)  # a calm climb, then a breakout day
        r[-1] = 0.03
    c = 30 * np.exp(np.cumsum(r))
    vol = rng.lognormal(13.8, 0.35, n)
    if symbol in BREAKOUTS:
        vol[-1] = vol[-21:-1].mean() * 3
    return pd.DataFrame({"open": c, "high": c * 1.012, "low": c * 0.988, "close": c, "volume": vol}, index=idx)


class _FakeClient:
    """Answers the two questions the price downloader asks."""

    def list_by_class(self, cls):
        return [SimpleNamespace(symbol=s, market_id=1) for s in SYMBOLS]

    def historical_prices(self, symbol, period=None, date_from=None, date_to=None):
        end = date.today() - timedelta(days=1)
        df = make_history(symbol, end)
        df = df[(df.index >= pd.Timestamp(date_from)) & (df.index <= pd.Timestamp(date_to))]
        return [SimpleNamespace(timestamp=datetime.combine(d.date(), datetime.min.time()), open=row.open,
                                high=row.high, low=row.low, close=row.close, volume=row.volume)
                for d, row in df.iterrows()]


class DemoBroker(Broker):
    name = "Demo broker (made-up prices)"
    demo = True

    def __init__(self, folder: Path, cash: float = 100_000.0):
        self.path = Path(folder) / "demo_broker.json"
        self.c = _FakeClient()
        self._cash = cash
        self.hold: dict[str, Holding] = {}
        self.orders: dict[int, OrderInfo] = {}
        if self.path.exists():
            d = json.loads(self.path.read_text("utf-8"))
            self._cash = d["cash"]
            self.hold = {k: Holding(**v) for k, v in d["hold"].items()}
            self.orders = {int(k): OrderInfo(**v) for k, v in d["orders"].items()}

    def _save(self):
        self.path.write_text(json.dumps({"cash": self._cash, "hold": {k: asdict(v) for k, v in self.hold.items()},
                                         "orders": {k: asdict(v) for k, v in self.orders.items()}}), "utf-8")

    def _last(self, symbol: str) -> float:
        df = make_history(symbol, date.today() - timedelta(days=1))
        wiggle = 1 + 0.004 * np.sin(datetime.now().minute / 9.5 + len(symbol))  # moves a little during the day
        return round(float(df["close"].iloc[-1]) * wiggle, 2)

    def market_open(self):
        return True

    def cash(self):
        return self._cash

    def holdings(self):
        for s, h in self.hold.items():
            h.last = self._last(s)
        return dict(self.hold)

    def quote(self, symbol):
        last = self._last(symbol)
        base = float(make_history(symbol, date.today() - timedelta(days=1))["close"].iloc[-1])
        return Quote(symbol, last, round(base * 0.8, 2), round(base * 1.2, 2))

    def open_orders(self):
        return [o for o in self.orders.values() if o.status in ("open", "partial")]

    def order(self, order_id):
        return self.orders[order_id]

    def _place(self, side, symbol, qty, price):
        oid = max(self.orders, default=0) + 1
        o = OrderInfo(oid, symbol, side, qty, qty, price, "filled")
        if side == "buy":
            self._cash -= qty * price * 1.002
            h = self.hold.get(symbol) or Holding(symbol, 0, 0, price, price)
            h.avg_price = (h.avg_price * h.qty + price * qty) / (h.qty + qty)
            h.qty += qty
            h.sellable += qty
            self.hold[symbol] = h
        else:
            h = self.hold[symbol]
            self._cash += qty * price * 0.998
            h.qty -= qty
            h.sellable -= qty
            if h.qty <= 0:
                del self.hold[symbol]
        self.orders[oid] = o
        self._save()
        return oid

    def buy_limit(self, symbol, qty, price):
        return self._place("buy", symbol, qty, price)

    def sell_limit(self, symbol, qty, price):
        return self._place("sell", symbol, qty, price)

    def same_day_list(self):
        return {s.symbol for s in self.c.list_by_class("LocalSecurity_IN")}

    def today_bars(self, symbol, minutes):
        """Made-up candles from 10:00 until now, gently drifting."""
        now = datetime.now().replace(second=0, microsecond=0)
        start = now.replace(hour=10, minute=0)
        if now <= start:
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
        base = float(make_history(symbol, date.today() - timedelta(days=1))["close"].iloc[-1])
        idx = pd.date_range(start, now, freq=f"{minutes}min", inclusive="left")
        k = np.arange(len(idx))
        close = base * (1 + 0.006 * np.sin(k / 4 + len(symbol)) + 0.0004 * k)
        df = pd.DataFrame({"open": close * 0.999, "high": close * 1.002, "low": close * 0.997, "close": close,
                           "volume": 10_000 + 500 * k}, index=idx)
        return df.round(3)

    def sell_same_day(self, symbol, qty, price):
        return self._place("sell", symbol, qty, price)

    def cancel(self, order_id):
        o = self.orders.get(order_id)
        if o and o.status in ("open", "partial"):
            o.status = "cancelled"
            self._save()
