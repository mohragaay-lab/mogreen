"""Backtest a system on past EGX prices, with the same rules the live robot follows.

Timing: signals are read at the close; orders happen the next trading day.
- Buy: a limit order at the signal close + buy_limit_pct. It fills only if the
  next day's low reaches it, and never when the stock is locked at limit-up.
- Sell: fills next day at that day's typical price, unless the stock is locked at
  limit-down (then it tries again the day after).
- Costs: broker commission + stamp duty (0.05%) on every buy and sell.
- Minimum trade size and the money limit apply.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import pandas as pd

from .fees import FEE_PCT, MIN_FEE_EGP, fee
from .strategy import Evaluator

STAMP_PCT = 0.0  # stamp duty is 0% for Egyptian clients (EFG contract); it's inside the fee % if it applies
LIMIT_LOCK = 0.19  # a move this big in a day = locked at the price limit


@dataclass
class Position:
    symbol: str
    qty: int
    entry_price: float
    entry_date: object
    days_held: int = 0


@dataclass
class Result:
    equity: pd.Series
    trades: list[dict]
    events: list[dict]
    stats: dict = field(default_factory=dict)
    put_in: pd.Series | None = None


def typical(row) -> float:
    return (row["high"] + row["low"] + row["close"]) / 3


def run(
    system: dict,
    data: dict[str, pd.DataFrame],
    market: pd.DataFrame | None = None,
    capital: float = 10_000.0,
    commission_pct: float = FEE_PCT,
    start=None,
    end=None,
    limit: float | None = None,
    monthly_add: float = 0.0,
    min_fee: float = MIN_FEE_EGP,
) -> Result:
    """`limit`: the most money the robot may use (default: the money put in so far).
    Pass float("inf") to let profits be reinvested, as in research.
    `monthly_add`: money added on the first trading day of every month after the start."""
    ev = Evaluator(system, data, market)
    cost = (commission_pct + STAMP_PCT) / 100
    sz, od = system["sizing"], system["orders"]
    dates = list(ev.market_ok.index)
    if start is not None:
        dates = [d for d in dates if d >= pd.Timestamp(start)]
    if end is not None:
        dates = [d for d in dates if d <= pd.Timestamp(end)]

    cash = capital
    put_in = capital  # money added so far
    units, nav_curve, put_curve = capital, {}, {}  # unit value: return without the effect of adding money
    last_month = None
    pos: dict[str, Position] = {}
    pending_buys: list[tuple[str, float]] = []  # (symbol, limit price)
    pending_sells: dict[str, str] = {}  # symbol -> reason
    trades, events, curve = [], [], {}

    def price_on(sym, day, col="close"):
        df = data[sym]
        if day not in df.index:
            return None
        v = float(df.at[day, col])
        return v if v == v and v > 0 else None  # skip missing or bad prices

    def value_px(sym, day, fallback):
        """Price to value a held stock: today's close, else its last close before today
        (a stock with no trade today kept its last price; valuing it at the buy price made fake drops)."""
        px = price_on(sym, day)
        if px is not None:
            return px
        s = data[sym]["close"].loc[:day].dropna()
        s = s[s > 0]
        return float(s.iloc[-1]) if len(s) else fallback

    def prev_close(sym, day):
        df = data[sym]
        i = df.index.get_indexer([day])[0]
        return float(df["close"].iloc[i - 1]) if i > 0 else None

    for day in dates:
        # 0) monthly saving: new money arrives on the month's first trading day
        if monthly_add > 0 and last_month is not None and (day.year, day.month) != last_month:
            before = cash + sum(p.qty * value_px(s, day, p.entry_price) for s, p in pos.items())
            nav = before / units if units else 1.0
            units += monthly_add / nav if nav > 0 else 0
            cash += monthly_add
            put_in += monthly_add
        last_month = (day.year, day.month)

        # 1) sells first
        for sym, reason in list(pending_sells.items()):
            p = pos.get(sym)
            if p is None:
                pending_sells.pop(sym)
                continue
            if day not in data[sym].index:
                continue  # no trading in this stock today: try again
            row, pc = data[sym].loc[day], prev_close(sym, day)
            if pc and row["high"] <= pc * (1 - LIMIT_LOCK):
                events.append({"date": day, "symbol": sym, "event": "sell_stuck_limit_down"})
                continue
            px = typical(row)
            value, paid = p.qty * px, p.qty * p.entry_price
            cash += value - fee(value, commission_pct, min_fee)
            trades.append({"symbol": sym, "entry_date": p.entry_date, "exit_date": day,
                           "entry": p.entry_price, "exit": px, "qty": p.qty, "reason": reason,
                           "pnl": value - fee(value, commission_pct, min_fee) - paid - fee(paid, commission_pct, min_fee)})
            del pos[sym]
            pending_sells.pop(sym)

        # 2) then buys
        held_value = sum(p.qty * value_px(s, day, p.entry_price) for s, p in pos.items())
        budget_total = min(put_in if limit is None else limit, cash + held_value)  # limit vs money really there
        for sym, limit_px in pending_buys:
            if sym in pos or day not in data[sym].index:
                continue
            row, pc = data[sym].loc[day], prev_close(sym, day)
            if pc and row["low"] >= pc * (1 + LIMIT_LOCK):
                events.append({"date": day, "symbol": sym, "event": "skip_limit_up"})
                continue
            if row["low"] > limit_px:
                events.append({"date": day, "symbol": sym, "event": "missed_price_moved"})
                continue
            px = min(limit_px, typical(row))
            want = budget_total * sz["pct_per_position"] / 100
            spend = min(want, cash / (1 + cost))
            if spend < sz["min_trade_egp"]:
                events.append({"date": day, "symbol": sym, "event": "skip_not_enough_cash"})
                continue
            qty = math.floor(spend / px)
            while qty > 0 and qty * px + fee(qty * px, commission_pct, min_fee) > cash:
                qty -= 1
            if qty <= 0:
                continue
            cash -= qty * px + fee(qty * px, commission_pct, min_fee)
            pos[sym] = Position(sym, qty, px, day)
        pending_buys = []

        # 3) read signals at today's close
        for p in pos.values():
            if day in data[p.symbol].index:
                p.days_held += 1
        sig = ev.signals_on(day, set(pos))
        if system.get("market_filter") and not sig["market_ok"]:
            for sym in pos:
                pending_sells.setdefault(sym, "market_filter")
        for sym in sig["sell"]:
            pending_sells.setdefault(sym, "sell_rule")
        for sym, p in pos.items():
            c = price_on(sym, day)
            if c is None:
                continue
            if system.get("stop_loss_pct") and c <= p.entry_price * (1 - system["stop_loss_pct"] / 100):
                pending_sells.setdefault(sym, "stop_loss")
            if system.get("take_profit_pct") and c >= p.entry_price * (1 + system["take_profit_pct"] / 100):
                pending_sells.setdefault(sym, "take_profit")
            if system.get("max_hold_days") and p.days_held >= system["max_hold_days"]:
                pending_sells.setdefault(sym, "max_hold")
        slots = sz["max_positions"] - len(pos) + len([s for s in pending_sells if s in pos])
        for sym in sig["buy"]:
            if slots <= 0:
                events.append({"date": day, "symbol": sym, "event": "skip_no_free_slot"})
                continue
            pending_buys.append((sym, price_on(sym, day) * (1 + od["buy_limit_pct_above_close"] / 100)))
            slots -= 1

        held_value = sum(p.qty * value_px(s, day, p.entry_price) for s, p in pos.items())
        curve[day] = cash + held_value
        nav_curve[day] = curve[day] / units if units else 1.0
        put_curve[day] = put_in

    equity = pd.Series(curve, dtype=float)
    res = Result(equity, trades, events, stats(equity, trades, capital))
    if not equity.empty:
        nav = pd.Series(nav_curve, dtype=float)
        years = max((equity.index[-1] - equity.index[0]).days / 365.25, 1 / 365.25)
        res.stats.update({
            "put_in": round(put_in, 2),
            "profit": round(float(equity.iloc[-1]) - put_in, 2),
            "profit_pct": round((float(equity.iloc[-1]) / put_in - 1) * 100, 2) if put_in else 0.0,
            # Yearly return and worst drop measured on the unit value, so adding money doesn't flatter them.
            "cagr_pct": round((float(nav.iloc[-1]) ** (1 / years) - 1) * 100, 2),
            "max_drawdown_pct": round(float(((nav / nav.cummax()) - 1).min() * 100), 2),
        })
        res.put_in = pd.Series(put_curve, dtype=float)
    return res


def buy_and_hold(prices: pd.DataFrame, dates, capital: float, monthly_add: float = 0.0,
                 commission_pct: float = FEE_PCT, min_fee: float = MIN_FEE_EGP) -> pd.Series:
    """Simply buying the benchmark (e.g. the EGX30 fund) with the same money on the same days."""
    cost = (commission_pct + STAMP_PCT) / 100
    close = prices["close"].reindex(pd.DatetimeIndex(dates)).ffill()
    units, started, last_month, out = 0.0, False, None, {}
    for day, px in close.items():
        month = (day.year, day.month)
        if px == px and px > 0:
            if not started:
                units, started = (capital - fee(capital, commission_pct, min_fee)) / px, True
            elif monthly_add > 0 and month != last_month:
                units += (monthly_add - fee(monthly_add, commission_pct, min_fee)) / px
            out[day] = units * px
        else:
            out[day] = float("nan")
        last_month = month
    return pd.Series(out, dtype=float)


def stats(equity: pd.Series, trades: list[dict], capital: float) -> dict:
    if equity.empty:
        return {}
    final = float(equity.iloc[-1])
    years = max((equity.index[-1] - equity.index[0]).days / 365.25, 1 / 365.25)
    peak = equity.cummax()
    dd = float(((equity / peak) - 1).min() * 100)
    wins = [t for t in trades if t["pnl"] > 0]
    return {
        "start": str(equity.index[0].date()),
        "end": str(equity.index[-1].date()),
        "capital": capital,
        "final": round(final, 2),
        "total_return_pct": round((final / capital - 1) * 100, 2),
        "cagr_pct": round(((final / capital) ** (1 / years) - 1) * 100, 2),
        "max_drawdown_pct": round(dd, 2),
        "trades": len(trades),
        "win_rate_pct": round(len(wins) / len(trades) * 100, 1) if trades else 0.0,
        "trades_per_month": round(len(trades) / (years * 12), 1),
    }
