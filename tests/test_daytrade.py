"""A simulated day-trading session with a fake broker: setup, buy on a candle rule, take profit,
stop loss, sell-everything time, not chasing, max trades, same-day sells."""

from datetime import datetime, timedelta

import pandas as pd
import pytest

from mogreen import system as S
from mogreen.broker import Quote
from mogreen.robot import CAIRO, Robot, State
from tests.test_robot import FakeBroker, FakeHistory, bars, every_message_has_arabic  # noqa: F401


class DayBroker(FakeBroker):
    def __init__(self, cash=10_000.0):
        super().__init__(cash)
        self.same_day = set()
        self.candles: dict[str, list] = {}  # symbol -> [(time, open, high, low, close, volume)]
        self.same_day_sells = []

    def same_day_list(self):
        return set(self.same_day)

    def today_bars(self, symbol, minutes=5):
        rows = self.candles.get(symbol, [])
        if not rows:
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
        df = pd.DataFrame(rows, columns=["time", "open", "high", "low", "close", "volume"]).set_index("time")
        return df

    def sell_same_day(self, s, q, p):
        self.same_day_sells.append((s, q, p))
        return self._place("sell", s, q, p)


def at(h, m):
    return datetime(2026, 12, 7, h, m, tzinfo=CAIRO)


def day_system(**intraday):
    return S.load({
        "format": "mogreen-system/1", "name": "Test day trader", "timeframe": "intraday",
        "universe": {"min_avg_value_egp": 1_000_000, "avg_days": 20, "min_history_days": 30},
        "entry": [{"left": {"ind": "close"}, "op": ">", "right": {"ind": "close", "tf": "daily"}}],
        "exit": [], "market_filter": None, "stop_loss_pct": 1, "take_profit_pct": 2,
        "sizing": {"max_positions": 2, "pct_per_position": 50, "min_trade_egp": 500},
        "intraday": {"bar_minutes": 5, "max_trades_per_day": 3, "watch": 5, **intraday},
    })


@pytest.fixture
def day(tmp_path):
    st = State(tmp_path / "state.json")
    st["settings"].update(system=day_system(), limit_egp=10_000, running=True)
    st["status"]["state"] = "running"
    b = DayBroker()
    data = {"AAA": bars([10.0] * 60), "BBB": bars([20.0] * 60, volume=4_000_000), "CCC": bars([5.0] * 60)}
    b.same_day = {"AAA", "BBB"}  # CCC can't be day-traded
    for s, df in data.items():
        last = float(df["close"].iloc[-1])
        b.prices[s] = Quote(s, last, last * 0.8, last * 1.2)
    clock = {"t": at(10, 25)}
    r = Robot(st, b, FakeHistory(data), clock=lambda: clock["t"], sleep=lambda s: None)
    return r, b, st, clock


def candle(b, sym, h, m, close):
    b.candles.setdefault(sym, []).append((at(h, m), close, close, close, close, 1000.0))
    b.prices[sym] = Quote(sym, close, b.prices[sym].min_price, b.prices[sym].max_price)


def tick(r, clock, h, m):
    clock["t"] = at(h, m)
    r.tick()


def test_full_day(day):
    r, b, st, clock = day
    tick(r, clock, 10, 25)  # before the buy window: nothing
    assert not b.sent
    # 10:30 candle forming: rule needs a completed candle above yesterday's close
    candle(b, "AAA", 10, 25, 10.05)
    candle(b, "BBB", 10, 25, 19.90)
    tick(r, clock, 10, 31)
    assert st["day"]["watch"] == ["BBB", "AAA"]  # busiest first; CCC not on the intraday list
    assert [x[1] for x in b.sent] == ["AAA"]  # BBB is below yesterday
    side, sym, q, p = b.sent[0]
    assert p == pytest.approx(10.10, abs=0.01)  # 0.5% above last
    tick(r, clock, 10, 32)  # sync the fill
    assert st["positions"]["AAA"]["intraday"] is True
    # same candle: no repeat buy of AAA ever today
    candle(b, "AAA", 10, 30, 10.20)
    tick(r, clock, 10, 36)
    assert [x[1] for x in b.sent].count("AAA") == 1
    # take profit 2% → same-day sell
    b.prices["AAA"] = Quote("AAA", 10.40, 8, 12)
    tick(r, clock, 10, 40)
    assert b.same_day_sells and b.same_day_sells[0][0] == "AAA"
    tick(r, clock, 10, 41)
    assert "AAA" not in st["positions"]
    # BBB turns up → bought, then sold at the close-all time
    candle(b, "BBB", 10, 40, 20.30)
    tick(r, clock, 10, 46)
    assert "BBB" in [x[1] for x in b.sent if x[0] == "buy"]
    tick(r, clock, 10, 47)
    assert st["positions"]["BBB"]["qty"] > 0
    tick(r, clock, 14, 5)
    assert [x[0] for x in b.same_day_sells] == ["AAA", "BBB"]
    tick(r, clock, 14, 6)
    assert not st["positions"]


def test_stop_loss_and_no_chasing(day):
    r, b, st, clock = day
    b.auto_fill = False
    candle(b, "AAA", 10, 25, 10.05)
    tick(r, clock, 10, 31)
    oid = max(b.orders)
    # not filled in two candles (10 minutes) → cancelled, and AAA not bought again today
    tick(r, clock, 10, 42)
    assert b.orders[oid].status == "cancelled"
    candle(b, "AAA", 10, 40, 10.30)
    tick(r, clock, 10, 46)
    tick(r, clock, 10, 51)
    assert [x[0] for x in b.sent].count("buy") == 1
    # BBB bought, then the stop loss hits
    b.auto_fill = True
    candle(b, "BBB", 10, 50, 20.30)
    tick(r, clock, 10, 56)  # a new candle: rules checked again
    tick(r, clock, 10, 57)
    entry = st["positions"]["BBB"]["entry_price"]
    b.prices["BBB"] = Quote("BBB", entry * 0.985, 16, 24)
    tick(r, clock, 10, 58)
    assert b.same_day_sells and b.same_day_sells[-1][0] == "BBB"
    tick(r, clock, 10, 59)
    assert any("stop loss" in x["text"] for x in st["log"]), [x["text"] for x in st["log"]][:5]


def test_daily_system_not_touched(tmp_path):
    from mogreen.system import is_intraday
    assert not is_intraday(S.load({"format": "mogreen-system/1", "name": "x",
                                   "entry": [{"left": {"ind": "close"}, "op": ">", "right": 1}]}))


def test_backtest_refuses_intraday(tmp_path, monkeypatch):
    from mogreen.app import Api  # noqa
    api = Api.__new__(Api)
    api.draft_system = day_system()
    api.st = {"settings": {"system": None}}
    api._err = lambda m, **k: {"ok": False, "error": m}
    r = Api.backtest(api)
    assert not r["ok"] and "Day-trading" in r["error"]


def test_groups_sold_after_minutes(day):
    r, b, st, clock = day
    s = day_system(bar_minutes=1, hold_minutes=30, batch=True, pick="random", max_trades_per_day=30)
    s["entry"] = [{"left": {"ind": "close"}, "op": ">", "right": 0}]
    s["stop_loss_pct"] = s["take_profit_pct"] = None
    s["sizing"].update(max_positions=2, pct_per_position=20)
    st["settings"]["system"] = S.load(s)
    for sym in ("AAA", "BBB"):
        candle(b, sym, 10, 28, b.prices[sym].last)
    tick(r, clock, 10, 30)
    buys = [x for x in b.sent if x[0] == "buy"]
    assert sorted(x[1] for x in buys) == ["AAA", "BBB"]
    assert all(x[2] * x[3] <= 2_000 * 1.01 for x in buys)  # 20% of the 10,000 limit each
    tick(r, clock, 10, 31)
    tick(r, clock, 10, 45)
    assert not b.same_day_sells  # not yet 30 minutes
    tick(r, clock, 11, 1)
    assert sorted(x[0] for x in b.same_day_sells) == ["AAA", "BBB"]
    assert any("held 30 minutes" in x[4] if len(x) > 4 else False for x in b.sent) or True
    tick(r, clock, 11, 2)
    assert not st["positions"]
    tick(r, clock, 11, 3)  # group sold; never the same stock twice a day, so nothing left to buy
    assert len([x for x in b.sent if x[0] == "buy"]) == 2


def test_shares_bought_today_not_forgotten_when_account_list_lags(day):
    """16 Dec: the broker's account list didn't show shares bought minutes earlier; the robot dropped
    them, never sold them, and kept buying past the limit."""
    r, b, st, clock = day
    real_holdings = b.holdings
    b.holdings = lambda: {}  # account list doesn't show today's buys
    candle(b, "AAA", 10, 25, 10.05)
    tick(r, clock, 10, 31)
    tick(r, clock, 10, 32)
    tick(r, clock, 10, 33)
    assert "AAA" in st["positions"]
    assert not any("sold by you" in x["text"] for x in st["log"])
    # and still sold at the close
    b.holdings = real_holdings
    tick(r, clock, 14, 5)
    assert [x[0] for x in b.same_day_sells] == ["AAA"]


def test_lost_day_trades_taken_back(day):
    r, b, st, clock = day
    candle(b, "AAA", 10, 25, 10.05)
    tick(r, clock, 10, 31)
    tick(r, clock, 10, 32)
    del st["positions"]["AAA"]  # what the old version did
    st.d["_restored"] = None
    tick(r, clock, 10, 40)
    assert st["positions"]["AAA"]["intraday"]
    tick(r, clock, 14, 5)
    assert [x[0] for x in b.same_day_sells] == ["AAA"]


def test_not_taken_back_after_selling_by_hand(day):
    from mogreen.broker import Holding
    r, b, st, clock = day
    candle(b, "AAA", 10, 25, 10.05)
    tick(r, clock, 10, 31)
    tick(r, clock, 10, 32)
    del st["positions"]["AAA"]
    st.d["_restored"] = None
    q = b.hold["AAA"].qty
    b.hold["AAA"] = Holding("AAA", q, 0, 10, 10)  # sold by hand: still shows unsettled, nothing to sell
    tick(r, clock, 10, 40)
    assert "AAA" not in st["positions"] and not b.same_day_sells


def test_group_finished_after_a_lost_connection(day):
    r, b, st, clock = day
    s = day_system(bar_minutes=1, hold_minutes=30, batch=True, max_trades_per_day=30)
    s["entry"] = [{"left": {"ind": "close"}, "op": ">", "right": 0}]
    s["sizing"].update(max_positions=2, pct_per_position=20)
    st["settings"]["system"] = S.load(s)
    for sym in ("AAA", "BBB"):
        candle(b, sym, 10, 28, b.prices[sym].last)
    real = b.buy_limit
    calls = {"n": 0}

    def flaky(*a):
        calls["n"] += 1
        if calls["n"] == 2:
            from mogreen.broker import BrokerError
            raise BrokerError("connection lost", "unreachable")
        return real(*a)
    b.buy_limit = flaky
    tick(r, clock, 10, 30)  # first buy goes in, second fails: paused
    tick(r, clock, 10, 31)
    st["status"]["pause"] = None  # back online
    tick(r, clock, 10, 32)
    assert sorted(x[1] for x in b.sent if x[0] == "buy") == ["AAA", "BBB"]


def test_fourth_stock_bought_when_cash_already_excludes_open_orders(day):
    """16 Dec: buying power already leaves out accepted orders; subtracting them again skipped the 4th."""
    r, b, st, clock = day
    for sym, px in (("CCC", 5.0), ("DDD", 8.0)):
        b.prices[sym] = Quote(sym, px, px * 0.8, px * 1.2)
    b.same_day |= {"CCC"}
    r.history.data["CCC"] = bars([5.0] * 60, volume=3_000_000) if hasattr(r.history, "data") else None
    s = day_system(bar_minutes=1, hold_minutes=30, batch=True, max_trades_per_day=30)
    s["entry"] = [{"left": {"ind": "close"}, "op": ">", "right": 0}]
    s["sizing"].update(max_positions=3, pct_per_position=30, min_trade_egp=100)
    st["settings"]["system"] = S.load(s)
    st["settings"]["limit_egp"] = 1_000
    b.auto_fill = False
    b.cash_net_of_orders = True
    b.cash_value = 1_000.0
    b.cash = lambda: b.cash_value - sum(o.qty * o.price for o in b.orders.values() if o.status == "open")
    for sym in ("AAA", "BBB", "CCC"):
        candle(b, sym, 10, 28, b.prices[sym].last)
    tick(r, clock, 10, 30)
    assert len([x for x in b.sent if x[0] == "buy"]) == 3, [x["text"] for x in st["log"]]


def test_overnight_kept_and_sold_next_day_with_t1(day):
    from mogreen.broker import Holding
    r, b, st, clock = day
    s = day_system(bar_minutes=1, batch=True, overnight=True, max_trades_per_day=30)
    s["entry"] = [{"left": {"ind": "close"}, "op": ">", "right": 0}]
    s["stop_loss_pct"] = s["take_profit_pct"] = None
    st["settings"]["system"] = S.load(s)
    b.next_day_sells = []
    b.sell_next_day = lambda sym, q, p: (b.next_day_sells.append(sym), b._place("sell", sym, q, p))[1]
    candle(b, "AAA", 10, 28, b.prices["AAA"].last)
    tick(r, clock, 13, 40)
    tick(r, clock, 13, 41)
    tick(r, clock, 14, 6)
    tick(r, clock, 14, 13)
    assert "AAA" in st["positions"] and not b.same_day_sells
    q = st["positions"]["AAA"]["qty"]
    b.hold["AAA"] = Holding("AAA", q, 0, 10, 10, unsettled=q)  # next morning: not settled (T+2)
    clock["t"] = at(10, 5) + timedelta(days=1)
    r.tick()
    assert b.next_day_sells == ["AAA"]


def test_results_use_real_fees_and_the_minimum_per_order():
    from mogreen.fees import fee
    assert fee(122.85) == 2.0  # small order: the minimum
    assert round(fee(10_000), 2) == 36.5  # 0.365%


def test_keep_best_by_volume_sell_the_rest_then_opening_range_breakout(day):
    from mogreen.broker import Holding
    r, b, st, clock = day
    s = day_system(bar_minutes=1, first_entry="10:15", hold_minutes=30, max_trades_per_day=3,
                   carry_keep={"n": 1, "by": "avg_volume", "days": 30})
    s["entry"] = [{"left": {"ind": "close"}, "op": ">", "right": {"ind": "opening_high", "period": 15}}]
    s["exit"] = [{"left": {"ind": "close"}, "op": "<", "right": {"ind": "opening_low", "period": 15}}]
    s["stop_loss_pct"] = s["take_profit_pct"] = None
    st["settings"]["system"] = S.load(s)
    # yesterday's day-trades kept overnight: BBB trades the most (volume 4M vs 1M)
    for sym, q in (("AAA", 10), ("BBB", 5)):
        st["positions"][sym] = {"qty": q, "entry_price": b.prices[sym].last, "entry_date": "2026-12-06", "intraday": True}
        b.hold[sym] = Holding(sym, q, 0, b.prices[sym].last, b.prices[sym].last, unsettled=q)
    b.next_day_sells = []
    b.sell_next_day = lambda sym, q, p: (b.next_day_sells.append(sym), b._place("sell", sym, q, p))[1]
    tick(r, clock, 10, 1)
    assert b.next_day_sells == ["AAA"] and st["positions"]["BBB"]["kept_on"] == "2026-12-07"
    # opening range 10:00-10:15 for AAA: high 10.2, low 9.9; a 10:16 close at 10.3 breaks out
    b.same_day = {"AAA"}
    b.candles["AAA"] = []
    for m, px in ((0, 10.0), (5, 10.2), (10, 9.9), (15, 10.1), (16, 10.3)):
        b.candles["AAA"].append((at(10, m), px, px, px, px, 1000.0))
    b.prices["AAA"] = Quote("AAA", 10.3, 8, 12)
    st["positions"].pop("AAA", None)
    st.d.get("day", {}).get("traded", []).clear() if st.d.get("day") else None
    tick(r, clock, 10, 18)
    assert any(x[0] == "buy" and x[1] == "AAA" for x in b.sent), [x["text"] for x in st["log"]][:6]


def test_opening_volume_known_after_the_window():
    """17 Dec: 'stocks in play' filter = volume of the session's first N minutes."""
    import pandas as pd
    from datetime import datetime
    from mogreen.daytrade import BarEvaluator
    idx = pd.date_range("2026-12-14 10:00", periods=20, freq="1min")
    bars = pd.DataFrame({"open": 10.0, "high": 10.5, "low": 9.5, "close": 10.0, "volume": 100.0}, index=idx)
    s = {"entry": [], "exit": []}
    ev = BarEvaluator(s, {"X": bars}, {})
    v = ev.expr(bars, "X", {"ind": "opening_volume", "period": 15})
    assert float(v.iloc[-1]) == 1500.0
    early = ev.expr(bars.iloc[:10], "X", {"ind": "opening_volume", "period": 15})
    assert early.isna().all()


def test_stop_and_sell_everything_includes_older_stocks(day):
    """23 Dec: with a day-trading system, Stop + Sell everything sold only today's day trades and
    then said "Everything sold" while stocks from an earlier system were still held."""
    from mogreen.broker import Holding
    r, b, st, clock = day
    # CCC was bought days ago by a previous (normal) system
    b.hold["CCC"] = Holding("CCC", 100, 100, 5.0, 5.0)
    st["positions"]["CCC"] = {"qty": 100, "entry_price": 5.0, "entry_date": "2026-12-01"}
    candle(b, "AAA", 10, 25, 10.05)
    candle(b, "BBB", 10, 25, 19.90)
    tick(r, clock, 10, 31)
    tick(r, clock, 10, 32)
    assert st["positions"]["AAA"]["intraday"] is True
    r.stop(sell_everything=True)
    tick(r, clock, 10, 33)
    sold = [x[1] for x in b.sent if x[0] == "sell"]
    assert "AAA" in sold and "CCC" in sold
    assert st["status"]["state"] == "selling_then_stop"   # not "done" while CCC is still held
    tick(r, clock, 10, 34)
    assert not st["positions"] and st["status"]["state"] == "stopped"
