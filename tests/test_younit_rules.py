"""Mo Green follows younit's documented rules (guides: orders, rate limits, errors, trading setup)."""

from datetime import datetime

from mogreen.broker import BrokerError, EFGBroker, Holding, OrderInfo
from mogreen.robot import CAIRO, Robot, State, fmt_price, round_price

from test_robot import FakeBroker

NOW = datetime(2026, 12, 15, 11, 0, tzinfo=CAIRO)


def test_price_steps_follow_the_egx():
    assert round_price(0.92 * 1.01) == 0.929  # below EGP 2: steps of 0.001
    assert round_price(1.9999) == 1.999
    assert round_price(81.567) == 81.56  # EGP 2 and up: steps of 0.01
    assert fmt_price(0.929) == "0.929" and fmt_price(81.5) == "81.50"


class Rows:
    """A younit Client stand-in for list_orders / order_history."""

    def __init__(self, rows, hist=()):
        self.rows, self.hist, self.calls = rows, list(hist), []

    def list_orders(self):
        self.calls.append("list_orders")
        return self.rows

    def order_history(self):
        self.calls.append("order_history")
        return self.hist

    def get_order(self, *_):  # younit: no status, fails on closed orders. Must never be used.
        raise AssertionError("get_order must not be used for status")


def efg(rows, hist=()):
    b = EFGBroker.__new__(EFGBroker)
    b.c, b.paper, b._symbols = Rows(rows, hist), False, {}
    b._rows, b._rows_at, b._hist, b._hist_at = None, 0.0, None, 0.0
    return b


def test_order_status_comes_from_list_orders():
    b = efg([{"OrderId": 7, "Quantity": 100, "ExecutedQty": 40, "Status": "Partially Filled", "ReuterId": "CRST.CA",
              "OrderTypeName": "Buy", "Price": 0.929, "Average": 0.925}])
    info = b.order(7)
    assert (info.symbol, info.side, info.qty, info.filled, info.status, info.price) == \
        ("CRST", "buy", 100, 40, "partial", 0.925)


def test_closed_order_found_in_history_then_unknown_without_error():
    class H:
        order_id, quantity, status, transaction_type, order_type = 8, 50, "Filled", "Sell", "Limit"
        reuter_id, stock_id, average, price = "COMI.CA", 1, 81.2, 81.0
    b = efg([], [H()])
    i = b.order(8)
    assert (i.status, i.filled, i.side, i.symbol) == ("filled", 50, "sell", "COMI")
    assert b.order(9).status == "unknown"  # never raises


def test_robot_closes_an_order_the_broker_no_longer_lists(tmp_path):
    st = State(tmp_path / "s.json")
    b = FakeBroker(cash=5000)
    rb = Robot(st, b, clock=lambda: NOW)
    st["orders"] = {"a": {"id": "a", "side": "buy", "symbol": "CRST", "qty": 1000, "price": 0.929, "status": "open",
                          "filled": 0, "qty_before": 0, "date": "2026-12-15", "order_id": 55}}
    b.order = lambda oid: OrderInfo(oid, "", "buy", 0, 0, None, "unknown")
    b.hold = {"CRST": Holding("CRST", 1000, 0, 0.929, 0.93, unsettled=1000)}
    rb._sync()
    assert st["orders"]["a"]["status"] == "open"  # one check: wait
    rb._sync()
    assert st["orders"]["a"]["status"] == "filled" and st["positions"]["CRST"]["qty"] == 1000


def test_gateway_block_explains_what_to_do_and_shows_last_try(tmp_path):
    st = State(tmp_path / "s.json")
    rb = Robot(st, FakeBroker(cash=5000), clock=lambda: NOW)
    err = BrokerError("APIError: The API gateway rejected the request: it returned an HTML page instead of JSON "
                      "(support ID 5763572776439183621).", "unreachable")
    rb._handle_error(err)
    assert "unreachable" not in st["alerts"]  # one failure: no alarm
    rb._handle_error(err)
    a = st["alerts"]["unreachable"]
    assert "another device" in a["text"] and "VPN" not in a["text"]
    assert "5763572776439183621" in a["text"] and "Last try 11:00" in a["text"]
    assert st["status"]["needs_login"] is True  # 17 Dec: the broker allows one login; Mo Green must log in again


def test_account_registered_elsewhere_says_how_to_fix(tmp_path):
    st = State(tmp_path / "s.json")
    rb = Robot(st, FakeBroker(cash=5000), clock=lambda: NOW)
    rb._handle_error(BrokerError("The user already has a device enrolled", "device"))
    assert "revoke the old PC" in st["alerts"]["device"]["text"]


def test_t0_sell_executed_but_active_in_history():
    """16 Dec: executed same-day sells: not in the live list, "Active" in history, with an average price."""
    class H:
        order_id, quantity, status, transaction_type, order_type = 59747784, 88, "Active", "Sell", "Limit"
        reuter_id, stock_id, average, price, is_rejected = "MPCO.CA", 1397, 2.23, 2.22, False
    i = efg([], [H()]).order(59747784)
    assert (i.status, i.filled, i.price, i.side) == ("filled", 88, 2.23, "sell")

    class W(H):
        average = 0  # really still waiting
    assert efg([], [W()]).order(59747784).status == "open"


def test_bigger_price_step_tried_when_tick_policy_refuses(tmp_path):
    """16 Dec: ACAMD buy at 1.678 refused: 'Order Price Dosenot Apply Tick Policy'."""
    st = State(tmp_path / "s.json")
    b = FakeBroker(cash=5000)
    tried = []

    def buy(s, q, p):
        tried.append(p)
        if round(p * 100) != p * 100:  # this stock only takes 0.01 steps
            raise BrokerError("Price step not accepted: Order Price Dosenot Apply Tick Policy", "invalid")
        return 1
    b.buy_limit = buy
    rb = Robot(st, b, clock=lambda: NOW, sleep=lambda s: None)
    rb._send("buy", "ACAMD", 119, 1.678, "test")
    assert tried == [1.678, 1.675, 1.67]
    assert [o for o in st["orders"].values()][0]["status"] == "open"


def test_bad_request_is_a_refusal_not_a_lost_connection():
    from younit import exceptions as E
    err = EFGBroker._wrap(E.BadRequest("Some other refusal") if True else None)
    assert err.kind == "rejected"


def test_lost_answer_order_found_in_history_not_marked_failed(tmp_path):
    """Connection dropped while sending; the buy executed at once and the account list is still late."""
    st = State(tmp_path / "s.json")
    b = FakeBroker(cash=5000)
    rb = Robot(st, b, clock=lambda: NOW)
    st["orders"] = {"a": {"id": "a", "side": "buy", "symbol": "HRHO", "qty": 7, "price": 25.0, "status": "unknown",
                          "filled": 0, "qty_before": 0, "date": "2026-12-15", "order_id": None}}
    b.hold = {}  # account list late
    done = OrderInfo(901, "HRHO", "buy", 7, 7, 24.9, "filled")
    b.find_order = lambda sym, side, qty: done
    b.order = lambda oid: done
    rb._sync()
    assert st["orders"]["a"]["order_id"] == 901
    rb._sync()
    assert st["orders"]["a"]["status"] == "filled" and st["positions"]["HRHO"]["qty"] == 7


def test_sale_result_uses_the_brokers_own_amounts(tmp_path):
    """16 Dec: COMI 1 share bought 123.15, sold 122.85, broker paid 120.666 after fees."""
    st = State(tmp_path / "s.json")
    rb = Robot(st, FakeBroker(cash=5000), clock=lambda: NOW)
    buy = {"id": "b", "side": "buy", "symbol": "COMI", "qty": 1, "price": 123.79, "filled": 0, "amount": 125.5}
    rb._apply_fill(buy, 1, 123.15)
    sell = {"id": "s", "side": "sell", "symbol": "COMI", "qty": 1, "price": 122.38, "filled": 0, "amount": 120.666}
    rb._apply_fill(sell, 1, 122.85)
    assert round(st.d["realized"]["today"], 2) == round(120.666 - 125.5, 2)


def test_limit_follows_real_profit_and_loss(tmp_path):
    st = State(tmp_path / "s.json")
    st["settings"]["limit_egp"] = 1000.0
    rb = Robot(st, FakeBroker(cash=5000), clock=lambda: NOW)
    rb._apply_fill({"id": "b", "side": "buy", "symbol": "COMI", "qty": 1, "price": 100, "filled": 0, "amount": 102.0}, 1, 100)
    rb._apply_fill({"id": "s", "side": "sell", "symbol": "COMI", "qty": 1, "price": 120, "filled": 0, "amount": 118.0}, 1, 120)
    assert st["settings"]["limit_egp"] == 1016.0  # +16 real profit after fees
    rb._apply_fill({"id": "b2", "side": "buy", "symbol": "COMI", "qty": 1, "price": 100, "filled": 0, "amount": 102.0}, 1, 100)
    rb._apply_fill({"id": "s2", "side": "sell", "symbol": "COMI", "qty": 1, "price": 90, "filled": 0, "amount": 88.0}, 1, 90)
    assert st["settings"]["limit_egp"] == 1002.0  # −14 real loss
