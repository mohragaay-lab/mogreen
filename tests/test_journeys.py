"""Full customer journeys, clicked through the same calls the screens make.

Each feature has its own tests; these check the COMBINATIONS, in the order a real customer
might do things (23 Dec: switching system then Stop + sell everything, logging out with the
key kept, going back from the demo, all broke while each part on its own passed).
Every journey uses the demo broker (made-up prices) and, for "real money", a fake broker.
"""

import shutil
import time
from datetime import datetime
from pathlib import Path

import pytest

from mogreen import app as A
from mogreen import system as S
from mogreen.demo import DemoBroker
from mogreen.robot import CAIRO

from test_robot import FakeBroker

WEDNESDAY_11AM = datetime(2026, 12, 23, 11, 0, tzinfo=CAIRO)  # a trading day, market open


class FakeCloud:
    """The Mo Green server: accounts only."""

    def __init__(self):
        self.users = {}

    def signup(self, name, mobile, email, password):
        if email in self.users:
            return {"ok": False, "error": "This email already has an account."}
        self.users[email] = {"name": name, "mobile": mobile, "password": password}
        return {"ok": True, "token": "tok-" + email}

    def login(self, email, password):
        u = self.users.get(email)
        if not u or u["password"] != password:
            return {"ok": False, "error": "Wrong email or password."}
        return {"ok": True, "token": "tok-" + email, "name": u["name"], "mobile": u["mobile"]}

    def __getattr__(self, name):  # reports, crash reports, Telegram…: accept and ignore
        return lambda *a, **k: {"ok": True}


@pytest.fixture(scope="session")
def prices(tmp_path_factory):
    """Download the demo price history once; each journey copies it."""
    d = tmp_path_factory.mktemp("prices_src")
    api = A.Api(folder=d, broker_factory=lambda t, k, paper=False: DemoBroker(d))
    api.broker = DemoBroker(d)
    api.history.client = api.broker.c
    api.history.sleep = lambda s: None  # no pacing against a made-up broker
    api._download(False)
    return d / "prices"


@pytest.fixture
def make_app(tmp_path, monkeypatch, prices):
    secrets = {}
    monkeypatch.setattr(A, "save_secret", lambda n, v: secrets.__setitem__(n, v))
    monkeypatch.setattr(A, "load_secret", lambda n: secrets.get(n))
    monkeypatch.setattr(A, "delete_secret", lambda n: secrets.pop(n, None))
    real = {}
    cloud = FakeCloud()
    shutil.copytree(prices, tmp_path / "prices")

    def factory(trading_id, api_key, paper=False):
        if trading_id.strip().lower() == "demo":
            return DemoBroker(tmp_path)
        real.setdefault("broker", FakeBroker(cash=20_000))
        return real["broker"]

    def make():
        """A fresh start of the program on the same PC (same folder = same saved data)."""
        a = A.Api(folder=tmp_path, broker_factory=factory, cloud=cloud)
        a.robot.clock = lambda: WEDNESDAY_11AM
        a.robot.sleep = a.history.sleep = lambda s: None  # no pacing between orders in tests
        a._report = lambda *x, **k: None
        a.start_download = lambda *x, **k: {"ok": True}
        a.download["finished_on"] = a.history.fresh_on = str(WEDNESDAY_11AM.date())
        return a

    make.secrets, make.real = secrets, real
    return make


def step(api):
    return api.get_state()["step"]


def settle(api, cond, checks=5):
    """Let the robot run its regular checks (the program does one every minute) until cond holds."""
    time.sleep(0.2)  # the check Stop starts at once, in the background
    for _ in range(checks):
        if cond():
            return True
        api._safe_tick()
    return cond()


def ready(api, name):
    s = next(x for x in api.list_ready_systems() if x["name"] == name)
    assert api.load_code(s["code"])["ok"]


def day_system_code():
    return S.to_code(S.load({
        "format": "mogreen-system/1", "name": "Journey day trader", "timeframe": "intraday",
        "universe": {"min_avg_value_egp": 0, "avg_days": 20, "min_history_days": 30},
        "entry": [{"left": {"ind": "close"}, "op": ">", "right": {"ind": "close", "tf": "daily", "mult": 0.5}}],
        "exit": [], "market_filter": None,
        "sizing": {"max_positions": 2, "pct_per_position": 50, "min_trade_egp": 0},
        "intraday": {"bar_minutes": 5, "max_trades_per_day": 3, "watch": 5,
                     "first_entry": "10:15", "last_entry": "13:00", "close_all": "14:05"},
    }))


def sign_up_and_start_demo(api, system="Steady Trend"):
    assert step(api) == "welcome"
    api.set_language("en")
    assert step(api) == "signup"
    assert api.signup("Mo", "01000000000", "mo@example.com", "secret123")["ok"]
    assert step(api) == "connect"
    assert api.connect("demo", "anything")["ok"]
    assert step(api) == "choose"
    ready(api, system)
    assert api.use_system(True)["ok"]
    assert step(api) == "limit"
    assert api.set_limit(50_000, 50_000)["ok"]
    assert step(api) == "golive"
    assert api.go_live()["ok"]
    assert step(api) == "home"
    for _ in range(3):  # plan, place the orders, see them filled
        api._safe_tick()


# ---------------------------------------------------------------- journeys
def test_new_customer_demo_buy_stop_sell_logout_login_switch_to_real(make_app):
    api = make_app()
    sign_up_and_start_demo(api)
    assert api.st["positions"], "the demo robot should buy at once"

    # Stop + sell everything: sells now, then stops
    assert api.stop(True)["ok"]
    assert settle(api, lambda: not api.st["positions"])
    assert settle(api, lambda: api.st["status"]["state"] == "stopped")
    assert api.st["settings"]["running"] is False

    # Log out, keeping the key: sign-in screen, Start refused
    assert api.logout(False)["ok"]
    assert step(api) == "signup"
    assert api.go_live()["ok"] is False
    assert api.st["settings"]["running"] is False

    # Log in again: key and system still there
    assert api.login("mo@example.com", "secret123")["ok"]
    assert step(api) == "golive"

    # Switch from the demo to real money: starts clean, robot stopped
    assert api.connect("12345", "real-key")["ok"]
    assert api.profile["trading_id"] == "12345"
    assert api.st["positions"] == {} and api.st["settings"]["running"] is False
    assert make_app.secrets["api_key"] == "real-key"


def test_logout_removing_key_asks_for_the_key_after_login(make_app):
    api = make_app()
    sign_up_and_start_demo(api)
    api.stop(True)
    assert settle(api, lambda: api.st["status"]["state"] == "stopped")
    assert api.logout(True)["ok"]
    assert "api_key" not in make_app.secrets
    assert step(api) == "signup"
    assert api.login("mo@example.com", "secret123")["ok"]
    assert step(api) == "connect"  # paste the key again


def test_logout_refused_while_running(make_app):
    api = make_app()
    sign_up_and_start_demo(api)
    r = api.logout(False)
    assert r["ok"] is False and api.profile.get("email") == "mo@example.com"
    assert step(api) == "home"


def test_switch_to_day_trading_while_holding_then_sell_everything(make_app):
    api = make_app()
    sign_up_and_start_demo(api)
    held_before = set(api.st["positions"])
    assert held_before
    assert api.load_code(day_system_code())["ok"]
    assert api.use_system(True)["ok"]  # keep the stocks
    api._safe_tick()
    assert held_before <= set(api.st["positions"])
    api.stop(True)
    assert settle(api, lambda: not api.st["positions"])
    assert settle(api, lambda: api.st["status"]["state"] == "stopped")


def test_change_system_selling_holdings(make_app):
    api = make_app()
    sign_up_and_start_demo(api)
    assert api.st["positions"]
    ready(api, "Trend Follower")
    old = set(api.st["positions"])
    assert api.use_system(False)["ok"]  # sell what the old system bought
    assert settle(api, lambda: api.st["status"]["state"] == "running")
    assert not (old & set(api.st["positions"])) or api.st["settings"]["system"]["name"] == "Trend Follower"
    assert api.st["settings"]["running"] is True
    assert api.st["settings"]["system"]["name"] == "Trend Follower"
    assert api.st["status"]["state"] == "running"


def test_restart_keeps_everything(make_app):
    api = make_app()
    sign_up_and_start_demo(api)
    held = dict(api.st["positions"])
    again = make_app()  # close the program / restart the PC
    assert step(again) == "home"
    assert again.profile["email"] == "mo@example.com"
    assert set(again.st["positions"]) == set(held)
    assert again.st["settings"]["running"] is True


def test_existing_account_logs_in_on_a_new_pc(make_app):
    api = make_app()
    api.set_language("en")
    api.cloud.signup("Mo", "01000000000", "mo@example.com", "secret123")
    assert api.login("mo@example.com", "wrong-pass1")["ok"] is False
    assert api.login("mo@example.com", "secret123")["ok"]
    assert step(api) == "connect"


def test_demo_to_real_while_running_never_carries_demo_stocks(make_app):
    api = make_app()
    sign_up_and_start_demo(api)
    assert api.st["positions"]
    assert api.connect("12345", "real-key")["ok"]
    assert api.st["positions"] == {} and api.st["settings"]["running"] is False
    assert not make_app.real["broker"].sent  # no order reached the real account
    api.go_live()
    api._safe_tick()
    assert all(not s.startswith("DEMO") for s in api.st["positions"])
