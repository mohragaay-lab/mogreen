"""Scenario tests for the live robot, using a fake broker and fake history."""

import json
import pathlib
from datetime import datetime

import pandas as pd
import pytest

from mogreen import system as S
from mogreen.broker import Broker, BrokerError, Holding, OrderInfo, Quote
from mogreen.robot import CAIRO, Robot, State

ROOT = pathlib.Path(__file__).parent.parent


class FakeBroker(Broker):
    def __init__(self, cash=10_000.0):
        self._cash = cash
        self.hold: dict[str, Holding] = {}
        self.orders: dict[int, OrderInfo] = {}
        self.prices: dict[str, Quote] = {}
        self.next_id = 1
        self.fail_next: list[BrokerError] = []
        self.sent = []
        self.open = True
        self.auto_fill = True
        self.down = False

    def _maybe_fail(self):
        if self.down:
            raise BrokerError("offline", "unreachable")
        if self.fail_next:
            raise self.fail_next.pop(0)

    def market_open(self):
        self._maybe_fail()
        return self.open

    def cash(self):
        return self._cash

    def holdings(self):
        self._maybe_fail()
        return dict(self.hold)

    def quote(self, s):
        return self.prices[s]

    def open_orders(self):
        self._maybe_fail()
        return [o for o in self.orders.values() if o.status in ("open", "partial")]

    def order(self, oid):
        return self.orders[oid]

    def _place(self, side, s, q, p):
        self._maybe_fail()
        oid = self.next_id
        self.next_id += 1
        self.sent.append((side, s, q, p))
        o = OrderInfo(oid, s, side, q, 0, p, "open")
        self.orders[oid] = o
        if self.auto_fill:
            self.fill(oid)
        return oid

    def fill(self, oid, qty=None):
        o = self.orders[oid]
        qty = qty or (o.qty - o.filled)
        o.filled += qty
        o.status = "filled" if o.filled >= o.qty else "partial"
        h = self.hold.get(o.symbol) or Holding(o.symbol, 0, 0, o.price, o.price)
        if o.side == "buy":
            self._cash -= qty * o.price
            h.qty += qty
            h.sellable += qty
        else:
            self._cash += qty * o.price
            h.qty -= qty
            h.sellable -= qty
        self.hold[o.symbol] = h
        if h.qty <= 0:
            del self.hold[o.symbol]

    def buy_limit(self, s, q, p):
        return self._place("buy", s, q, p)

    def sell_limit(self, s, q, p):
        return self._place("sell", s, q, p)

    def cancel(self, oid):
        if self.orders[oid].status in ("open", "partial"):
            self.orders[oid].status = "cancelled"


def bars(closes, volume=2_000_000):
    idx = pd.bdate_range(end="2026-12-06", periods=len(closes))
    c = pd.Series(closes, index=idx, dtype=float)
    return pd.DataFrame({"open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": float(volume)}, index=idx)


class FakeHistory:
    def __init__(self, data, market=None):
        self.data, self.market = data, market

    def universe(self):
        return list(self.data)

    def load_all(self, syms):
        return {s: self.data[s] for s in syms if s in self.data}

    def load(self, s):
        return self.market if self.market is not None else pd.DataFrame()


def breakout_series():
    """A steady uptrend that ends on a fresh 20-day high with a volume spike."""
    closes = [50 * (1.002 ** i) for i in range(300)]
    df = bars(closes)
    df.iloc[-1, df.columns.get_loc("volume")] = 5_000_000
    return df


def system():
    s = S.load(json.loads((ROOT / "systems" / "trend_follower.json").read_text()))
    s["market_filter"] = None
    s["entry"] = [c for c in s["entry"] if c["right"] != 75]  # steady fake trend has high RSI
    return s


def at(h, m, day=7):
    return datetime(2026, 12, day, h, m, tzinfo=CAIRO)  # Mon 7 Dec 2026


@pytest.fixture(autouse=True)
def every_message_has_arabic(monkeypatch):
    from mogreen.messages import has_arabic
    seen = []
    orig_log, orig_alert = Robot.log, Robot.alert
    monkeypatch.setattr(Robot, "log", lambda self, text, kind="info": (seen.append(text), orig_log(self, text, kind))[1])
    monkeypatch.setattr(Robot, "alert", lambda self, k, lvl, title, text="", action=None: (
        seen.extend([title, text] if text else [title]), orig_alert(self, k, lvl, title, text, action))[1])
    yield
    missing = [m for m in seen if not has_arabic(m)]
    assert not missing, f"No Arabic for: {missing}"


@pytest.fixture
def setup(tmp_path):
    def make(cash=10_000.0, limit=10_000.0, data=None):
        st = State(tmp_path / "state.json")
        st["settings"].update(system=system(), limit_egp=limit, running=True)
        st["status"]["state"] = "running"
        b = FakeBroker(cash)
        data = data or {"AAA": breakout_series()}
        for sym, df in data.items():
            last = float(df["close"].iloc[-1])
            b.prices[sym] = Quote(sym, last, last * 0.8, last * 1.2)
        clock = {"t": at(10, 20)}
        r = Robot(st, b, FakeHistory(data), clock=lambda: clock["t"], sleep=lambda s: None)
        return r, b, st, clock
    return make


def run_at(r, clock, h, m):
    clock["t"] = at(h, m)
    r.tick()


def test_buys_on_signal_and_tracks_position(setup):
    r, b, st, clock = setup()
    run_at(r, clock, 10, 20)  # plan made
    assert [x["symbol"] for x in st["plan"]["buys"]] == ["AAA"]
    run_at(r, clock, 10, 35)
    assert b.sent and b.sent[0][0] == "buy"
    run_at(r, clock, 10, 45)  # sync picks up the fill
    assert st["positions"]["AAA"]["qty"] > 0
    spent = st["positions"]["AAA"]["qty"] * b.sent[0][3]
    assert spent <= 10_000 * 0.20 + 1  # 20% of the limit


def test_limit_higher_than_cash_uses_real_cash(setup):
    r, b, st, clock = setup(cash=5_000, limit=10_000)
    run_at(r, clock, 10, 20)
    run_at(r, clock, 10, 35)
    side, sym, q, p = b.sent[0]
    assert q * p <= 5_000 * 0.20 + 1
    assert "cash" in st["alerts"]


def test_not_enough_for_min_trade_skips(setup):
    r, b, st, clock = setup(cash=3_000, limit=3_000)  # 20% = 600 < 1,000 minimum
    run_at(r, clock, 10, 20)
    run_at(r, clock, 10, 35)
    assert not b.sent
    assert any("Skipped AAA" in x["text"] for x in st["log"])


def test_limit_up_is_skipped(setup):
    r, b, st, clock = setup()
    q = b.prices["AAA"]
    b.prices["AAA"] = Quote("AAA", q.max_price, q.min_price, q.max_price)
    run_at(r, clock, 10, 20)
    run_at(r, clock, 10, 35)
    assert not b.sent
    assert any("limit-up" in x["text"] for x in st["log"])


def test_unknown_order_is_never_resent_blindly(setup):
    r, b, st, clock = setup()
    run_at(r, clock, 10, 20)
    b.auto_fill = False
    real_place = b._place

    def place_then_drop(*a):
        real_place(*a)  # the order reaches the broker...
        raise BrokerError("timeout", "unreachable")  # ...but the answer is lost
    b._place = place_then_drop
    run_at(r, clock, 10, 35)
    b._place = real_place
    run_at(r, clock, 10, 45)
    run_at(r, clock, 10, 55)
    assert len(b.sent) == 1  # one order only
    rec = next(iter(st["orders"].values()))
    assert rec["order_id"] == 1


def test_missed_buy_cancelled_and_retried_once(setup):
    r, b, st, clock = setup()
    b.auto_fill = False
    run_at(r, clock, 10, 20)
    run_at(r, clock, 10, 35)
    run_at(r, clock, 14, 25)  # end of day
    assert b.orders[1].status == "cancelled"
    assert st["carry_buys"] and st["carry_buys"][0]["symbol"] == "AAA"
    assert any("Missed AAA" in x["text"] for x in st["log"])


def test_partial_fill_keeps_shares_cancels_rest(setup):
    r, b, st, clock = setup()
    b.auto_fill = False
    run_at(r, clock, 10, 20)
    run_at(r, clock, 10, 35)
    b.fill(1, qty=5)
    run_at(r, clock, 14, 25)
    assert st["positions"]["AAA"]["qty"] == 5
    assert b.orders[1].status == "cancelled"


def owned(setup, qty=10, price=60.0, **kw):
    r, b, st, clock = setup(**kw)
    st["positions"]["AAA"] = {"qty": qty, "entry_price": price, "entry_date": "2026-11-01"}
    b.hold["AAA"] = Holding("AAA", qty, qty, price, price)
    return r, b, st, clock


def test_stop_loss_sells_first(setup):
    r, b, st, clock = owned(setup, price=500.0)  # far above today's price: stop hit
    run_at(r, clock, 10, 20)
    assert any(x["symbol"] == "AAA" and "stop loss" in x["reason"] for x in st["plan"]["sells"])
    run_at(r, clock, 10, 35)
    assert b.sent[0][0] == "sell"
    run_at(r, clock, 10, 45)
    assert "AAA" not in st["positions"]


def test_limit_down_sell_keeps_trying(setup):
    r, b, st, clock = owned(setup, price=500.0)
    q = b.prices["AAA"]
    b.prices["AAA"] = Quote("AAA", q.min_price, q.min_price, q.max_price)
    run_at(r, clock, 10, 20)
    run_at(r, clock, 10, 35)
    assert not b.sent and "stuck-AAA" in st["alerts"]
    b.prices["AAA"] = q  # trading normally again
    run_at(r, clock, 11, 35)
    assert b.sent[0][0] == "sell"


def test_user_sold_by_hand(setup):
    r, b, st, clock = owned(setup, price=55.0)
    del b.hold["AAA"]
    run_at(r, clock, 10, 20)
    assert "AAA" not in st["positions"]
    assert any("sold by you" in x["text"] for x in st["log"])


def test_user_bought_extra_shares_not_managed(setup):
    r, b, st, clock = owned(setup, qty=10, price=55.0)
    b.hold["AAA"] = Holding("AAA", 25, 25, 55, 55)
    run_at(r, clock, 10, 20)
    assert st["positions"]["AAA"]["qty"] == 10
    assert "extra-AAA" in st["alerts"]


def test_broker_unreachable_pauses_then_recovers(setup):
    r, b, st, clock = setup()
    b.down = True
    run_at(r, clock, 10, 20)
    run_at(r, clock, 10, 25)
    assert st["status"]["pause"] == "unreachable" and "unreachable" in st["alerts"]
    b.down = False
    run_at(r, clock, 10, 30)
    assert st["status"]["pause"] is None and "unreachable" not in st["alerts"]


def test_key_error_pauses_and_key_reminder(setup):
    r, b, st, clock = setup()
    st["settings"]["key_created"] = "2026-12-02"  # 5 days old on 7 Dec
    b.fail_next = [BrokerError("bad", "key")]
    run_at(r, clock, 10, 20)
    assert st["status"]["pause"] == "key" and st["alerts"]["key"]["level"] == "red"
    r.set_key(datetime(2026, 12, 7).date())
    assert st["status"]["pause"] is None


def test_key_expiry_warning_two_days_before(setup):
    r, b, st, clock = setup()
    st["settings"]["key_created"] = "2026-12-02"
    run_at(r, clock, 9, 0)
    assert st["alerts"]["key"]["level"] == "amber"


def test_market_closed_does_nothing(setup):
    r, b, st, clock = setup()
    b.open = False
    run_at(r, clock, 10, 35)
    assert not b.sent and "market" not in st["alerts"]  # one odd answer: no "closed" note yet
    run_at(r, clock, 10, 36)
    assert not b.sent and st["status"]["market"] == "closed" and "market" in st["alerts"]


def test_weekend_does_nothing(setup):
    r, b, st, clock = setup()
    clock["t"] = datetime(2026, 12, 11, 11, 0, tzinfo=CAIRO)  # Friday
    r.tick()
    assert not b.sent


def test_lowered_limit_stops_new_buys(setup):
    r, b, st, clock = owned(setup, qty=100, price=60.0, limit=5_000)
    data = {"AAA": breakout_series(), "BBB": breakout_series()}
    r.history = FakeHistory(data)
    b.prices["BBB"] = b.prices["AAA"]
    run_at(r, clock, 10, 20)
    run_at(r, clock, 10, 35)
    assert not any(s[0] == "buy" for s in b.sent)
    assert "over_limit" in st["alerts"]


def test_stop_keep_or_sell(setup):
    r, b, st, clock = owned(setup, price=55.0)
    r.stop(sell_everything=True)
    run_at(r, clock, 10, 35)
    run_at(r, clock, 10, 45)
    assert not st["positions"] and st["settings"]["running"] is False

    r2, b2, st2, clock2 = owned(setup, price=55.0)
    r2.stop(sell_everything=False)
    run_at(r2, clock2, 10, 35)
    assert not b2.sent and st2["positions"]


def test_rejected_price_step_fixed_once(setup):
    r, b, st, clock = setup()
    b.fail_next = []
    run_at(r, clock, 10, 20)
    real = b._place
    calls = {"n": 0}

    def reject_first(*a):
        calls["n"] += 1
        if calls["n"] == 1:
            raise BrokerError("bad tick", "invalid")
        return real(*a)
    b._place = reject_first
    run_at(r, clock, 10, 35)
    assert calls["n"] == 2 and len(b.sent) == 1


def test_state_survives_restart(setup, tmp_path):
    r, b, st, clock = setup()
    run_at(r, clock, 10, 20)
    run_at(r, clock, 10, 35)
    run_at(r, clock, 10, 45)
    st2 = State(tmp_path / "state.json")
    assert st2["positions"]["AAA"]["qty"] == st["positions"]["AAA"]["qty"]


def test_closing_session_says_trading_ended_not_closed_today(setup):
    """17 Dec 14:15: the closing session showed 'Market closed today.' although the market had opened."""
    r, b, st, clock = setup()
    b.open = False
    run_at(r, clock, 14, 15)
    run_at(r, clock, 14, 16)
    assert st["alerts"]["market"]["title"] == "Trading has ended for today."
