"""The "Check everything" button: each problem shows up with the right level, and nothing is traded."""

import json
import pathlib
from datetime import datetime, timedelta, timezone

import pytest

from mogreen import app as A
from mogreen import health
from mogreen.broker import BrokerError, Holding, Quote
from mogreen.robot import CAIRO, Robot

from test_robot import FakeBroker

ROOT = pathlib.Path(__file__).parent.parent
SYSTEM = json.loads((ROOT / "systems" / "trend_follower.json").read_text())
MONDAY_11 = datetime(2026, 12, 14, 11, 0, tzinfo=CAIRO)


class FakeNet:
    def __init__(self, internet=True, server=True, clock_off=0):
        self.internet, self.server, self.clock_off = internet, server, clock_off

    def tcp(self, host, port=443, timeout=5.0):
        return self.server if host == health.BROKER_HOST else self.internet

    def server_time(self, url, timeout=8.0):
        return datetime.now(timezone.utc) - timedelta(seconds=self.clock_off) if self.server else None


class DeviceBroker(FakeBroker):
    def __init__(self, *a, device=None, **k):
        super().__init__(*a, **k)
        self.device = device

    def device_status(self):
        return self.device


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "load_secret", lambda n: "key")
    broker = DeviceBroker(cash=10_000, device={"chip": "present", "key": "created", "status": "enrolled"})
    a = A.Api(folder=tmp_path, broker_factory=lambda *x, **k: broker)
    a.profile.update(trading_id="123", lang="en")
    a.st["settings"].update(system=SYSTEM, limit_egp=10_000, running=True, key_created=str(MONDAY_11.date()))
    a.st["status"].update(state="running", last_check=MONDAY_11.isoformat(timespec="minutes"))
    a.download["finished_on"] = str(MONDAY_11.date())
    a.fake = broker
    return a


def levels(rows):
    return {r["title"]["en"]: r["level"] for r in rows}


def check(api, **net):
    return health.run(api, net=FakeNet(**net), now=MONDAY_11)


def test_all_good(api):
    rows = check(api)
    assert health.summary(rows)["level"] == "ok", [r["title"]["en"] for r in rows if r["level"] != "ok"]
    lv = levels(rows)
    assert lv["This PC is registered for orders"] == "ok"
    assert lv["Market is open"] == "ok"
    assert not api.fake.sent  # a check never places an order


def test_no_internet_vs_broker_down(api):
    assert levels(check(api, internet=False, server=False))["No internet"] == "fail"
    lv = levels(check(api, internet=True, server=False))
    assert lv["Broker's trading server doesn't answer"] == "fail"
    assert lv["Login not checked"] == "info"


def test_wrong_pc_clock(api):
    assert levels(check(api, clock_off=900))["This PC's clock is wrong"] == "fail"
    assert levels(check(api, clock_off=120))["This PC's clock is a little off"] == "warn"


def test_bad_key_and_expiry(api):
    api.fake.cash = lambda: (_ for _ in ()).throw(BrokerError("no", "key"))
    api.st["settings"]["key_created"] = str((MONDAY_11 - timedelta(days=8)).date())
    lv = levels(check(api))
    assert lv["Your API key doesn't work"] == "fail"
    assert lv["API key expired"] == "fail"


def test_chip_rejected_shows_last_error(api):
    api.fake.device = {"chip": "present", "key": "created", "status": "not_enrolled"}
    Robot(api.st, api.fake).alert("device", "red", "Windows needs to confirm this PC for trading.",
                                  "Details: NCryptCreatePersistedKey failed with error 0x80280084")
    rows = check(api)
    r = next(r for r in rows if r["area"] == "pc")
    assert r["level"] == "fail" and "0x80280084" in r["text"]["en"]


def test_no_chip(api):
    api.fake.device = {"chip": "not_found"}
    assert levels(check(api))["No security chip (TPM) on this PC"] == "fail"


def test_unsettled_frozen_and_suspended_stocks(api):
    api.st["positions"] = {"EAST": {"qty": 100, "entry_price": 30, "entry_date": "2026-12-13"},
                           "COMI": {"qty": 50, "entry_price": 80, "entry_date": "2026-12-01"},
                           "ETEL": {"qty": 10, "entry_price": 40, "entry_date": "2026-12-01"}}
    api.fake.hold = {"EAST": Holding("EAST", 100, 0, 30, 31, unsettled=100),
                     "COMI": Holding("COMI", 50, 20, 80, 82, frozen=30),
                     "ETEL": Holding("ETEL", 10, 0, 40, 40, suspended=True)}
    rows = check(api)
    by = {r["title"]["en"]: r for r in rows}
    east = by["EAST: only 0 of 100 shares can be sold now"]
    assert east["level"] == "warn" and "T+1 or T+2" in east["text"]["en"]
    assert "frozen" in by["COMI: only 20 of 50 shares can be sold now"]["text"]["en"]
    assert by["ETEL is suspended by the exchange"]["level"] == "fail"


def test_planned_buy_at_limit_up_and_not_enough_cash(api):
    api.fake._cash = 100
    api.st["plan"] = {"date": str(MONDAY_11.date()), "sells": [], "closed": False,
                      "buys": [{"symbol": "EAST", "signal_close": 30.0, "retry": False}]}
    api.fake.prices["EAST"] = Quote("EAST", 33.0, 27.0, 33.0)
    lv = levels(check(api))
    assert lv["Planned buy EAST: at today's top price limit"] == "warn"
    assert lv["Not enough cash for a new buy"] == "warn"


def test_stuck_order_and_stopped_robot(api):
    api.st["settings"]["running"] = False
    api.st["orders"] = {"a": {"id": "a", "side": "buy", "symbol": "EAST", "qty": 5, "price": 30, "status": "unknown"}}
    lv = levels(check(api))
    assert lv["The robot is stopped"] == "warn"
    assert lv["Buy order for EAST: waiting for the broker's answer"] == "warn"


def test_api_method_in_arabic(api):
    api.profile["lang"] = "ar"
    api.net = FakeNet()
    r = api.health_check()
    assert r["ok"] and r["rows"] and r["summary"]["text"]
    assert any("؀" <= ch <= "ۿ" for ch in r["rows"][0]["title"])
    assert r["report"].startswith("Mo Green")  # the copied report stays in English for support


def test_robot_explains_unsettled_wait(api):
    rb = Robot(api.st, api.fake, clock=lambda: MONDAY_11)
    api.st["positions"] = {"EAST": {"qty": 100, "entry_price": 30, "entry_date": "2026-12-13"}}
    api.st["plan"] = {"date": str(MONDAY_11.date()), "sells": [{"symbol": "EAST", "reason": "sell rule"}],
                      "buys": [], "closed": False}
    api.fake.hold = {"EAST": Holding("EAST", 100, 0, 30, 31, unsettled=100)}
    rb._do_sells()
    rb._do_sells()
    msgs = [x["text"] for x in api.st["log"] if x["text"].startswith("Can't sell EAST")]
    assert len(msgs) == 1 and "T+1/T+2" in msgs[0]
    from mogreen.messages import to_arabic
    assert to_arabic(msgs[0]) != msgs[0]
    assert not api.fake.sent


class FakeCloud:
    def __init__(self):
        self.calls, self.linked, self.reports = [], False, []

    def telegram(self, token, what):
        self.calls.append(what)
        if what == "link":
            return {"ok": True, "url": "https://t.me/MoGreenAlertsBot?start=abc"}
        if what == "info":
            return {"ok": True, "linked": self.linked}
        return {"ok": True}

    def status(self, token, body):
        self.reports.append(body)
        return {"ok": True}


def test_telegram_report_and_connect(api, monkeypatch):
    import webbrowser
    opened = []
    monkeypatch.setattr(webbrowser, "open", lambda u: opened.append(u))
    api.cloud = FakeCloud()
    api.profile["token"] = "t"
    Robot(api.st, api.fake).alert("device", "red", "Windows needs to confirm this PC for trading.", "x")
    api.st["positions"] = {"EAST": {"qty": 30, "entry_price": 30.0, "entry_date": "2026-12-14"}}
    body = api.status_report()
    assert body["alerts_full"][0] == {"key": "device", "level": "red", "title": "Windows needs to confirm this PC for trading.",
                                      "text": "x"}
    assert body["holdings"] == [{"symbol": "EAST", "qty": 30, "entry": 30.0, "last": None}]
    assert body["lang"] == "en" and "api_key" not in json.dumps(body).lower()
    r = api.telegram_connect()
    assert r["ok"] and opened == ["https://t.me/MoGreenAlertsBot?start=abc"]
    api.profile.pop("token")
    assert not api.telegram_info()["ok"]  # needs the online account


def test_home_screen_asks_broker_at_most_every_two_minutes(api):
    calls = []
    real = api.fake.cash
    api.fake.cash = lambda: calls.append(1) or real()
    for _ in range(8):  # two minutes of 15-second refreshes
        assert api.holdings_view()["ok"]
    assert len(calls) == 1


def test_day_trading_rows(api):
    from tests.test_daytrade import day_system
    api.st["settings"]["system"] = day_system()
    lv = levels(check(api))
    assert lv["Day trading: today's stock list not picked yet"] == "info"
    api.st.d["day"] = {"date": str(MONDAY_11.date()), "watch": ["AAA", "BBB"], "buys": 1, "traded": [], "said": []}
    rows = check(api)
    assert levels(rows)["Day trading: following 2 stocks"] == "ok"
    assert health.summary(rows)["level"] == "ok", [r["title"]["en"] for r in rows if r["level"] != "ok"]


def test_stock_kept_by_the_system_is_not_a_warning(api):
    """17 Dec: ACAMD kept by the 'keep the best' rule showed 'only 0 of 119 can be sold now' as a warning."""
    today = str(MONDAY_11.date())
    api.st["positions"] = {"ACAMD": {"qty": 119, "entry_price": 1.67, "entry_date": "2026-12-06",
                                     "intraday": True, "kept_on": today}}
    api.fake.hold = {"ACAMD": Holding("ACAMD", 119, 0, 1.67, 1.67, unsettled=119)}
    rows = check(api)
    r = next(r for r in rows if r["area"] == "stocks" and "ACAMD" in r["title"]["en"])
    assert r["level"] == "ok" and "kept by your system" in r["title"]["en"]
    assert "next session" in r["text"]["en"]
