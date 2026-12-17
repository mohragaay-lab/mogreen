"""17 Dec: the broker allows one login per account. Logging in on the broker's app ended Mo Green's
login; retrying with the same login never worked. Mo Green must log in again by itself."""

from mogreen import app as A
from mogreen.broker import BrokerError

from test_robot import FakeBroker


def make(tmp_path, monkeypatch, factory):
    monkeypatch.setattr(A, "load_secret", lambda n: "key")
    a = A.Api(folder=tmp_path, broker_factory=factory)
    a.profile.update(trading_id="123", lang="en")
    return a


def test_logs_in_again_at_most_every_5_minutes(tmp_path, monkeypatch):
    made = []

    def factory(*a, **k):
        made.append(1)
        return FakeBroker(cash=5000)

    api = make(tmp_path, monkeypatch, factory)
    assert api._connect_saved() and len(made) == 1
    api.st["status"].update(pause="unreachable", needs_login=True)
    clock = [1000.0]
    monkeypatch.setattr(A.time, "time", lambda: clock[0])
    api._maybe_relogin()
    assert api.broker is None
    assert api._connect_saved() and len(made) == 2  # a fresh login
    api._maybe_relogin()
    assert api.broker is not None  # not again within 5 minutes
    clock[0] += 301
    api._maybe_relogin()
    assert api.broker is None


def test_no_relogin_for_other_problems(tmp_path, monkeypatch):
    api = make(tmp_path, monkeypatch, lambda *a, **k: FakeBroker(cash=5000))
    api._connect_saved()
    api.st["status"].update(pause="unreachable")  # e.g. internet down: no login problem
    api._maybe_relogin()
    assert api.broker is not None


def test_failed_login_shows_on_screen_in_market_hours(tmp_path, monkeypatch):
    def factory(*a, **k):
        raise BrokerError("APIError: Request Rejected (support ID 123456789)", "unreachable")

    api = make(tmp_path, monkeypatch, factory)
    api.st["settings"]["running"] = True
    from datetime import datetime
    from mogreen.robot import CAIRO
    monkeypatch.setattr(A, "now_cairo", lambda: datetime(2026, 12, 14, 11, 0, tzinfo=CAIRO))
    api._safe_tick()
    api._safe_tick()
    assert "unreachable" in api.st["alerts"]
    assert "another device" in api.st["alerts"]["unreachable"]["text"]


def test_any_money_limit_above_zero(tmp_path, monkeypatch):
    """17 Dec: after a EGP 83 loss MO couldn't set EGP 917: the old EGP 1,000 minimum blocked it."""
    api = make(tmp_path, monkeypatch, lambda *a, **k: FakeBroker(cash=5000))
    assert api.set_limit(917, 917)["ok"]
    assert api.st["settings"]["limit_egp"] == 917
    assert not api.set_limit(0, 0)["ok"]
