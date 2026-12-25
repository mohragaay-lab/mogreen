import json
from datetime import datetime

from mogreen import updater as U
from mogreen.app import Api
from mogreen.robot import State


def test_versions():
    assert U.newer("1.0.12", "1.0.9")
    assert not U.newer("1.0.9", "1.0.9")
    assert not U.newer("1.0.12", "dev")  # running from source: never offer updates
    assert U.parse("v1.0.3") == (1, 0, 3)


def test_market_hours_block_installs():
    assert U.market_busy(datetime(2026, 12, 13, 11, 0))      # Sunday 11:00
    assert not U.market_busy(datetime(2026, 12, 13, 15, 0))  # Sunday 15:00
    assert not U.market_busy(datetime(2026, 12, 11, 11, 0))  # Friday


def test_install_waits_for_market_close(monkeypatch):
    rel = {"tag_name": "v1.0.50", "assets": [{"name": "MoGreen.exe", "browser_download_url": "u", "size": 1}]}
    up = U.Updater("/tmp", clock=lambda: datetime(2026, 12, 13, 11, 0), fetch=lambda url, timeout=15: json.dumps(rel).encode())
    monkeypatch.setattr(U, "VERSION", "1.0.10")
    monkeypatch.setattr(U, "is_exe", lambda: True)
    up.check(force=True)
    v = up.view()
    assert v["available"] and v["latest"] == "1.0.50" and v["busy"]
    quit_called = []
    r = up.request_install(lambda: quit_called.append(1))
    assert r == {"ok": True, "later": True} and up.wanted and not quit_called
    assert not up.due()  # still market hours
    up.clock = lambda: datetime(2026, 12, 13, 15, 0)
    assert up.due()


def test_source_install_points_to_website(monkeypatch):
    rel = {"tag_name": "v1.0.50", "assets": []}
    up = U.Updater("/tmp", clock=lambda: datetime(2026, 12, 13, 16, 0), fetch=lambda url, timeout=15: json.dumps(rel).encode())
    monkeypatch.setattr(U, "VERSION", "1.0.10")
    up.check(force=True)
    assert "website" in up.request_install(lambda: None)["error"]


def test_old_memory_file_still_loads(tmp_path):
    # A state file from an older version, missing newer settings and status fields.
    old = {"settings": {"limit_egp": 5000, "system": None, "running": True},
           "status": {"state": "running"}, "positions": {"COMI": {"qty": 10, "entry_price": 80, "entry_date": "2026-12-01"}},
           "orders": {}, "log": [], "alerts": {}}
    (tmp_path / "state.json").write_text(json.dumps(old))
    st = State(tmp_path / "state.json")
    assert st["settings"]["limit_egp"] == 5000 and st["settings"]["commission_pct"] == 0.365 and st["settings"]["min_fee_egp"] == 2.0
    assert st["status"]["pause"] is None and st["status"]["fails"] == 0
    assert st["positions"]["COMI"]["qty"] == 10


def test_status_report_money_and_trades_but_no_key(tmp_path):
    from mogreen.robot import Robot
    api = Api(folder=tmp_path)
    api.profile.update(trading_id="1234", paper=False)
    api.st["settings"]["limit_egp"] = 10000
    api.st["settings"]["system"] = {"name": "Trend Follower"}
    r = Robot(api.st, None)
    rec = {"id": "ab12", "side": "buy", "symbol": "COMI", "qty": 10, "price": 80.0, "filled": 0}
    r._apply_fill(rec, 10, 80.0)
    rep = api.status_report()
    assert rep["mode"] == "real" and rep["money"]["limit"] == 10000 and rep["money"]["invested"] == 800
    assert rep["trades"][0]["symbol"] == "COMI" and rep["trades"][0]["qty"] == 10 and rep["trades"][0]["uid"] == "ab12-10"
    assert "1234" not in json.dumps(rep)  # trading ID / key never sent


def test_monthly_saving_backtest_and_benchmark():
    import numpy as np, pandas as pd
    from mogreen.backtest import run, buy_and_hold
    from mogreen import system as S
    idx = pd.bdate_range("2023-01-02", periods=300)
    data = {}
    for k in range(6):
        c = 50 * np.exp(np.cumsum(np.full(300, 0.002 + k * 0.0005)))
        data[f"S{k}"] = pd.DataFrame({"open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": 2e6}, index=idx)
    sysd = json.loads(open("systems/trend_follower.json").read())
    r0 = run(sysd, data, capital=10000)
    r1 = run(sysd, data, capital=10000, monthly_add=1000)
    months = len({(d.year, d.month) for d in r1.equity.index}) - 1
    assert r1.stats["put_in"] == 10000 + 1000 * months
    assert r0.stats["put_in"] == 10000 and r1.stats["final"] > r0.stats["final"]
    b = buy_and_hold(data["S0"], r1.equity.index, 10000, 1000)
    assert b.iloc[-1] > 10000 + 1000 * months  # rising prices: worth more than put in


def test_intraday_recorder(tmp_path):
    from datetime import date, datetime
    from types import SimpleNamespace as NS
    from mogreen import intraday
    class C:
        def list_same_day_eligible(self): return [NS(symbol="COMI"), NS(symbol="ETEL")]
        def today_candles(self, sym, minutes=1, timeout=8):
            return [NS(timestamp=datetime(2026, 12, 13, 10, m), open=1, high=2, low=1, close=1.5, volume=100) for m in range(3)]
    assert intraday.eligible(C(), ["ETEL", "HRHO", "COMI"]) == ["ETEL", "COMI"]
    assert intraday.due(datetime(2026, 12, 13, 14, 45), tmp_path)
    assert not intraday.due(datetime(2026, 12, 13, 12, 0), tmp_path)
    assert intraday.record_day(C(), ["COMI"], tmp_path, date(2026, 12, 13), sleep=lambda s: None) == 1
    assert not intraday.due(datetime(2026, 12, 13, 15, 0), tmp_path)
    assert intraday.days_recorded(tmp_path) == 1


def test_intraday_recorder_retries_a_slow_stock(tmp_path):
    from datetime import date, datetime
    from types import SimpleNamespace as NS
    from mogreen import intraday
    calls = []
    class C:
        def today_candles(self, sym, minutes=1, timeout=8):
            calls.append(sym)
            if sym == "SLOW" and calls.count("SLOW") == 1:
                raise TimeoutError("slow")
            return [NS(timestamp=datetime(2026, 12, 13, 10, 1), open=1, high=2, low=1, close=1.5, volume=100)]
    assert intraday.record_day(C(), ["SLOW", "COMI"], tmp_path, date(2026, 12, 13), sleep=lambda s: None) == 2


def test_empty_price_file_is_ignored(tmp_path):
    from mogreen.data import History
    h = History(tmp_path)
    (tmp_path / "EGX30.csv").write_text("")
    (tmp_path / "BAD.csv").write_text("date\n2026-01-01\n")
    assert h.load("EGX30").empty and h.load("BAD").empty
    assert h.load_all(["EGX30", "BAD"]) == {}


def test_hidden_robot_errors_are_shown(tmp_path):
    api = Api(folder=tmp_path)
    api._connect_saved = lambda: True
    def boom():
        raise TypeError("bad thing")
    api.robot.tick = boom
    api._safe_tick()
    assert "crash" in api.st["alerts"] and "TypeError" in api.st["alerts"]["crash"]["text"]
    assert api.st["log"][0]["text"].startswith("Problem: TypeError: bad thing")
    assert (tmp_path / "errors.log").read_text().count("bad thing") >= 1
    api.robot.tick = lambda: None
    api._safe_tick()
    assert "crash" not in api.st["alerts"]


def test_new_version_starts_with_a_clean_environment(monkeypatch):
    from mogreen import updater as U
    monkeypatch.setenv("_MEIPASS2", r"C:\Temp\_MEI123")
    monkeypatch.setenv("_PYI_APPLICATION_HOME_DIR", r"C:\Temp\_MEI123")
    monkeypatch.setenv("PATH", "x")
    env = U.clean_env()
    assert "_MEIPASS2" not in env and "_PYI_APPLICATION_HOME_DIR" not in env
    assert env["PATH"] == "x" and env["PYINSTALLER_RESET_ENVIRONMENT"] == "1"


def test_falls_back_to_the_releases_page(monkeypatch):
    """23 Dec: one PC never showed an update. If the API answer fails, read the releases page."""
    def broken(url, timeout=15):
        raise OSError("api blocked")
    up = U.Updater("/tmp", clock=lambda: datetime(2026, 12, 13, 16, 0), fetch=broken)
    monkeypatch.setattr(U, "VERSION", "1.0.10")
    monkeypatch.setattr(up, "_latest_from_page", lambda: "99.0.0")
    up.check(force=True)
    assert up.view()["available"] and up.latest["url"].endswith("/v99.0.0/MoGreen.exe")
    assert up.check_error is None


def test_server_tells_about_new_version_when_github_check_failed(tmp_path):
    from mogreen import updater as U
    from datetime import datetime
    def broken(url, timeout=15):
        raise OSError("blocked")
    u = U.Updater(tmp_path, lambda: datetime(2026, 12, 25, 10, 0), fetch=broken)
    u._latest_from_page = lambda: (_ for _ in ()).throw(OSError("blocked"))
    old = U.VERSION
    U.VERSION = "1.0.68"
    try:
        u.check(force=True)
        assert not u.view()["available"]
        u.heard("1.0.69")
        v = u.view()
        assert v["available"] and v["latest"] == "1.0.69"
        assert u.latest["url"].endswith("/v1.0.69/MoGreen.exe")
        u.heard("1.0.67")  # an older answer never replaces a newer one
        assert u.view()["latest"] == "1.0.69"
        u.heard("garbage")
        assert u.view()["latest"] == "1.0.69"
    finally:
        U.VERSION = old


def test_checks_every_15_minutes():
    from mogreen import updater as U
    assert U.CHECK_EVERY <= 900
