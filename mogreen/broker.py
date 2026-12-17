"""Talk to the broker. Today: EFG Hermes One through the younit SDK.

Everything the robot needs from a broker goes through the small `Broker`
interface below, so other brokers can be added later without touching the robot.
Errors are sorted into a few kinds the robot knows how to handle.
"""

from __future__ import annotations

from dataclasses import dataclass


class BrokerError(Exception):
    kind = "other"  # key | unreachable | no_cash | invalid | rejected | other

    def __init__(self, message: str, kind: str | None = None):
        super().__init__(message)
        if kind:
            self.kind = kind


@dataclass
class Holding:
    symbol: str
    qty: int
    sellable: int
    avg_price: float
    last: float
    suspended: bool = False
    unsettled: int = 0  # bought recently, not settled yet (T+1 / T+2): can't be sold until then
    frozen: int = 0  # blocked by the broker or the exchange


@dataclass
class Quote:
    symbol: str
    last: float
    min_price: float  # today's lowest allowed price (limit-down)
    max_price: float  # today's highest allowed price (limit-up)


@dataclass
class OrderInfo:
    order_id: int
    symbol: str
    side: str  # buy | sell
    qty: int
    filled: int
    price: float | None
    status: str  # open | filled | partial | cancelled | rejected | expired | unknown
    amount: float | None = None  # the broker's money figure for the order, fees included (history only)


class Broker:
    """Interface. Paper and live EFG both implement it; tests use a fake."""

    name = "broker"

    def market_open(self) -> bool: ...
    def cash(self) -> float: ...
    def holdings(self) -> dict[str, Holding]: ...
    def quote(self, symbol: str) -> Quote: ...
    def open_orders(self) -> list[OrderInfo]: ...
    def order(self, order_id: int) -> OrderInfo: ...
    def buy_limit(self, symbol: str, qty: int, price: float) -> int: ...
    def sell_limit(self, symbol: str, qty: int, price: float) -> int: ...
    def cancel(self, order_id: int) -> None: ...

    # -- day trading
    def same_day_list(self) -> set[str]:
        """Stocks on the exchange's live Intraday (T+0) list: may be bought and sold in one session."""
        return set()

    def today_bars(self, symbol: str, minutes: int):
        """Today's candles so far (oldest first) as a DataFrame: open, high, low, close, volume."""
        import pandas as pd

        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])

    def sell_same_day(self, symbol: str, qty: int, price: float) -> int:
        """Sell shares bought earlier in this same session (T+0)."""
        return self.sell_limit(symbol, qty, price)

    def sell_next_day(self, symbol: str, qty: int, price: float) -> int:
        """Sell shares bought at the last session, before they settle (T+1)."""
        return self.sell_limit(symbol, qty, price)

    def device_status(self) -> dict | None:
        """This PC's chip and registration for real orders. None when the broker doesn't need one."""
        return None


def _status(text: str | None, qty: int, filled: int) -> str:
    t = (text or "").lower()
    if "partial" in t or (0 < filled < qty and "fill" in t):
        return "partial"
    if "fill" in t or "execut" in t or (qty and filled >= qty):
        return "filled"
    if "cancel" in t:
        return "cancelled"
    if "reject" in t:
        return "rejected"
    if "expir" in t:
        return "expired"
    if t:
        return "open"
    return "unknown"


class EFGBroker(Broker):
    """EFG Hermes One via the younit SDK. One client for the program's whole life."""

    name = "EFG Hermes One"
    cash_net_of_orders = True  # cash() is the buying power, which already leaves out open buy orders

    def __init__(self, trading_id: str, api_key: str, paper: bool = False):
        from younit import Client

        try:
            self.c = Client(trading_id=trading_id, api_key=api_key, paper_trading=paper)
        except Exception as exc:  # noqa: BLE001
            raise self._wrap(exc) from exc
        self.paper = paper
        self._symbols: dict[int, str] = {}
        self._rows: list | None = None  # list_orders rows, reused within one check
        self._rows_at = 0.0
        self._hist: list | None = None
        self._hist_at = 0.0

    @staticmethod
    def _wrap(exc: Exception) -> BrokerError:
        from younit import exceptions as E

        if isinstance(exc, BrokerError):
            return exc
        if isinstance(exc, (E.AuthError, E.Unauthorized, E.Forbidden, E.TradingAuthError)):
            return BrokerError("Your API key stopped working.", "key")
        if "for finance" in str(exc).lower() or "insufficient" in str(exc).lower():
            return BrokerError("Not enough cash in your account for this order.", "no_cash")
        if "tick" in str(exc).lower():
            return BrokerError(f"Price step not accepted: {exc}", "invalid")
        if isinstance(exc, getattr(E, "BadRequest", ())):
            return BrokerError(str(exc), "rejected")  # the broker answered: a refusal, not a lost connection
        if isinstance(exc, E.InsufficientFunds):
            return BrokerError(str(exc), "no_cash")
        if isinstance(exc, E.InvalidOrder):
            return BrokerError(str(exc), "invalid")
        if isinstance(exc, E.OrderRejected):
            return BrokerError(str(exc), "rejected")
        if isinstance(exc, (E.RateLimited, E.ServerError, E.StreamingError)):
            return BrokerError(str(exc), "unreachable")
        if isinstance(exc, E.DeviceBindingError):
            return BrokerError(str(exc), "device")
        if isinstance(exc, (OSError, TimeoutError, ConnectionError)) or "timeout" in str(exc).lower():
            return BrokerError(f"{type(exc).__name__}: {exc}", "unreachable")
        return BrokerError(f"{type(exc).__name__}: {exc}")

    def _call(self, fn, *a, **k):
        import collections
        import time as _t

        calls = self.__dict__.setdefault("_calls", collections.deque(maxlen=2000))
        calls.append((_t.time(), getattr(fn, "__name__", "call")))
        try:
            return fn(*a, **k)
        except Exception as exc:  # noqa: BLE001
            raise self._wrap(exc) from exc

    def recent_calls(self, seconds: float = 60.0) -> dict[str, int]:
        """How many requests of each kind Mo Green sent in the last `seconds` (for the log)."""
        import time as _t

        since = _t.time() - seconds
        out: dict[str, int] = {}
        for t, name in list(self.__dict__.get("_calls", [])):
            if t >= since:
                out[name] = out.get(name, 0) + 1
        return out

    def market_open(self) -> bool:
        status = str(self._call(self.c.market_status)).lower()
        return "open" in status and "pre" not in status

    def cash_balance(self) -> float:
        """The account's cash balance, as the EFG app shows it."""
        return float(self._call(self.c.portfolio).total_cash)

    def cash(self) -> float:
        """Money you can spend now. EGX settles T+2, so the account's cash balance still includes money
        already spent on today's buys; the buying power the broker gives for an order is the real figure."""
        try:
            bp = self._call(lambda: self.c.buying_power("COMI"))
            if bp is not None and bp.buying_power is not None:
                return float(bp.buying_power)
        except BrokerError as exc:
            if exc.kind == "unreachable":
                raise
        return float(self._call(self.c.portfolio).total_cash)

    def holdings(self) -> dict[str, Holding]:
        out = {}
        raw = self._call(self.c.positions)
        self.last_positions_raw = raw
        for p in raw:
            unsettled = int(getattr(p, "unsettled_qty", 0) or 0)
            if getattr(p, "is_fund", False) or not p.symbol or not (p.quantity or unsettled):
                continue
            # EGX settles T+2: shares bought show as unsettled until then, but are still yours (and
            # Intraday-list stocks can be sold the same day).
            # 16 Dec, real data: HRHO quantity 7, unsettled_qty 7: quantity already includes unsettled shares.
            qty = max(int(p.quantity or 0), unsettled)
            out[p.symbol] = Holding(p.symbol, qty, int(p.qty_valid_for_sale or 0),
                                    float(p.average_price or 0), float(p.market_price or 0),
                                    bool(getattr(p, "is_suspended", False)),
                                    int(getattr(p, "unsettled_qty", 0) or 0), int(getattr(p, "frozen_qty", 0) or 0))
        return out

    def device_status(self) -> dict | None:
        """This PC's chip and registration with the broker (read only; no prompt, no order)."""
        if self.paper:
            return None
        return dict(self._call(self.c.device_status))

    def quote(self, symbol: str) -> Quote:
        q = self._call(self.c.live_price, symbol)
        return Quote(symbol, float(q.last), float(q.min_price or 0), float(q.max_price or 0))

    def _sym(self, stock_id) -> str:
        if stock_id not in self._symbols:
            for s in self._call(self.c.list_stocks):
                self._symbols[s.stock_id] = s.symbol
        return self._symbols.get(stock_id, str(stock_id))

    def _order_rows(self, fresh: bool = False) -> list:
        """Today's live and recent orders (younit: list_orders is the call for order status)."""
        import time as _t

        if fresh or self._rows is None or _t.monotonic() - self._rows_at > 10:
            self._rows = list(self._call(self.c.list_orders))
            self._rows_at = _t.monotonic()
        return self._rows

    def _row_info(self, r: dict) -> OrderInfo:
        qty, filled = int(r.get("Quantity") or 0), int(r.get("ExecutedQty") or 0)
        st = _status(str(r.get("Status") or ""), qty, filled)
        sym = str(r.get("ReuterId") or "").split(".")[0] or self._sym(r.get("StockId"))
        side = "buy" if "buy" in str(r.get("OrderTypeName", "")).lower() else "sell"
        avg = r.get("Average")
        price = float(avg) if avg and filled else r.get("Price")
        return OrderInfo(int(r["OrderId"]), sym, side, qty, filled, price, st)

    def open_orders(self) -> list[OrderInfo]:
        out = []
        for r in self._order_rows(fresh=True):
            info = self._row_info(r)
            if info.status in ("open", "partial"):
                out.append(info)
        return out

    def order(self, order_id: int) -> OrderInfo:
        """One order's status and fills.

        Not get_order(): younit says it has no status and can fail on closed orders. Look in
        list_orders() first, then in the order history; if neither knows it yet, say "unknown".
        """
        import time as _t

        row = None
        for r in self._order_rows():
            if int(r.get("OrderId") or 0) == int(order_id):
                row = self._row_info(r)
                if row.status not in ("open", "partial"):
                    return row
                break
        # Still open in the live list (or not there): the order history may already know it's done.
        # 16 Dec: same-day (T+0) sells were filled at the broker but stayed "open" in the live list.
        # A heavy read (20 a minute allowed): at most every 15 s, so fills show within seconds of the broker.
        if self._hist is None or _t.monotonic() - self._hist_at > 15:
            try:
                self._hist = list(self._call(self.c.order_history))
            except BrokerError:
                self._hist = []
            self._hist_at = _t.monotonic()
        found = self._from_history(order_id)
        if found is not None and (row is None or found.status in ("filled", "cancelled", "rejected", "expired")):
            return found
        if row is not None:
            return row
        return OrderInfo(int(order_id), "", "buy", 0, 0, None, "unknown")

    def find_order(self, symbol: str, side: str, qty: int):
        """Today's order for this stock/side/size in the broker's lists (live list, then history), or None.
        For an order sent when the connection dropped, so we never got its number."""
        import time as _t

        for r in self._order_rows(fresh=True):
            info = self._row_info(r)
            if info.symbol == symbol and info.side == side and info.qty == qty:
                return info
        try:
            self._hist = list(self._call(self.c.order_history))
            self._hist_at = _t.monotonic()
        except BrokerError:
            return None
        today = __import__("datetime").date.today()
        for h in self._hist:
            d = getattr(h, "order_date", None)
            if d is not None and hasattr(d, "date") and d.date() != today:
                continue
            sym = str(getattr(h, "reuter_id", "") or "").split(".")[0] or self._sym(getattr(h, "stock_id", None))
            hs = "buy" if "buy" in str(getattr(h, "transaction_type", "") or "").lower() else "sell"
            if sym == symbol and hs == side and int(getattr(h, "quantity", 0) or 0) == qty:
                return self._from_history(int(h.order_id))
        return None

    def raw_order(self, order_id: int) -> dict:
        """What the broker's lists say about one order, for the error log."""
        out = {}
        for r in self._rows or []:
            if int(r.get("OrderId") or 0) == int(order_id):
                out["live"] = r
        for h in self._hist or []:
            if int(getattr(h, "order_id", 0) or 0) == int(order_id):
                out["history"] = getattr(h, "model_dump", lambda: str(h))()
        return out

    def _from_history(self, order_id: int):
        for h in self._hist or []:
            if int(getattr(h, "order_id", 0) or 0) == int(order_id):
                qty = int(h.quantity or 0)
                st = _status(h.status, qty, 0)
                # 16 Dec: executed same-day (T+0) sells stay "Active" in the history (until settlement) but
                # already carry their execution price in "average". A price there means it was executed.
                if st == "open" and float(h.average or 0) > 0 and not getattr(h, "is_rejected", False):
                    st = "filled"
                filled = qty if st == "filled" else 0
                side = "buy" if "buy" in str(h.transaction_type or h.order_type or "").lower() else "sell"
                sym = str(h.reuter_id or "").split(".")[0] or self._sym(h.stock_id)
                amount = float(getattr(h, "order_amount", 0) or 0) or None
                return OrderInfo(int(order_id), sym, side, qty, filled, h.average or h.price, st,
                                 amount if st == "filled" else None)
        return None

    def buy_limit(self, symbol: str, qty: int, price: float) -> int:
        return int(self._call(self.c.buy_limit, symbol=symbol, qty=qty, price=price).order_id)

    def sell_limit(self, symbol: str, qty: int, price: float) -> int:
        return int(self._call(self.c.sell_limit, symbol=symbol, qty=qty, price=price).order_id)

    def cancel(self, order_id: int) -> None:
        self._call(self.c.cancel_order, order_id)

    def same_day_list(self) -> set[str]:
        # A heavy read (the full stock list): the robot asks once a morning and keeps it.
        return {x.symbol for x in self._call(self.c.list_same_day_eligible) if x.symbol}

    def today_bars(self, symbol: str, minutes: int):
        import pandas as pd

        candles = self._call(self.c.today_candles, symbol, minutes=minutes, timeout=8)  # streaming: no rate limit
        rows = [{"time": c.timestamp, "open": float(c.open), "high": float(c.high), "low": float(c.low),
                 "close": float(c.close), "volume": float(c.volume or 0)} for c in candles if c.timestamp and c.close]
        if not rows:
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
        return pd.DataFrame(rows).set_index("time").sort_index()

    def sell_same_day(self, symbol: str, qty: int, price: float) -> int:
        return int(self._call(self.c.sell_limit, symbol=symbol, qty=qty, price=price, settlement="t0").order_id)

    def sell_next_day(self, symbol: str, qty: int, price: float) -> int:
        return int(self._call(self.c.sell_limit, symbol=symbol, qty=qty, price=price, settlement="t1").order_id)

    def close(self) -> None:
        try:
            self.c.close()
        except Exception:  # noqa: BLE001
            pass
