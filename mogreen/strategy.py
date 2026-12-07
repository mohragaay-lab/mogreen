"""Turn a system into buy/sell signals. Used by both the backtest and the live robot,
so the robot trades exactly what the backtest tested."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .indicators import compute


class Evaluator:
    def __init__(self, system: dict, data: dict[str, pd.DataFrame], market: pd.DataFrame | None = None):
        self.s = system
        self.data = {k: v for k, v in data.items() if len(v)}
        self.market = market
        self._cache: dict[tuple, pd.Series] = {}
        self.entry: dict[str, pd.Series] = {}
        self.exit: dict[str, pd.Series] = {}
        self.rank: dict[str, pd.Series] = {}
        self.eligible: dict[str, pd.Series] = {}
        for sym, df in self.data.items():
            self.eligible[sym] = self._eligible(sym, df)
            self.entry[sym] = self._all(df, sym, system["entry"]) & self.eligible[sym]
            self.exit[sym] = self._any(df, sym, system["exit"])
            rb = system.get("rank_by")
            self.rank[sym] = self.expr(df, sym, rb) if rb else pd.Series(0.0, index=df.index)
        self.market_ok = self._market_ok()

    # -- building blocks
    def expr(self, df: pd.DataFrame, key: str, e) -> pd.Series:
        if isinstance(e, (int, float)):
            return pd.Series(float(e), index=df.index)
        ck = (key, json.dumps(e, sort_keys=True))
        if ck not in self._cache:
            s = compute(df, e["ind"], e.get("period"))
            if e.get("shift"):
                s = s.shift(e["shift"])
            if e.get("mult") not in (None, 1):
                s = s * e["mult"]
            self._cache[ck] = s
        return self._cache[ck]

    def cond(self, df: pd.DataFrame, key: str, c: dict) -> pd.Series:
        left, right = self.expr(df, key, c["left"]), self.expr(df, key, c["right"])
        op = c["op"]
        valid = left.notna() & right.notna()
        if op == ">":
            r = left > right
        elif op == "<":
            r = left < right
        elif op == ">=":
            r = left >= right
        elif op == "<=":
            r = left <= right
        elif op == "crosses_above":
            r = (left > right) & (left.shift(1) <= right.shift(1))
        else:
            r = (left < right) & (left.shift(1) >= right.shift(1))
        r = (r & valid).astype(bool)
        days = c.get("for_days", 1)
        if days > 1:
            r = r.astype(int).rolling(days, min_periods=days).sum().eq(days)
        return r

    def _all(self, df, key, conds) -> pd.Series:
        out = pd.Series(True, index=df.index)
        for c in conds:
            out &= self.cond(df, key, c)
        return out

    def _any(self, df, key, conds) -> pd.Series:
        out = pd.Series(False, index=df.index)
        for c in conds:
            out |= self.cond(df, key, c)
        return out

    def _eligible(self, sym: str, df: pd.DataFrame) -> pd.Series:
        u = self.s["universe"]
        ok = pd.Series(True, index=df.index)
        if u.get("symbols") and sym not in u["symbols"]:
            ok[:] = False
        if sym in (u.get("exclude") or []):
            ok[:] = False
        avg_val = compute(df, "avg_value", u["avg_days"])
        ok &= avg_val >= u["min_avg_value_egp"]
        ok &= pd.Series(np.arange(1, len(df) + 1) >= u["min_history_days"], index=df.index)
        return ok

    def _market_ok(self) -> pd.Series:
        mf = self.s.get("market_filter")
        all_dates = sorted(set().union(*[set(d.index) for d in self.data.values()])) if self.data else []
        idx = pd.Index(all_dates)
        if not mf:
            return pd.Series(True, index=idx)
        if self.market is not None and len(self.market):
            ok = self._all(self.market, "__market__", mf["conditions"])
            return ok.reindex(idx).ffill().fillna(False).astype(bool)
        # No index data: use breadth instead (half the stocks above their 200-day average)
        above = []
        for sym, df in self.data.items():
            above.append((df["close"] > compute(df, "sma", 200)).reindex(idx))
        share = pd.concat(above, axis=1).mean(axis=1)
        return (share >= 0.5).fillna(False)

    # -- what to do on one day
    def signals_on(self, day, held: set[str]) -> dict:
        """Return {'market_ok', 'sell': [...], 'buy': [ranked symbols]} for the close of `day`."""
        mok = bool(self.market_ok.get(day, False))
        sells, buys = [], []
        for sym in self.data:
            df = self.data[sym]
            if day not in df.index:
                continue
            if sym in held and bool(self.exit[sym].get(day, False)):
                sells.append(sym)
            if sym not in held and mok and bool(self.entry[sym].get(day, False)):
                buys.append((float(self.rank[sym].get(day, 0.0) or 0.0), sym))
        buys.sort(reverse=True)
        return {"market_ok": mok, "sell": sells, "buy": [s for _, s in buys]}
