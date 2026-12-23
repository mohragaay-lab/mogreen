"""23 Dec: from the demo there was no way back to the real key, and Stop + sell everything
only sold at the next check, so it looked like nothing happened."""

import time

from mogreen import app as A

from test_robot import FakeBroker


def make(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "load_secret", lambda n: "key")
    monkeypatch.setattr(A, "save_secret", lambda n, v: None)
    a = A.Api(folder=tmp_path, broker_factory=lambda *x, **k: FakeBroker(cash=5000))
    a.profile.update(lang="en", email="mo@example.com", token="t", trading_id="demo", paper=False, went_live=True)
    a.st["positions"] = {"DEMOA": {"qty": 10, "entry_price": 30.0}}
    a.st["settings"]["running"] = True
    a.st["status"]["state"] = "running"
    return a


def test_demo_to_real_starts_clean(tmp_path, monkeypatch):
    api = make(tmp_path, monkeypatch)
    assert api.connect("12345", "realkey")["ok"]
    assert api.st["positions"] == {}                       # demo stocks never carry into the real account
    assert api.st["settings"]["running"] is False and api.st["status"]["state"] == "stopped"
    assert api.profile["trading_id"] == "12345" and api.profile["went_live"] is False


def test_same_mode_keeps_positions(tmp_path, monkeypatch):
    api = make(tmp_path, monkeypatch)
    api.profile["trading_id"] = "12345"
    assert api.connect("12345", "newkey")["ok"]
    assert "DEMOA" in api.st["positions"]


def test_stop_and_sell_checks_at_once(tmp_path, monkeypatch):
    api = make(tmp_path, monkeypatch)
    calls = []
    monkeypatch.setattr(api, "_safe_tick", lambda: calls.append(1))
    api.stop(True)
    for _ in range(50):
        if calls:
            break
        time.sleep(0.02)
    assert calls and api._wake.is_set()
