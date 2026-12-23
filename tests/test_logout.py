"""22 Dec: there was no way to log out. Logging out must be refused while the robot runs,
clear the Mo Green account from this PC and, if asked, the broker API key too."""

from mogreen import app as A

from test_robot import FakeBroker


def make(tmp_path, monkeypatch):
    deleted = []
    monkeypatch.setattr(A, "load_secret", lambda n: "key")
    monkeypatch.setattr(A, "delete_secret", lambda n: deleted.append(n))
    a = A.Api(folder=tmp_path, broker_factory=lambda *x, **k: FakeBroker(cash=5000))
    a.profile.update(lang="ar", email="mo@example.com", name="MO", mobile="01000000000",
                     token="t", trading_id="123", went_live=True)
    return a, deleted


def test_refused_while_robot_runs(tmp_path, monkeypatch):
    api, deleted = make(tmp_path, monkeypatch)
    api.st["settings"]["running"] = True
    r = api.logout(True)
    assert r["ok"] is False and "Stop the robot" in r["error"]
    assert api.profile["email"] == "mo@example.com" and not deleted


def test_logout_clears_account_and_key(tmp_path, monkeypatch):
    api, deleted = make(tmp_path, monkeypatch)
    api.st["settings"]["running"] = False
    api.st["status"]["state"] = "stopped"
    assert api.logout(True)["ok"]
    for k in ("token", "email", "name", "mobile", "went_live", "trading_id"):
        assert k not in api.profile
    assert api.profile["lang"] == "ar"          # language kept
    assert deleted == ["api_key"] and api.broker is None
    assert api._state_view()["step"] == "signup"  # back to the account screen


def test_logout_can_keep_the_key(tmp_path, monkeypatch):
    api, deleted = make(tmp_path, monkeypatch)
    api.st["settings"]["running"] = False
    api.st["status"]["state"] = "stopped"
    assert api.logout(False)["ok"]
    assert not deleted and api.profile["trading_id"] == "123" and "email" not in api.profile


def test_after_logout_keeping_key_it_asks_to_log_in(tmp_path, monkeypatch):
    """23 Dec: with the key kept, Log out went to the Start screen, and Start ran the robot logged out."""
    api, deleted = make(tmp_path, monkeypatch)
    api.st["settings"].update(running=False, system={"name": "x"}, limit_egp=5000)
    api.st["status"]["state"] = "stopped"
    assert api.logout(False)["ok"]
    assert api._state_view()["step"] == "signup"
    r = api.go_live()
    assert r["ok"] is False and "Log in" in r["error"]
    assert api.st["settings"]["running"] is False
