"""The live robot. Follows the system with the 34 safety rules from the rulebook.

Two rules sit above everything:
1. The broker is the truth: before acting, the robot syncs with the real
   stocks, cash and orders in the account.
2. Selling comes before buying: when in doubt it stops buying and keeps trying to sell.

Daily rhythm (Cairo time, Sunday to Thursday):
- Before 10:00 or after 15:00: price history is topped up (yesterday's candle).
- From 10:15: the day's plan is made from yesterday's close (same timing as the backtest).
- 10:30 to 14:15: orders are placed and followed every few minutes.
- From 14:20: open buy orders are cancelled; misses are noted for one retry tomorrow.
"""

from __future__ import annotations

import json
import math
import re
import os
import time
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .backtest import STAMP_PCT
from .fees import FEE_PCT, MIN_FEE_EGP, fee
from .broker import Broker, BrokerError
from .strategy import Evaluator
from .system import is_intraday

CAIRO = ZoneInfo("Africa/Cairo")
KEY_LIFE_DAYS = 7
ORDER_GAP_SECONDS = 16  # the broker allows 4 new orders a minute
PLAN_AT = (10, 15)
TRADE_FROM, TRADE_UNTIL, CLOSE_AT = (10, 30), (14, 15), (14, 20)


def now_cairo() -> datetime:
    return datetime.now(CAIRO)


def is_trading_day(d: date) -> bool:
    return d.weekday() in (6, 0, 1, 2, 3)  # Sun..Thu (holidays come from the broker)


def round_price(p: float, places: int | None = None) -> float:
    """Round down to a price the EGX accepts: steps of 0.001 below EGP 2, 0.01 from EGP 2 up."""
    if places is None:
        places = 3 if p < 2 else 2
    return math.floor(p * 10**places + 1e-9) / 10**places


def fmt_price(p: float) -> str:
    return f"{p:,.3f}" if p < 2 else f"{p:,.2f}"


class State:
    """Everything the robot remembers, saved to one file after each change."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.d = {
            "settings": {"limit_egp": 0.0, "system": None, "key_created": None, "running": False,
                         "commission_pct": FEE_PCT, "min_fee_egp": MIN_FEE_EGP,
                         "limit_follows_results": True},  # each sale's real profit/loss (after fees) moves the limit
            "positions": {},  # symbol -> {qty, entry_price, entry_date}
            "orders": {},  # our id -> order record
            "plan": None,
            "carry_buys": [],
            "status": {"state": "stopped", "pause": None, "fails": 0, "last_check": None,
                       "market": None, "offline_since": None},
            "alerts": {},
            "log": [],
            "trades_out": [],  # fills not yet sent to the admin dashboard
        }
        if self.path.exists():
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            if saved.get("settings", {}).get("commission_pct") == 0.15:  # the old guess; the contract says 0.365%
                saved["settings"]["commission_pct"] = FEE_PCT
            # Files from older versions may miss newer settings: keep the defaults for those,
            # so an update never breaks the robot's memory.
            for k, v in saved.items():
                if isinstance(self.d.get(k), dict) and isinstance(v, dict) and k in ("settings", "status"):
                    self.d[k] = {**self.d[k], **v}
                else:
                    self.d[k] = v

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.d, indent=1, default=str), encoding="utf-8")
        os.replace(tmp, self.path)

    def __getitem__(self, k):
        return self.d[k]

    def __setitem__(self, k, v):
        self.d[k] = v


class Robot:
    def __init__(self, state: State, broker: Broker | None, history=None, clock=now_cairo,
                 sleep=time.sleep):
        # Set by the program when buying isn't allowed (e.g. "subscription" ended). Selling always continues.
        self.buys_blocked: str | None = None
        self.st = state
        self.b = broker
        self.history = history
        self.clock = clock
        self.sleep = sleep
        self._last_order_at = 0.0
        from .daytrade import DayTrader

        self.day = DayTrader(self)

    # ------------------------------------------------------------ messages
    def log(self, text: str, kind: str = "info") -> None:
        self.st["log"].insert(0, {"at": self.clock().isoformat(timespec="minutes"), "text": text,
                                  "kind": kind})
        del self.st["log"][500:]

    def alert(self, key: str, level: str, title: str, text: str = "", action: str | None = None) -> None:
        self.st["alerts"][key] = {"level": level, "title": title, "text": text, "action": action}

    def clear(self, key: str) -> None:
        self.st["alerts"].pop(key, None)

    @property
    def system(self) -> dict:
        return self.st["settings"]["system"]

    @property
    def cost(self) -> float:
        """Fees as a fraction, for sizing (the minimum per order is added in fee())."""
        return (self.st["settings"]["commission_pct"] + STAMP_PCT) / 100

    def fee(self, value: float) -> float:
        s = self.st["settings"]
        return fee(value, s["commission_pct"] + STAMP_PCT, s.get("min_fee_egp", MIN_FEE_EGP))

    # ------------------------------------------------------------ user actions
    def start(self) -> None:
        self.st["settings"]["running"] = True
        self.st["status"].update(state="running", pause=None, fails=0)
        self.log("Robot started.")
        self.st.save()

    def stop(self, sell_everything: bool) -> None:
        """Stop button: cancel open orders, then keep or sell the stocks."""
        for o in self._open_records():
            if o.get("order_id"):
                try:
                    self.b.cancel(o["order_id"])
                except BrokerError:
                    pass
            o["status"] = "cancelled"
        if sell_everything:
            self.st.d["plan"] = self._new_plan(self.clock().date())
            self.st["plan"]["sells"] = [{"symbol": s, "reason": "you stopped the robot"}
                                         for s in self.st["positions"]]
            self.st["status"]["state"] = "selling_then_stop"
            self.log("Stopping: selling everything first.")
        else:
            self.st["settings"]["running"] = False
            self.st["status"]["state"] = "stopped"
            self.log("Robot stopped. Your stocks stay in your account.")
        self.st.save()

    def change_system(self, system: dict, keep_holdings: bool) -> None:
        if not keep_holdings and self.st["positions"]:
            self.stop(sell_everything=True)
            self.st["status"]["state"] = "selling_then_switch"
        self.st["settings"]["system"] = system
        self.st.d["plan"] = None if keep_holdings else self.st["plan"]
        self.log(f"System changed to {system['name']}.")
        self.st.save()

    def set_limit(self, amount: float) -> None:
        old = self.st["settings"]["limit_egp"]
        self.st["settings"]["limit_egp"] = float(amount)
        self.log(f"Money limit changed from EGP {old:,.0f} to EGP {amount:,.0f}.")
        self.st.save()

    def set_key(self, created: date) -> None:
        self.st["settings"]["key_created"] = str(created)
        self.clear("key")
        if self.st["status"]["pause"] == "key":
            self.st["status"].update(pause=None, state="running" if self.st["settings"]["running"] else "stopped")
        self.st.save()

    # ------------------------------------------------------------ main loop
    def tick(self) -> None:
        """Run one check. The program calls this every few minutes."""
        st, now = self.st, self.clock()
        prev = st["status"].get("last_check")
        st["status"]["last_check"] = now.isoformat(timespec="minutes")
        if prev and st["settings"]["running"] and is_trading_day(now.date()):
            gap_from = max(datetime.fromisoformat(prev), now.replace(hour=10, minute=0, second=0, microsecond=0))
            if (now - gap_from) > timedelta(minutes=30) and (now.hour, now.minute) <= (14, 30):
                self.log(f"Robot was offline {gap_from:%H:%M}–{now:%H:%M}. Checking your positions now.", "amber")
        self._key_reminder(now.date())
        if not st["settings"]["running"] or st["settings"]["system"] is None:
            st.save()
            return
        demo = getattr(self.b, "demo", False)  # demo broker: trades at any hour, for trying things out
        if not demo and (not is_trading_day(now.date()) or (now.hour, now.minute) < (10, 0)
                         or (now.hour, now.minute) >= (14, 30)):
            st["status"]["market"] = "closed"
            if (now.hour, now.minute) < (10, 0):
                self.clear("market")  # a new day: yesterday's "market closed" note no longer applies
            st.save()
            return
        try:
            if not self.b.market_open():
                # 17 Dec: one odd answer during a broker problem showed "Market closed today" for a moment.
                # Believe "closed" in market hours only when two checks in a row say so.
                self._closed_reads = getattr(self, "_closed_reads", 0) + 1
                if self._closed_reads >= 2:
                    st["status"]["market"] = "closed"
                    late = (now.hour, now.minute) >= (14, 0)  # closing session: the market did open today
                    self.alert("market", "info", "Trading has ended for today." if late else "Market closed today.")
                st.save()
                return
            self._closed_reads = 0
            st["status"]["market"] = "open"
            self.clear("market")
            self._sync()
            self._connected_ok()
            if is_intraday(self.system):
                self.day.tick(now)
                st.save()
                return
            hm = (11, 0) if demo else (now.hour, now.minute)
            plan = st["plan"]
            if (plan is None or plan["date"] != str(now.date())) and hm >= PLAN_AT:
                self._make_plan(now.date())
            if TRADE_FROM <= hm < TRADE_UNTIL and st["plan"]:
                self._do_sells()
                if st["status"]["pause"] is None and st["status"]["state"] == "running" and not self.buys_blocked:
                    self._do_buys()
            if hm >= CLOSE_AT and st["plan"] and not st["plan"].get("closed"):
                self._end_of_day()
        except BrokerError as exc:
            self._handle_error(exc)
        st.save()

    # ------------------------------------------------------------ problems
    def _handle_error(self, exc: BrokerError) -> None:
        s = self.st["status"]
        if exc.kind == "key":
            s["pause"] = "key"
            s["state"] = "paused"
            self.alert("key", "red", "Your API key stopped working.",
                       "Make a new key on younit.io and paste it here. Nothing trades until then.", "update_key")
            self.log("Paused: the API key stopped working.", "red")
        elif exc.kind in ("unreachable", "other", "device"):
            if exc.kind == "device":
                self.alert("device", "red", "Windows needs to confirm this PC for trading.",
                           f"EFG registers your PC's security chip before the first real order. If Windows shows a "
                           f"security prompt, click Yes. Details: {str(exc)[:160]}", "health")
            if exc.kind == "device" and "already has a device" in str(exc).lower():
                self.alert("device", "red", "Your account is registered on another PC.",
                           "EFG allows orders from one PC per account. On the EFG Hermes ONE website: Account → "
                           "Trading → Younit API Key → enrolled devices, revoke the old PC. The next order "
                           "registers this one.", "health")
            s["fails"] += 1
            text = "No new buys until it's back. It keeps trying to sell."
            msg = str(exc)
            if "gateway" in msg.lower() or "support id" in msg.lower() or "request rejected" in msg.lower():
                # 17 Dec: the broker allows one login per account. Logging in on the broker's app or website
                # ends Mo Green's login and every request is refused until Mo Green logs in again.
                sid = re.search(r"support id[^0-9]*([0-9]{6,})", msg, re.I)
                self.st["status"]["needs_login"] = True
                self._note_requests(msg)
                text = ("Your broker stopped accepting Mo Green's login. This usually means the same account "
                        "logged in on another device (your broker's app or website): only one login can be "
                        "active at a time. Close the broker's app or website; Mo Green logs in again by itself"
                        + (f" (support ID {sid.group(1)})" if sid else "") + ".")
            if s["fails"] >= 2:
                last = self.clock().strftime("%H:%M")
                if s["pause"] != "unreachable":
                    s["pause"] = "unreachable"
                    s["state"] = "paused"
                    s["offline_since"] = self.clock().isoformat(timespec="minutes")
                    self.log("Paused: couldn't reach your broker.", "red")
                self.alert("unreachable", "red", "Robot paused: can't reach your broker.",
                           f"{text} Last try {last}; it tries again every 5 minutes.", "reconnect")
        else:
            self.log(f"Broker said: {exc}", "amber")

    def _connected_ok(self) -> None:
        s = self.st["status"]
        s.pop("needs_login", None)
        if s["pause"] == "unreachable":
            self.log(f"Back online (offline since {s['offline_since']}). Checked your positions.")
            self.clear("unreachable")
            s.update(pause=None, state="running", offline_since=None)
        s["fails"] = 0

    def _key_reminder(self, today: date) -> None:
        kc = self.st["settings"].get("key_created")
        if not kc:
            return
        age = (today - date.fromisoformat(kc)).days
        left = KEY_LIFE_DAYS - age
        if left <= 0:
            self.alert("key", "red", "Your API key has expired.",
                       "Make a new key on younit.io and paste it here.", "update_key")
        elif left <= 2:
            self.alert("key", "amber", f"Your API key expires in {left} day{'s' if left > 1 else ''}.",
                       "Renew it now so the robot doesn't stop. It takes 1 minute.", "update_key")
        else:
            self.clear("key")

    # ------------------------------------------------------------ sync with broker
    def _open_records(self) -> list[dict]:
        return [o for o in self.st["orders"].values() if o["status"] in ("open", "partial", "unknown", "sending")]

    def _sync(self) -> None:
        """The broker is the truth. Update orders, then our share counts."""
        open_now = {o.order_id: o for o in self.b.open_orders()}
        recs = self._open_records()
        if any(not r.get("order_id") for r in recs):
            hold = self.b.holdings()
        for rec in recs:
            if not rec.get("order_id"):
                self._resolve_unknown(rec, hold, open_now)
                continue
            info = self.b.order(rec["order_id"])
            self._note_stuck(rec, info)
            if info.status == "unknown" and rec["order_id"] not in open_now:
                # Closed, but the broker's lists don't show it (yet). After two checks, judge by the shares.
                rec["unseen"] = rec.get("unseen", 0) + 1
                if rec["unseen"] >= 2:
                    self._close_by_holdings(rec, self.b.holdings())
                continue
            if getattr(info, "amount", None):
                rec["amount"] = info.amount
            new_fill = max(0, info.filled - rec.get("filled", 0))
            if new_fill:
                self._apply_fill(rec, new_fill, info.price or rec["price"])
            if info.status == "filled" and rec.get("filled", 0) < rec["qty"]:
                self._apply_fill(rec, rec["qty"] - rec.get("filled", 0), info.price or rec["price"])
            rec["status"] = info.status if info.status != "unknown" else rec["status"]
            if info.status == "rejected":
                self.log(f"{rec['side'].title()} {rec['symbol']} rejected by the broker.", "amber")
        # Our share counts can't be more than what's really in the account.
        hold = self.b.holdings()
        today = str(self.clock().date())
        for key in [k for k in self.st["alerts"] if k.startswith("extra-")]:
            p = self.st["positions"].get(key[6:])
            if p is None or p.get("intraday"):
                self.clear(key)  # nothing of ours to compare with any more
        for sym, p in list(self.st["positions"].items()):
            real = hold.get(sym)
            real_qty = real.qty if real else 0
            if p.get("entry_date") == today and real_qty < p["qty"]:
                # Bought today: the broker's account list can lag behind the fill. Our own fill records
                # are the truth until the next day; never "forget" shares bought minutes ago.
                self._note_missing(sym, p, real_qty)
                continue
            if real and real.suspended:
                self.alert(f"susp-{sym}", "red", f"{sym} is suspended.",
                           "The robot can't sell it until trading resumes, and won't buy more.")
            if real_qty < p["qty"]:
                if real_qty == 0:
                    del self.st["positions"][sym]
                    self.log(f"{sym} sold by you (no longer in your account).")
                else:
                    p["qty"] = real_qty
                    self.log(f"{sym}: you have fewer shares than the robot bought. Now managing {real_qty}.")
            elif real_qty > p["qty"] and not p.get("intraday"):  # day-trades: bought+sold today both show unsettled
                key = f"extra-{sym}"
                if key not in self.st["alerts"]:
                    self.alert(key, "info", f"More {sym} shares than the robot bought.",
                               "The robot only manages its own shares. The extra ones are yours.")

    def _cash_held_back(self) -> float:
        """Money for our buy orders that the broker's cash figure doesn't already leave out.
        16 Dec: EFG's buying power already subtracts orders it has accepted; subtracting them again
        left "not enough cash" for the 4th stock of a group."""
        net = getattr(self.b, "cash_net_of_orders", False)
        return sum(o["qty"] * o["price"] * (1 + self.cost) for o in self._open_records()
                   if o["side"] == "buy" and not (net and o.get("order_id")))

    def _note_stuck(self, rec: dict, info) -> None:
        """An order still open 3+ minutes after it was sent: write what the broker says, once."""
        if info.status not in ("open", "partial") or rec.get("stuck_noted") or not rec.get("sent_at"):
            return
        try:
            from datetime import datetime as _dt

            if (self.clock() - _dt.fromisoformat(rec["sent_at"])).total_seconds() < 180:
                return
            rec["stuck_noted"] = True
            from .app import app_dir

            raw = self.b.raw_order(rec["order_id"]) if hasattr(self.b, "raw_order") else {}
            with open(app_dir() / "errors.log", "a", encoding="utf-8") as f:
                f.write(f"--- {self.clock().isoformat(timespec='seconds')} order {rec['order_id']} {rec['side']} "
                        f"{rec['qty']} {rec['symbol']} still open after 3 min. Broker says: {raw}\n")
        except Exception:  # noqa: BLE001
            pass

    def _note_requests(self, msg: str) -> None:
        """When the broker refuses Mo Green, write how many requests it sent in the last minute."""
        try:
            from .app import app_dir

            counts = self.b.recent_calls(60) if hasattr(self.b, "recent_calls") else {}
            with open(app_dir() / "errors.log", "a", encoding="utf-8") as f:
                f.write(f"--- {self.clock().isoformat(timespec='seconds')} broker refused: {msg[:200]}\n"
                        f"requests in the last minute: {sum(counts.values())} {counts}\n")
        except Exception:  # noqa: BLE001  logging must never stop the robot
            pass

    def _note_missing(self, sym: str, p: dict, real_qty: int) -> None:
        """Write once what the broker's account list said, so a mismatch can be understood later."""
        key = f"{self.clock().date()}-{sym}"
        seen = self.st.d.setdefault("_missing_noted", [])
        if key in seen:
            return
        seen.append(key)
        del seen[:-50]
        try:
            from .app import app_dir

            raw = getattr(self.b, "last_positions_raw", None) or []
            rows = [getattr(x, "model_dump", lambda: str(x))() for x in raw]
            with open(app_dir() / "errors.log", "a", encoding="utf-8") as f:
                f.write(f"--- {self.clock().isoformat(timespec='seconds')} {sym}: robot holds {p['qty']} "
                        f"(bought today), account list shows {real_qty}. Account list: {rows}\n")
        except Exception:  # noqa: BLE001
            pass

    def _resolve_unknown(self, rec: dict, hold, open_now) -> None:
        """Order sent but we never got its id (connection dropped). Never resend blindly."""
        match = [o for o in open_now.values() if o.symbol == rec["symbol"] and o.side == rec["side"]
                 and o.qty == rec["qty"]]
        if match:
            rec.update(order_id=match[0].order_id, status=match[0].status)
            self.log(f"Checked with the broker: your {rec['side']} order for {rec['symbol']} did go through.")
            return
        # 16 Dec: the account list shows today's buys minutes late, so look the order up in the broker's
        # order lists first (it may have been executed at once, with no open order left to find).
        found = self.b.find_order(rec["symbol"], rec["side"], rec["qty"]) if hasattr(self.b, "find_order") else None
        if found is not None and found.order_id not in {r.get("order_id") for r in self.st["orders"].values()}:
            rec.update(order_id=found.order_id, status=found.status if found.status != "unknown" else "open")
            if found.status == "filled":
                rec["status"] = "open"  # _sync counts the fill from the broker at the next check
            self.log(f"Checked with the broker: your {rec['side']} order for {rec['symbol']} did go through.")
            return
        before = rec.get("qty_before", 0)
        real = hold.get(rec["symbol"])
        real_qty = real.qty if real else 0
        if rec["side"] == "buy" and real_qty >= before + rec["qty"]:
            self._apply_fill(rec, rec["qty"], rec["price"])
            rec["status"] = "filled"
            self.log(f"Checked with the broker: bought {rec['qty']} {rec['symbol']}.")
        elif rec["side"] == "sell" and real_qty <= before - rec["qty"]:
            self._apply_fill(rec, rec["qty"], rec["price"])
            rec["status"] = "filled"
        else:
            rec["status"] = "failed"  # safe to try again
            self.log(f"Checked with the broker: the {rec['side']} order for {rec['symbol']} didn't go through.")
            if rec["side"] == "buy":  # let today's plan try this buy again (at most 3 tries)
                for b in (self.st["plan"] or {}).get("buys", []):
                    if b["symbol"] == rec["symbol"] and b.get("tries", 1) < 3:
                        b["tries"] = b.get("tries", 1) + 1
                        b["done"] = False

    def _close_by_holdings(self, rec: dict, hold) -> None:
        """An order the broker no longer lists: count what the share change shows, then close it."""
        before = rec.get("qty_before", 0)
        real = hold.get(rec["symbol"])
        real_qty = real.qty if real else 0
        done = real_qty - before if rec["side"] == "buy" else before - real_qty
        done = max(0, min(rec["qty"], done)) - rec.get("filled", 0)
        if done > 0:
            self._apply_fill(rec, done, rec["price"])
        rec["status"] = "filled" if rec.get("filled", 0) >= rec["qty"] else "expired"
        self.log(f"Checked with the broker: the {rec['side']} order for {rec['symbol']} is closed "
                 f"({rec.get('filled', 0)} of {rec['qty']} done).")

    def _apply_fill(self, rec: dict, qty: int, price: float) -> None:
        rec["filled"] = rec.get("filled", 0) + qty
        out = self.st.d.setdefault("trades_out", [])
        out.append({"uid": f"{rec['id']}-{rec['filled']}", "at": self.clock().isoformat(timespec="seconds"),
                    "symbol": rec["symbol"], "side": rec["side"], "qty": qty, "price": round(float(price), 3),
                    "reason": str(rec.get("reason") or "")[:120]})
        del out[:-500]
        sym, pos = rec["symbol"], self.st["positions"]
        if rec["side"] == "buy":
            p = pos.get(sym, {"qty": 0, "entry_price": price, "entry_date": str(self.clock().date())})
            if rec.get("intraday"):
                p["intraday"] = True
                p.setdefault("entry_at", rec.get("sent_at") or self.clock().isoformat(timespec="seconds"))
            total = p["qty"] + qty
            p["entry_price"] = (p["entry_price"] * p["qty"] + price * qty) / total
            # what these shares really cost, fees included: the broker's own figure when it gave one
            paid = rec.get("amount") if rec.get("amount") and qty == rec["qty"] else qty * price + self.fee(qty * price)
            p["cost"] = round(p.get("cost", p["entry_price"] * p["qty"]) + paid, 2) if p["qty"] else round(paid, 2)
            p["qty"] = total
            pos[sym] = p
            self.log(f"Bought {qty} {sym} at EGP {fmt_price(price)}. Your rule: {rec.get('reason', 'buy signal')}.", "green")
        else:
            p = pos.get(sym)
            if p:
                got = rec.get("amount") if rec.get("amount") and qty == rec["qty"] else qty * price - self.fee(qty * price)
                basis = p.get("cost", p["qty"] * p["entry_price"] + self.fee(p["qty"] * p["entry_price"]))
                share = basis * qty / p["qty"] if p["qty"] else basis
                pnl = got - share
                if out and out[-1]["symbol"] == sym and out[-1]["side"] == "sell":
                    out[-1]["pnl"] = round(pnl, 2)  # for the Telegram message: what this sale made or lost
                if "cost" in p:
                    p["cost"] = round(basis - share, 2)
                rz = self.st.d.setdefault("realized", {"date": None, "today": 0.0, "total": 0.0})
                today = str(self.clock().date())
                if rz.get("date") != today:
                    rz.update(date=today, today=0.0)
                rz["today"] = round(rz["today"] + pnl, 2)
                rz["total"] = round(rz.get("total", 0.0) + pnl, 2)
                if self.st["settings"].get("limit_follows_results", True) and abs(pnl) >= 0.01:
                    # Profit is added to the money limit and losses taken off it, as real cash after fees.
                    old_limit = self.st["settings"]["limit_egp"]
                    self.st["settings"]["limit_egp"] = round(max(0.0, old_limit + pnl), 2)
                p["qty"] -= qty
                if p["qty"] <= 0:
                    del pos[sym]
                sign = "+" if pnl >= 0 else "−"
                self.log(f"Sold {qty} {sym} at EGP {fmt_price(price)}, {sign}EGP {abs(pnl):,.0f}. "
                         f"Your rule: {rec.get('reason', 'sell signal')}.", "green" if pnl >= 0 else "red")
                if self.st["settings"].get("limit_follows_results", True) and abs(pnl) >= 0.01:
                    self.log(f"Money limit is now EGP {self.st['settings']['limit_egp']:,.0f} "
                             f"({'profit added' if pnl >= 0 else 'loss taken off'}).")
            self.clear(f"stuck-{sym}")

    # ------------------------------------------------------------ the day's plan
    def _new_plan(self, d: date) -> dict:
        return {"date": str(d), "sells": [], "buys": [], "closed": False}

    def _make_plan(self, today: date) -> None:
        s = self.system
        old = self.st["plan"] or {}
        plan = self._new_plan(today)
        # Sells that didn't finish yesterday carry over first.
        done = {o["symbol"] for o in self.st["orders"].values() if o["side"] == "sell" and o["status"] == "filled"}
        for x in old.get("sells", []):
            if x["symbol"] in self.st["positions"] and x["symbol"] not in done:
                plan["sells"].append(x)
        if self.history is None:
            self.st.d["plan"] = plan
            return
        if getattr(self.history, "fresh_on", str(today)) != str(today):
            plan["date"] = "waiting_for_prices"  # sells from yesterday still go ahead
            self.st.d["plan"] = plan
            return
        syms = sorted(set(self.history.universe()) | set(self.st["positions"]))
        data = self.history.load_all(syms)
        market = None
        if s.get("market_filter"):
            mdf = self.history.load(s["market_filter"]["symbol"])
            market = mdf if len(mdf) else None
        data = {k: v[v.index.date < today] for k, v in data.items()}
        if market is not None:
            market = market[market.index.date < today]
        last_days = [df.index[-1] for df in data.values() if len(df)]
        if not last_days:
            self.log("No price history yet. Waiting for the download.", "amber")
            return
        day = max(last_days)
        if (today - day.date()).days > 5:
            self.log("Price history is out of date. Waiting for the update before trading.", "amber")
            return
        ev = Evaluator(s, data, market)
        held = set(self.st["positions"])
        sig = ev.signals_on(day, held)
        planned = {x["symbol"] for x in plan["sells"]}

        def add_sell(sym, reason):
            if sym not in planned:
                plan["sells"].append({"symbol": sym, "reason": reason})
                planned.add(sym)

        if s.get("market_filter") and not sig["market_ok"]:
            for sym in held:
                add_sell(sym, "market is in a downtrend")
            self.alert("downtrend", "info", "Waiting: market is in a downtrend.",
                       "Your system keeps cash until the market turns up.")
        else:
            self.clear("downtrend")
        for sym in sig["sell"]:
            add_sell(sym, "sell rule")
        for sym, p in self.st["positions"].items():
            df = data.get(sym)
            if df is None or day not in df.index:
                continue
            c = float(df.at[day, "close"])
            if s.get("stop_loss_pct") and c <= p["entry_price"] * (1 - s["stop_loss_pct"] / 100):
                add_sell(sym, f"stop loss ({s['stop_loss_pct']:g}%)")
            if s.get("take_profit_pct") and c >= p["entry_price"] * (1 + s["take_profit_pct"] / 100):
                add_sell(sym, f"take profit ({s['take_profit_pct']:g}%)")
            if s.get("max_hold_days"):
                held_days = len(df[df.index >= str(p["entry_date"])])
                if held_days >= s["max_hold_days"]:
                    add_sell(sym, f"held {s['max_hold_days']} days")
        # Buys: yesterday's misses get one retry, then today's signals by strength.
        slots = s["sizing"]["max_positions"] - len(held) + len(planned & held)
        buys = []
        for c in self.st["carry_buys"]:
            if slots > 0 and c["symbol"] not in held:
                buys.append({**c, "retry": True})
                slots -= 1
        self.st["carry_buys"] = []
        no_slot = []
        for sym in sig["buy"]:
            if any(b["symbol"] == sym for b in buys):
                continue
            if slots <= 0:
                no_slot.append(sym)
                continue
            close = float(data[sym].at[day, "close"])
            buys.append({"symbol": sym, "signal_close": close, "retry": False})
            slots -= 1
        if no_slot:
            shown = ", ".join(no_slot[:8]) + (f" and {len(no_slot) - 8} more" if len(no_slot) > 8 else "")
            self.log(f"Also matched your rules, but all {s['sizing']['max_positions']} slots are taken: {shown}.")
        plan["buys"] = buys
        self.st.d["plan"] = plan
        if plan["sells"] or plan["buys"]:
            self.log(f"Today's plan: sell {len(plan['sells'])}, buy {len(plan['buys'])}.")

    # ------------------------------------------------------------ orders
    def _pace(self) -> None:
        wait = ORDER_GAP_SECONDS - (time.monotonic() - self._last_order_at)
        if wait > 0:
            self.sleep(wait)
        self._last_order_at = time.monotonic()

    def _has_open(self, sym: str, side: str) -> bool:
        return any(o["symbol"] == sym and o["side"] == side for o in self._open_records())

    def _send(self, side: str, sym: str, qty: int, price: float, reason: str, same_day: bool = False,
              intraday: bool = False, settlement: str | None = None) -> None:
        held = self.st["positions"].get(sym, {}).get("qty", 0)
        oid = str(uuid.uuid4())[:8]
        rec = {"id": oid, "side": side, "symbol": sym, "qty": qty, "price": price, "reason": reason,
               "status": "sending", "filled": 0, "qty_before": held, "date": str(self.clock().date()),
               "order_id": None}
        if same_day or intraday:
            rec["intraday"] = True
        self.st["orders"][oid] = rec
        self.st.save()  # remember the intent before sending, in case we crash mid-send
        self._pace()
        rec["sent_at"] = self.clock().isoformat(timespec="seconds")
        if side == "buy":
            fn = self.b.buy_limit
        elif same_day:
            fn = self.b.sell_same_day
        elif settlement == "t1":
            fn = self.b.sell_next_day
        else:
            fn = self.b.sell_limit
        # 16 Dec: ACAMD at 1.678 was refused ("Order Price Does not Apply Tick Policy") while CRST at 1.017
        # was fine, so some stocks use bigger price steps. On that refusal, try the next bigger step.
        steps = [s for s in (0.005, 0.01, 0.05, 0.1) if s > (0.001 if price < 2 else 0.01) - 1e-9]
        for attempt in range(1, len(steps) + 2):
            try:
                rec["order_id"] = fn(sym, qty, price)
                rec["status"] = "open"
                self.log(f"Placed order: {side} {qty} {sym} at up to EGP {fmt_price(price)}. Waiting for it to fill.")
                return
            except BrokerError as exc:
                if exc.kind == "invalid" and attempt <= len(steps):
                    step = steps[attempt - 1]
                    n = price / step
                    # buys round down (never pay more than planned), sells round up (never sell for less)
                    price = round((math.floor(n + 1e-9) if side == "buy" else math.ceil(n - 1e-9)) * step, 3)
                    rec["price"] = price
                    continue
                if exc.kind in ("unreachable", "other", "device"):
                    rec["status"] = "unknown"  # don't resend: check with the broker next time
                    self.log(f"{side.title()} order for {sym} didn't get a clear answer from the broker: {exc}", "amber")
                    raise
                rec["status"] = "failed"
                if exc.kind == "no_cash":
                    self.log(f"Skipped {sym}: not enough cash.")
                elif exc.kind == "key":
                    raise
                else:
                    self.log(f"{side.title()} {sym} rejected: {exc}", "amber")
                return

    def _do_sells(self) -> None:
        plan = self.st["plan"]
        hold = None
        for x in plan["sells"]:
            sym = x["symbol"]
            p = self.st["positions"].get(sym)
            if p is None or self._has_open(sym, "sell"):
                continue
            if hold is None:
                hold = self.b.holdings()
            real = hold.get(sym)
            qty = min(p["qty"], real.sellable if real else 0)
            if qty <= 0:  # shares not settled yet, frozen or suspended: say why once, try next check
                if real and not real.suspended and not x.get("wait_logged"):
                    if real.unsettled:
                        self.log(f"Can't sell {sym} yet: {real.unsettled} shares aren't settled (T+1/T+2). "
                                 "Tries again at the next check.", "amber")
                    elif real.frozen:
                        self.log(f"Can't sell {sym} yet: {real.frozen} shares are frozen by the broker. "
                                 "Tries again at the next check.", "amber")
                    else:
                        self.log(f"Can't sell {sym} yet: the broker hasn't released the shares. "
                                 "Tries again at the next check.", "amber")
                    x["wait_logged"] = True
                continue
            q = self.b.quote(sym)
            if q.min_price and q.last <= q.min_price:
                self.alert(f"stuck-{sym}", "red", f"Trying to sell {sym}: not done yet.",
                           "It's at limit-down. The robot keeps trying, and tries again at the next open.")
                if not x.get("stuck_logged"):
                    self.log(f"Tried to sell {sym}: at limit-down, not sold.", "red")
                    x["stuck_logged"] = True
                continue
            price = max(q.min_price or 0, round_price(q.last * 0.99))
            self._send("sell", sym, qty, price, x["reason"])
        if self.st["status"]["state"] in ("selling_then_stop", "selling_then_switch") and not self.st["positions"]:
            self._finish_selling()

    def _finish_selling(self) -> None:
        if self.st["status"]["state"] == "selling_then_stop":
            self.st["settings"]["running"] = False
            self.st["status"]["state"] = "stopped"
            self.log("Everything sold. Robot stopped.")
        else:
            self.st["status"]["state"] = "running"

    def _robot_value(self, quotes: dict[str, float]) -> float:
        return sum(p["qty"] * quotes.get(s, p["entry_price"]) for s, p in self.st["positions"].items())

    def _do_buys(self) -> None:
        plan, s = self.st["plan"], self.system
        limit = self.st["settings"]["limit_egp"]
        today = str(self.clock().date())
        for b in plan["buys"]:  # a buy whose order never reached the broker gets another try (max 3)
            if b.get("done") and "tries" not in b and not any(
                    o["symbol"] == b["symbol"] and o["side"] == "buy" and o.get("date") == today and o.get("order_id")
                    for o in self.st["orders"].values()) and any(
                    o["symbol"] == b["symbol"] and o["side"] == "buy" and o.get("date") == today and o["status"] == "failed"
                    for o in self.st["orders"].values()) and b["symbol"] not in self.st["positions"]:
                b["done"], b["tries"] = False, 2
        pending = [b for b in plan["buys"] if not b.get("done")]
        if not pending:
            return
        cash = self.b.cash()
        reserved = sum(o["qty"] * o["price"] * (1 + self.cost) for o in self._open_records() if o["side"] == "buy")
        free_cash = max(0.0, cash - self._cash_held_back())
        invested = self._robot_value({})
        if invested >= limit:
            self.alert("over_limit", "amber", "Over your limit: no new buys for now.",
                       "The robot won't sell to get under it. It buys again once sells bring it back under.")
            return
        self.clear("over_limit")
        usable = min(limit, invested + reserved + free_cash)
        if usable < limit:
            self.alert("cash", "info", f"Your account has EGP {cash:,.0f}.",
                       f"The robot uses only that. Add money to your broker account and it will use it, "
                       f"up to your EGP {limit:,.0f} limit.")
        else:
            self.clear("cash")
        per = usable * s["sizing"]["pct_per_position"] / 100
        for b in pending:
            sym = b["symbol"]
            if sym in self.st["positions"] or self._has_open(sym, "buy"):
                b["done"] = True
                continue
            q = self.b.quote(sym)
            if q.max_price and q.last >= q.max_price:
                self.log(f"Skipped {sym}: at limit-up.")
                b["done"] = True
                continue
            if b.get("retry"):
                cap = b["signal_close"] * (1 + s["orders"]["retry_max_pct"] / 100)
                if q.last > cap:
                    self.log(f"Missed {sym}: price moved away.")
                    b["done"] = True
                    continue
            px = round_price(b["signal_close"] * (1 + s["orders"]["buy_limit_pct_above_close"] / 100))
            if q.max_price:
                px = min(px, q.max_price)
            if q.min_price and px < q.min_price:
                self.log(f"Skipped {sym}: price fell far below the signal.")
                b["done"] = True
                continue
            spend = min(per, free_cash / (1 + self.cost))
            if spend < s["sizing"]["min_trade_egp"]:
                why = "not enough cash" if free_cash < per else "amount too small"
                self.log(f"Skipped {sym}: {why}.")
                b["done"] = True
                continue
            qty = math.floor(spend / px)
            if qty <= 0:
                b["done"] = True
                continue
            b["done"] = True
            self._send("buy", sym, qty, px, "buy signal" if not b.get("retry") else "buy signal (retry)")
            free_cash -= qty * px * (1 + self.cost)

    def _end_of_day(self) -> None:
        """Cancel open buys at the close; misses get one retry tomorrow. Sells keep going tomorrow."""
        plan = self.st["plan"]
        for rec in self._open_records():
            if rec["side"] == "buy" and rec.get("order_id") and rec["date"] == plan["date"]:
                try:
                    self.b.cancel(rec["order_id"])
                except BrokerError:
                    pass
                if rec.get("filled", 0) == 0:
                    rec["status"] = "cancelled"
                    b = next((x for x in plan["buys"] if x["symbol"] == rec["symbol"]), None)
                    if b and not b.get("retry"):
                        self.st["carry_buys"].append({"symbol": rec["symbol"], "signal_close": b["signal_close"]})
                        self.log(f"Missed {rec['symbol']}: price moved away. Order cancelled at the close. "
                                 "Will try once more tomorrow.")
                    else:
                        self.log(f"Missed {rec['symbol']}: price moved away.")
                else:
                    rec["status"] = "partial_done"
                    self.log(f"Bought {rec['filled']} of {rec['qty']} {rec['symbol']}. Cancelled the rest at the close.")
        plan["closed"] = True
