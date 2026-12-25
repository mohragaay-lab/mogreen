"""Day trading: run an "intraday" system (see system.INTRADAY) inside one session.

Each morning it picks the stocks to follow: the exchange's live Intraday (T+0) list, filtered by the
system's liquidity rules, busiest or best-ranked first. Then, every minute during the session:

- sells: take profit / stop loss on the live price, the system's sell rules on today's candles,
  and everything still held at the system's sell-all time, with same-day (T+0) sells;
- buys: on each new candle, the system's buy rules on today's completed candles, at a limit price
  a little above the last price, never chasing (a buy that doesn't fill in two candles is cancelled);
- never buys the same stock twice in a day, never has a buy and a sell in one stock at once,
  and at most `max_trades_per_day` buys a day.

The broker stays the truth: fills come through Robot._sync, like daily systems.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta

import pandas as pd

from .broker import BrokerError
from .strategy import Evaluator

URGENT_REPRICE_MIN = 2  # an unfilled urgent sell is re-priced after this many minutes
HARD_STOP = (14, 12)  # after this, stop sending; anything still held is carried to tomorrow


def _hm(text: str) -> tuple[int, int]:
    h, m = str(text).split(":")
    return int(h), int(m)


class BarEvaluator(Evaluator):
    """The daily Evaluator's rules, applied to today's candles. Values with "tf": "daily" come from
    daily prices (the last completed day), so "price above yesterday's close" works."""

    def __init__(self, system: dict, bars: dict[str, pd.DataFrame], daily: dict[str, pd.DataFrame]):
        self.s = system
        self.data = {k: v for k, v in bars.items() if len(v)}
        self.daily = daily
        self.market = None
        self._cache = {}

    def expr(self, df, key, e):
        if isinstance(e, dict) and e.get("ind") in ("opening_high", "opening_low", "opening_volume"):
            # The session's first N minutes (10:00 to 10:00+N): known once a candle after that window is done.
            mins = int(e.get("period") or 15)
            idx = df.index
            if not len(idx):
                return pd.Series(dtype=float)
            first = idx[0]
            start = first.replace(hour=10, minute=0, second=0, microsecond=0)
            end = start + timedelta(minutes=mins)
            win = df[idx < end]
            if not len(win) or idx[-1] < end:
                val = float("nan")
            else:
                val = float(win["high"].max() if e["ind"] == "opening_high" else
                            win["volume"].sum() if e["ind"] == "opening_volume" else win["low"].min())
            if e.get("mult") not in (None, 1):
                val *= e["mult"]
            return pd.Series(val, index=idx)
        if isinstance(e, dict) and e.get("tf") == "daily":
            from .indicators import compute

            d = self.daily.get(key)
            if d is None or not len(d):
                return pd.Series(float("nan"), index=df.index)
            v = compute(d, e["ind"], e.get("period"))
            if e.get("shift"):
                v = v.shift(e["shift"])
            last = float(v.iloc[-1]) if len(v) else float("nan")
            if e.get("mult") not in (None, 1):
                last *= e["mult"]
            return pd.Series(last, index=df.index)
        return super().expr(df, key, e)

    def entry_now(self, sym: str) -> bool:
        df = self.data.get(sym)
        if df is None or not len(df):
            return False
        return bool(self._all(df, sym, self.s["entry"]).iloc[-1])

    def exit_now(self, sym: str) -> bool:
        df = self.data.get(sym)
        if df is None or not len(df) or not self.s["exit"]:
            return False
        return bool(self._any(df, sym, self.s["exit"]).iloc[-1])


class DayTrader:
    def __init__(self, robot):
        self.r = robot

    # ------------------------------------------------------------ helpers
    @property
    def st(self):
        return self.r.st

    @property
    def s(self) -> dict:
        return self.r.system

    @property
    def d(self) -> dict:
        return self.s["intraday"]

    def _day(self, now: datetime) -> dict:
        day = self.st.d.get("day")
        if not day or day.get("date") != str(now.date()):
            day = {"date": str(now.date()), "watch": None, "traded": [], "buys": 0, "last_bar": None,
                   "said": []}
            self.st.d["day"] = day
        return day

    def _say_once(self, day: dict, key: str, text: str, color: str = "") -> None:
        if key not in day["said"]:
            day["said"].append(key)
            self.r.log(text, color)

    def _bar_index(self, now: datetime) -> int:
        mins = (now.hour - 10) * 60 + now.minute
        return mins // self.d["bar_minutes"]

    def _completed(self, bars: pd.DataFrame, now: datetime) -> pd.DataFrame:
        """Drop the candle that is still forming."""
        if not len(bars):
            return bars
        step = timedelta(minutes=self.d["bar_minutes"])
        last = bars.index[-1]
        last = last.to_pydatetime() if hasattr(last, "to_pydatetime") else last
        if last.tzinfo is None and now.tzinfo is not None:
            last = last.replace(tzinfo=now.tzinfo)
        return bars.iloc[:-1] if last + step > now else bars

    def _intraday_positions(self, today: str) -> dict:
        return {k: p for k, p in self.st["positions"].items() if p.get("intraday") and p.get("entry_date") == today}

    def _open(self, sym: str, side: str) -> list[dict]:
        return [o for o in self.r._open_records() if o["symbol"] == sym and o["side"] == side]

    # ------------------------------------------------------------ the morning: what to follow
    def _setup(self, day: dict, now: datetime) -> None:
        r = self.r
        if r.history is None:
            day["watch"] = []
            return
        try:
            same_day = r.b.same_day_list()
        except BrokerError as exc:
            if exc.kind in ("unreachable", "other"):
                raise
            same_day = set()
        if not same_day:
            self._say_once(day, "nolist", "Couldn't read today's Intraday (T+0) list from the broker. "
                                          "Trying again in a minute.", "amber")
            return
        u = self.s["universe"]
        syms = sorted(same_day & set(r.history.universe()) if hasattr(r.history, "universe") else same_day)
        if u.get("symbols"):
            syms = [x for x in syms if x in u["symbols"]]
        syms = [x for x in syms if x not in (u.get("exclude") or [])]
        data = r.history.load_all(syms)
        data = {k: v[v.index.date < now.date()] for k, v in data.items()}
        ev = Evaluator(self.s, data, None)
        if self.s.get("market_filter"):
            mdf = r.history.load(self.s["market_filter"]["symbol"])
            mdf = mdf[mdf.index.date < now.date()] if len(mdf) else None
            ev = Evaluator(self.s, data, mdf if mdf is not None and len(mdf) else None)
        ranked = []
        for sym, df in ev.data.items():
            if not len(df):
                continue
            last = df.index[-1]
            if not bool(ev.eligible[sym].get(last, False)):
                continue
            if self.s.get("rank_by"):
                score = ev.rank[sym].get(last, 0.0)
            else:  # busiest first: average daily traded value
                from .indicators import compute

                score = compute(df, "avg_value", u.get("avg_days") or 20).iloc[-1]
            ranked.append((float(score) if score == score and score is not None else 0.0, sym))
        if self.s.get("market_filter") and len(ev.market_ok) and not bool(ev.market_ok.iloc[-1]):
            day["watch"] = []
            self._say_once(day, "market", "Day trading: your market filter says no buys today.")
            return
        ranked.sort(reverse=True)
        day["watch"] = [s for _, s in ranked[: int(self.d["watch"])]]
        if self.d.get("pick") == "random":
            import random

            random.Random(f"{now.date()}-{len(day['watch'])}").shuffle(day["watch"])
        day["list_size"] = len(same_day)
        if day["watch"]:
            shown = ", ".join(sorted(day["watch"])[:10] if self.d.get("pick") == "random" else day["watch"][:10]) + (f" and {len(day['watch']) - 10} more" if len(day["watch"]) > 10 else "")
            r.log(f"Day trading today: following {len(day['watch'])} stocks from the Intraday list "
                  f"({len(same_day)} stocks): {shown}.")
        else:
            r.log("Day trading today: no stock on the Intraday list passes your rules.", "amber")
        self._daily, self._daily_for = data, str(now.date())

    # ------------------------------------------------------------ every minute
    def tick(self, now: datetime) -> None:
        r, d = self.r, self.d
        today = str(now.date())
        day = self._day(now)
        hm = (now.hour, now.minute)
        self._carry_over(today)
        self._restore(today)
        held = self._intraday_positions(today)
        selling_all = r.st["status"]["state"] in ("selling_then_stop", "selling_then_switch")
        if hm >= HARD_STOP:
            if not d.get("overnight"):
                self._end_of_day(day, held)
            else:
                self._cancel_buys("market closing")
            return
        # 1. Old orders: cancel buys that didn't fill in two candles; re-price urgent sells.
        self._tidy_orders(now, hm >= _hm(d["close_all"]) or selling_all)
        # 2. Sells
        overnight = bool(d.get("overnight"))
        must_close = (hm >= _hm(d["close_all"]) and not overnight) or selling_all
        bars_needed = bool(self.s["exit"]) and not must_close
        evaluator = None
        bar_now = self._bar_index(now)
        new_bar = day.get("last_bar") != bar_now
        if held and bars_needed and new_bar:
            evaluator = self._evaluate(list(held), now)
        for sym, p in held.items():
            if self._open(sym, "sell"):
                continue
            q = r.b.quote(sym)
            why = None
            if must_close:
                why = "day trading: sell everything by " + d["close_all"] if not selling_all else "you stopped the robot"
            elif self.s.get("stop_loss_pct") and q.last <= p["entry_price"] * (1 - self.s["stop_loss_pct"] / 100):
                why = f"stop loss ({self.s['stop_loss_pct']:g}%)"
            elif self.s.get("take_profit_pct") and q.last >= p["entry_price"] * (1 + self.s["take_profit_pct"] / 100):
                why = f"take profit ({self.s['take_profit_pct']:g}%)"
            elif d.get("hold_minutes") and not overnight and p.get("entry_at") and \
                    now >= datetime.fromisoformat(p["entry_at"]) + timedelta(minutes=int(d["hold_minutes"])):
                why = f"held {d['hold_minutes']} minutes"
            elif evaluator is not None and evaluator.exit_now(sym):
                why = "sell rule"
            if not why:
                continue
            if q.min_price and q.last <= q.min_price:
                r.alert(f"stuck-{sym}", "red", f"Trying to sell {sym}: at limit-down.",
                        "No one is buying at the day's lowest price. The robot keeps trying until 14:12.")
            from .robot import round_price

            px = max(q.min_price or 0, round_price(q.last * (0.99 if must_close or "stop" in why else 0.995)))
            r._send("sell", sym, p["qty"], px, why, same_day=True)
            day["filling"] = False  # selling has begun: this group is closed
        if selling_all:
            # 23 Dec: "everything" means everything: also stocks from earlier days or from a previous
            # (non day-trading) system, not only today's day trades. The normal sell path handles them
            # (including shares not settled yet); today's day trades already have their sell orders.
            if r.st.d.get("plan") and r.st["plan"].get("sells") is not None:
                r._do_sells()
            if not r.st["positions"] and not any(o["side"] == "buy" for o in r._open_records()):
                if r.st["status"]["state"] in ("selling_then_stop", "selling_then_switch"):
                    r._finish_selling()
            return
        # 3. Buys, on each new candle, inside the buy window
        if not (_hm(d["first_entry"]) <= hm <= _hm(d["last_entry"])):
            if hm > _hm(d["last_entry"]):
                self._cancel_buys("no new buys after " + d["last_entry"])
            day["last_bar"] = bar_now
            return
        if r.st["status"]["pause"] is not None or r.st["status"]["state"] != "running":
            return
        if day["watch"] is None:
            self._setup(day, now)
            if day["watch"] is None:
                return
        busy = held or any(o.get("intraday") for o in r._open_records())
        if d.get("batch") and busy and not day.get("filling"):
            return  # wait until the whole group is sold
        if d.get("batch") and not busy:
            day["filling"] = True  # a new group: keep buying until it's complete, even across a lost connection
        if not new_bar and not d.get("batch"):
            return
        day["last_bar"] = bar_now
        if day["buys"] >= int(d["max_trades_per_day"]):
            self._say_once(day, "maxtrades", f"Day trading: reached {d['max_trades_per_day']} buys today. No more buys.")
            return
        slots = int(self.s["sizing"]["max_positions"]) - len(held) - len(
            {o["symbol"] for o in r._open_records() if o["side"] == "buy"})
        if slots <= 0:
            day["filling"] = False  # group complete
            return
        cands = [x for x in day["watch"] if x not in held and x not in day["traded"]
                 and not self._open(x, "buy") and not self._open(x, "sell")]
        if not cands:
            return
        for sym in cands:  # in rank order; candles are read only until the free places are filled
            if slots <= 0 or day["buys"] >= int(d["max_trades_per_day"]):
                break
            if not self._evaluate([sym], now).entry_now(sym):
                continue
            self._no_money = False
            bought = self._buy(sym, now)
            if self._no_money:
                break  # out of money for now: don't try (and log) every other stock
            if bought:
                day["buys"] += 1
                day["traded"].append(sym)
                slots -= 1

    def _evaluate(self, syms: list[str], now: datetime) -> BarEvaluator:
        bars = {}
        for sym in syms:
            try:
                bars[sym] = self._completed(self.r.b.today_bars(sym, int(self.d["bar_minutes"])), now)
            except BrokerError as exc:
                if exc.kind in ("unreachable", "other"):
                    raise
        daily = getattr(self, "_daily", None) if getattr(self, "_daily_for", None) == str(now.date()) else None
        if (daily is None or any(x not in daily for x in syms)) and self.r.history is not None:
            more = self.r.history.load_all([x for x in syms if daily is None or x not in daily])
            more = {k: v[v.index.date < now.date()] for k, v in more.items()}
            daily = {**(daily or {}), **more}
            self._daily, self._daily_for = daily, str(now.date())
        return BarEvaluator(self.s, bars, daily or {})

    def _buy(self, sym: str, now: datetime) -> bool:
        from .robot import round_price

        r, s = self.r, self.s
        if getattr(r, "buys_blocked", None):  # e.g. the subscription ended: no new buys, selling goes on
            return False
        q = r.b.quote(sym)
        if q.max_price and q.last >= q.max_price:
            r.log(f"Skipped {sym}: at limit-up.")
            return False
        px = round_price(q.last * (1 + float(self.d["buy_limit_pct"]) / 100))
        if q.max_price:
            px = min(px, q.max_price)
        limit = r.st["settings"]["limit_egp"]
        cash = r.b.cash()
        reserved = sum(o["qty"] * o["price"] * (1 + r.cost) for o in r._open_records() if o["side"] == "buy")
        free_cash = max(0.0, cash - r._cash_held_back())
        invested = r._robot_value({})
        room = limit - invested - reserved
        per = min(limit * s["sizing"]["pct_per_position"] / 100, room)
        spend = min(per, free_cash / (1 + r.cost))
        if spend < s["sizing"]["min_trade_egp"]:
            r.log(f"Skipped {sym}: not enough cash or room under your limit.")
            self._no_money = True
            return False
        qty = math.floor(spend / px)
        if qty <= 0:
            return False
        r._send("buy", sym, qty, px, "day-trading buy rule", intraday=True)
        return True

    def _tidy_orders(self, now: datetime, urgent: bool) -> None:
        r = self.r
        wait_buy = timedelta(minutes=2 * int(self.d["bar_minutes"]))
        for o in r._open_records():
            if not o.get("order_id") or not o.get("intraday") or o.get("cancel_sent"):
                continue
            sent = datetime.fromisoformat(o["sent_at"]) if o.get("sent_at") else None
            if sent is None:
                continue
            age = now - sent
            if o["side"] == "buy" and age >= wait_buy:
                self._cancel(o, "didn't fill in two candles; not chasing the price")
            elif o["side"] == "sell" and urgent and age >= timedelta(minutes=URGENT_REPRICE_MIN) \
                    and o.get("reprices", 0) < 5:
                o["reprices"] = o.get("reprices", 0) + 1
                self._cancel(o, "re-pricing to sell before the close")

    def _cancel(self, o: dict, why: str) -> None:
        try:
            self.r.b.cancel(o["order_id"])
        except BrokerError as exc:
            if exc.kind in ("unreachable", "other"):
                raise
            return
        o["cancel_sent"] = True  # stays open until _sync sees the broker confirm, and counts any fills
        self.r.log(f"Cancelled {o['side']} {o['symbol']}: {why}.")

    def _cancel_buys(self, why: str) -> None:
        for o in self.r._open_records():
            if o["side"] == "buy" and o.get("intraday") and o.get("order_id") and not o.get("cancel_sent"):
                self._cancel(o, why)

    def _restore(self, today: str) -> None:
        """Day-trades bought today that the robot lost track of (older versions dropped shares the
        broker's account list didn't show yet): take them back from today's filled orders, if the
        account still has them, so they're sold today."""
        r = self.r
        if self.st.d.get("_restored") == today:
            return
        self.st.d["_restored"] = today
        orders = [o for o in r.st["orders"].values() if o.get("date") == today and o.get("intraday")]
        sold = {o["symbol"] for o in orders if o["side"] == "sell" and o.get("filled")}
        lost = [o for o in orders if o["side"] == "buy" and o.get("filled") and o["symbol"] not in sold
                and o["symbol"] not in r.st["positions"]]
        if not lost:
            return
        try:
            hold = r.b.holdings()
        except BrokerError:
            self.st.d["_restored"] = None
            return
        for o in lost:
            real = hold.get(o["symbol"])
            if not real or real.sellable <= 0:
                continue  # gone, or already sold by hand (sold shares can still show as unsettled)
            qty = min(o["filled"], real.qty, real.sellable)
            r.st["positions"][o["symbol"]] = {"qty": qty, "entry_price": o["price"], "entry_date": today,
                                               "intraday": True, "entry_at": o.get("sent_at")}
            r.log(f"Took back {qty} {o['symbol']} bought today; it will be sold today.")

    def _carry_over(self, today: str) -> None:
        """A day-trade that couldn't be sold yesterday: sell it now with a normal sell."""
        from .robot import round_price

        r = self.r
        self._choose_kept(today)
        for sym, p in list(r.st["positions"].items()):
            if not p.get("intraday") or p.get("entry_date") == today or self._open(sym, "sell"):
                continue
            if p.get("kept_on") == today:
                continue  # kept today by the system's rule; sold at the next session
            try:
                real = r.b.holdings().get(sym)
            except BrokerError:
                return
            if not real:
                continue
            q = r.b.quote(sym)
            px = max(q.min_price or 0, round_price(q.last * 0.99))
            if real.sellable >= p["qty"]:
                r._send("sell", sym, p["qty"], px, "day trade left from a previous day")
            else:  # bought at the last session, not settled yet (T+2): sell it with a T+1 sell
                r._send("sell", sym, p["qty"], px, "bought at the last session: next-day (T+1) sell", settlement="t1")

    def _choose_kept(self, today: str) -> None:
        """Once a day: of the stocks bought on earlier days, keep the best N by the system's measure."""
        ck = self.d.get("carry_keep")
        if not ck or self.st.d.get("_kept_chosen") == today:
            return
        r = self.r
        old = {s: p for s, p in r.st["positions"].items()
               if p.get("intraday") and p.get("entry_date") != today and not p.get("kept_on")}
        self.st.d["_kept_chosen"] = today
        if not old or r.history is None:
            return
        from .indicators import compute

        scores = {}
        data = r.history.load_all(list(old))
        for sym in old:
            df = data.get(sym)
            df = df[df.index.date < datetime.fromisoformat(today).date()] if df is not None and len(df) else None
            if df is not None and len(df):
                v = compute(df, ck["by"], ck["days"]).iloc[-1]
                scores[sym] = float(v) if v == v else 0.0
            else:
                scores[sym] = 0.0
        keep = sorted(old, key=lambda s: scores[s], reverse=True)[: ck["n"]]
        for sym in keep:
            old[sym]["kept_on"] = today
        word = {"avg_volume": "average volume", "avg_value": "average traded value", "return_pct": "% change"}[ck["by"]]
        rest = [s for s in old if s not in keep]
        r.log(f"Keeping {', '.join(keep) or 'nothing'} (highest {word} over {ck['days']} days) until the next session"
              + (f"; selling {', '.join(rest)}." if rest else "."))

    def _end_of_day(self, day: dict, held: dict) -> None:
        self._cancel_buys("market closing")
        for sym in held:
            self.r.alert(f"stuck-{sym}", "red", f"Day trade {sym} wasn't sold today.",
                         "The robot sells it at the next session with a normal sell.")
            if f"left-{sym}" not in day["said"]:
                day["said"].append(f"left-{sym}")
                self.r.log(f"Couldn't sell {sym} before the close. Will sell it at the next session.", "red")
