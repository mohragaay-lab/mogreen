"""Mo Green desktop program: the bridge between the screens (ui/index.html) and the robot.

Every public method of `Api` can be called from the screens with
`await window.pywebview.api.<name>(...)`. Methods return plain dicts.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
import traceback

import pandas as pd
from datetime import date
from pathlib import Path

from . import system as S
from .backtest import buy_and_hold, run as run_backtest
from .broker import BrokerError, EFGBroker
from .data import History, liquid_symbols
from .messages import _reason, to_arabic
from .system import is_intraday
from .robot import Robot, State, is_trading_day, now_cairo
from .updater import Updater
from . import crashreport, intraday

APP_NAME = "Mo Green"
from .version import VERSION
CLOUD_URL = os.environ.get("MOGREEN_CLOUD", "https://mogreen-api.mogreen.workers.dev")
TICK_SECONDS = 300  # check every 5 minutes
KEYRING_SERVICE = "MoGreen"


def app_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
    d = base / "MoGreen"
    d.mkdir(parents=True, exist_ok=True)
    return d


def resource(rel: str) -> Path:
    """Files shipped with the program (works inside the packaged .exe too)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / rel


def ready_systems() -> list[dict]:
    out = []
    for f in sorted((resource("systems")).glob("*.json")):
        out.append(S.load(json.loads(f.read_text(encoding="utf-8"))))
    return out


# ----------------------------------------------------------------- secrets
def save_secret(name: str, value: str) -> None:
    import keyring  # Windows Credential Manager: the key never leaves this computer

    keyring.set_password(KEYRING_SERVICE, name, value)


def delete_secret(name: str) -> None:
    try:
        import keyring

        keyring.delete_password(KEYRING_SERVICE, name)
    except Exception:  # noqa: BLE001  (nothing saved, or no keyring)
        pass


def load_secret(name: str) -> str | None:
    try:
        import keyring

        return keyring.get_password(KEYRING_SERVICE, name)
    except Exception:  # noqa: BLE001
        return None


_WATCH = {"file": None}


def watchdog_arm(folder: Path, seconds: int = 180) -> None:
    """If one check takes longer than `seconds`, write where every part of Mo Green is stuck to
    errors.log (works even when Python itself is frozen), so the problem can be found."""
    import faulthandler

    try:
        if _WATCH["file"] is None:
            _WATCH["file"] = open(Path(folder) / "errors.log", "a", encoding="utf-8")
        f = _WATCH["file"]
        faulthandler.dump_traceback_later(seconds, repeat=True, file=f)
    except Exception:  # noqa: BLE001
        pass


def watchdog_disarm() -> None:
    import faulthandler

    try:
        faulthandler.cancel_dump_traceback_later()
    except Exception:  # noqa: BLE001
        pass


class Api:
    def __init__(self, folder: Path | None = None, broker_factory=EFGBroker, cloud=None):
        self.dir = folder or app_dir()
        self.st = State(self.dir / "state.json")
        self.profile_path = self.dir / "profile.json"
        self.profile = json.loads(self.profile_path.read_text("utf-8")) if self.profile_path.exists() else {}
        self.history = History(self.dir / "prices")
        self.broker_factory = broker_factory
        self.cloud = cloud
        self.broker = None
        self.robot = Robot(self.st, None, self.history)
        self.lock = threading.RLock()
        self._connect_lock = threading.Lock()
        self._wake = threading.Event()  # set to run the next check now (e.g. after Start)
        self.download = {"running": False, "done": 0, "total": 0, "error": None, "finished_on": None}
        self.draft_system = None
        self.window = None
        self.quit_app = lambda: None  # set by main.py
        self.updater = Updater(self.dir, now_cairo)
        self._reported_at = 0.0
        self._last_holdings = None  # (time, numbers) from the home screen, reused in reports

    # ------------------------------------------------------------ helpers
    def _save_profile(self) -> None:
        self.profile_path.write_text(json.dumps(self.profile, indent=1), "utf-8")

    def _ok(self, **kw) -> dict:
        return {"ok": True, **kw}

    def _err(self, msg: str, **kw) -> dict:
        return {"ok": False, "error": msg, **kw}

    def _connect_saved(self) -> bool:
        if self.broker is not None:
            return True
        tid, key = self.profile.get("trading_id"), load_secret("api_key")
        if not (tid and key):
            return False
        if not self._connect_lock.acquire(timeout=1):
            return False  # another part of Mo Green is connecting right now
        try:
            if self.broker is not None:
                return True
            self.broker = self.broker_factory(tid, key, paper=self.profile.get("paper", False))
            self.robot.b = self.broker
            self.history.client = self.broker.c if hasattr(self.broker, "c") else None
            return True
        except BrokerError as exc:
            self._connect_error = exc
            return False
        finally:
            self._connect_lock.release()

    # ------------------------------------------------------------ onboarding
    def get_state(self) -> dict:
        """Everything the screens need, in one call. Never waits long for the robot: if it is busy
        (e.g. a slow broker), the screen shows the last saved state instead of freezing."""
        got = self.lock.acquire(timeout=3)
        try:
            return self._state_view()
        finally:
            if got:
                self.lock.release()

    def _state_view(self) -> dict:
        if True:
            st = self.st.d
            step = "welcome"
            if self.profile.get("lang"):
                step = "signup"
            if self.profile.get("email"):
                step = "connect"
            if self.profile.get("trading_id"):
                step = "choose"
                # 23 Dec: after "Log out + remove key" and logging in, it skipped to Start with no key.
                if st["settings"]["system"]:
                    step = "limit" if not st["settings"]["limit_egp"] else "golive"
            robot_on = st["settings"]["running"] or st["status"]["state"] != "stopped"
            if robot_on or self.profile.get("went_live"):
                step = "home"
            if not self.profile.get("email") and not robot_on:
                # 23 Dec: after Log out (key kept) it jumped to the Start screen. Logged out = sign in first.
                step = "signup" if self.profile.get("lang") else "welcome"
            ar = self.profile.get("lang") == "ar"
            tr = to_arabic if ar else (lambda x: x)
            alerts = [{**a, "title": tr(a["title"]), "text": tr(a["text"])} for a in st["alerts"].values()]
            log = [{**x, "text": tr(x["text"])} for x in st["log"][:60]]
            positions = []
            for sym, p in st["positions"].items():
                positions.append({"symbol": sym, **p})
            return {
                "step": step, "version": VERSION, "profile": {k: v for k, v in self.profile.items() if k != "token"},
                "settings": {k: v for k, v in st["settings"].items()}, "status": st["status"],
                "alerts": alerts, "alert_keys": list(st["alerts"].keys()),
                "log": log, "positions": positions, "plan": st["plan"],
                "download": self.download, "now": now_cairo().isoformat(timespec="minutes"),
                "update": self.updater.view(), "sub": self.sub_info(),
            }

    def set_language(self, lang: str) -> dict:
        self.profile["lang"] = "ar" if lang == "ar" else "en"
        self._save_profile()
        return self._ok()

    def signup(self, name: str, mobile: str, email: str, password: str) -> dict:
        name, email, mobile = name.strip(), email.strip().lower(), mobile.strip()
        if not name or "@" not in email or len(mobile) < 10:
            return self._err("Please fill in your name, a valid email and your mobile number.")
        if len(password) < 8 or not any(c.isdigit() for c in password):
            return self._err("Use at least 8 characters, with at least one number.")
        if self.cloud:
            r = self.cloud.signup(name, mobile, email, password)
            if not r.get("ok"):
                return r
            self.profile["token"] = r.get("token")
        self.profile.update(name=name, mobile=mobile, email=email)
        self._save_profile()
        return self._ok()

    def login(self, email: str, password: str) -> dict:
        if not self.cloud:  # accounts are only on this PC for now
            if self.profile.get("email") == email.strip().lower():
                return self._ok()
            return self._err("No account with this email on this PC yet. Choose \"I'm new\".")
        r = self.cloud.login(email.strip().lower(), password)
        if not r.get("ok"):
            return r
        self.profile.update(email=email.strip().lower(), name=r.get("name", ""),
                            mobile=r.get("mobile", ""), token=r.get("token"))
        self.profile.pop("sub", None)  # another account's subscription must never carry over
        self._save_profile()
        threading.Thread(target=self.refresh_sub, daemon=True).start()
        return self._ok()

    def logout(self, remove_key: bool = False) -> dict:
        """Log out of the Mo Green account on this PC. Refused while the robot runs, so nothing is left half-managed."""
        st = self.st.d
        if st["settings"]["running"] or st["status"].get("state") not in (None, "stopped"):
            return self._err("Stop the robot first. Mo Green won't log out while the robot is running.")
        for k in ("token", "email", "name", "mobile", "went_live", "sub"):
            self.profile.pop(k, None)
        if remove_key:
            delete_secret("api_key")
            self.profile.pop("trading_id", None)
            with self.lock:
                self.broker = None
        self._save_profile()
        return self._ok()

    def connect(self, trading_id: str, api_key: str, paper: bool = False) -> dict:
        trading_id, api_key = trading_id.strip(), "".join(api_key.split())
        if not trading_id or not api_key:
            return self._err("Paste both your Trading ID and your API key.")
        try:
            b = self.broker_factory(trading_id, api_key, paper=paper)
            cash = b.cash()
        except BrokerError as exc:
            if exc.kind == "key":
                return self._err("That key didn't work. Check you copied the whole key, with no spaces.")
            return self._err("Couldn't reach your broker. Check your internet and try again.")
        save_secret("api_key", api_key)
        def mode(tid, pap):
            return "demo" if tid.strip().lower() == "demo" else "practice" if pap else "real"
        old_tid = self.profile.get("trading_id")
        if old_tid and mode(old_tid, self.profile.get("paper", False)) != mode(trading_id, paper):
            # Switching between demo, practice and real money: start clean, robot stopped.
            # (23 Dec: from demo there was no way back, and demo stocks must never carry into a real account.)
            # Switching between practice and real money: start clean, robot stopped.
            self.st["positions"], self.st["orders"], self.st.d["plan"], self.st["carry_buys"] = {}, {}, None, []
            self.st["settings"]["running"] = False
            self.st["status"].update(state="stopped", pause=None)
            self.st["alerts"].clear()
            m = mode(trading_id, paper)
            self.robot.log("Switched to the demo (made-up prices)." if m == "demo" else
                           "Switched to practice mode." if m == "practice" else "Switched to real trading.")
            self.profile["went_live"] = False
        self.profile.update(trading_id=trading_id, paper=bool(paper))
        self._save_profile()
        self.broker = b
        self.robot.b = b
        self.history.client = getattr(b, "c", None)
        self.robot.set_key(date.today())
        self.start_download()
        return self._ok(cash=cash, broker=getattr(b, "name", "Broker"), paper=bool(paper))

    def update_key(self, api_key: str) -> dict:
        tid = self.profile.get("trading_id", "")
        r = self.connect(tid, api_key, self.profile.get("paper", False))
        if r.get("ok"):
            self.robot.log("API key renewed.")
            self.st.save()
        return r

    # ------------------------------------------------------------ price history
    def start_download(self, full: bool = False) -> dict:
        if self.download["running"]:
            return self._ok()
        threading.Thread(target=self._download, args=(full,), daemon=True).start()
        return self._ok()

    def _download(self, full: bool) -> None:
        d = self.download
        d.update(running=True, done=0, error=None)
        try:
            syms = self.history.universe()
            have = self.history.load_all(syms)
            first_time = len(have) < len(syms) * 0.8
            if first_time or full or date.today().weekday() == 4:  # all stocks on Fridays
                todo = syms
            else:
                sys_ = self.st["settings"]["system"]
                min_val = sys_["universe"]["min_avg_value_egp"] if sys_ else 10_000_000
                todo = sorted(set(liquid_symbols(have, min_val)) | set(self.st["positions"]))
            extra = []
            if self.st["settings"]["system"] and self.st["settings"]["system"].get("market_filter"):
                extra = [self.st["settings"]["system"]["market_filter"]["symbol"]]
            extra += [b for b in self.BENCHMARKS if b not in extra]
            todo = todo + extra
            d["total"] = len(todo)
            for s in todo:
                try:
                    self.history.update(s)
                except BrokerError:
                    raise
                except Exception:  # noqa: BLE001  one bad stock shouldn't stop the rest
                    pass
                d["done"] += 1
            d["finished_on"] = str(date.today())
            self.history.fresh_on = d["finished_on"]
        except Exception:  # noqa: BLE001
            d["error"] = "Couldn't download prices. It will try again soon."
            traceback.print_exc()
        finally:
            d["running"] = False

    # ------------------------------------------------------------ systems
    def list_ready_systems(self) -> list[dict]:
        return [{"name": s["name"], "description": s["description"], "code": S.to_code(s)} for s in ready_systems()]

    def load_code(self, code: str) -> dict:
        try:
            s = S.from_code(code)
        except S.SystemError_ as exc:
            return self._err(str(exc))
        self.draft_system = s
        return self._ok(name=s["name"], rules=S.describe(s), code=S.to_code(s))

    def load_file(self) -> dict:
        import webview

        paths = self.window.create_file_dialog(webview.OPEN_DIALOG, file_types=("Mo Green system (*.mogreen)",))
        if not paths:
            return self._err("No file chosen.")
        try:
            s = S.load(Path(paths[0]).read_text("utf-8"))
        except (S.SystemError_, OSError) as exc:
            return self._err(str(exc))
        self.draft_system = s
        return self._ok(name=s["name"], rules=S.describe(s), code=S.to_code(s))

    def save_file(self) -> dict:
        import webview

        if not self.draft_system and not self.st["settings"]["system"]:
            return self._err("No system to save.")
        s = self.draft_system or self.st["settings"]["system"]
        p = self.window.create_file_dialog(webview.SAVE_DIALOG, save_filename=f"{s['name']}.mogreen")
        if not p:
            return self._err("Not saved.")
        Path(p if isinstance(p, str) else p[0]).write_text(json.dumps(s, indent=1), "utf-8")
        return self._ok()

    BENCHMARKS = ("EGX30ETF", "EGX30")

    def backtest(self, start: str = "2018-01-01", capital: float = 10000.0, monthly: float = 0.0,
                 which: str = "draft") -> dict:
        """Test a system on past prices: start date, starting money and money added every month."""
        s = self.draft_system if which == "draft" else self.st["settings"]["system"]
        if not s:
            return self._err("Choose a system first.")
        if is_intraday(s):
            return self._err("Day-trading systems can't be tested on past days yet: the broker has no minute-by-minute "
                             "price history. Mo Green is recording it every day for later. Start with a small limit "
                             "and watch the first sessions.")
        try:
            capital, monthly = float(capital), float(monthly or 0)
        except (TypeError, ValueError):
            return self._err("Type the amounts as numbers.")
        if not 1000 <= capital <= 100_000_000:
            return self._err("Start with between EGP 1,000 and EGP 100,000,000.")
        if not 0 <= monthly <= 10_000_000:
            return self._err("The monthly amount must be between 0 and EGP 10,000,000.")
        if self.download["running"] or not self.download.get("finished_on"):
            if not list(self.history.folder.glob("*.csv")):
                return self._err("Still downloading prices. The test runs as soon as they're ready.", waiting=True)
        syms = self.history.universe() if self.history.client else [p.stem for p in self.history.folder.glob("*.csv") if not p.stem.startswith("_")]
        skip = set(self.BENCHMARKS)
        if s.get("market_filter"):
            skip.add(s["market_filter"]["symbol"])
        data = self.history.load_all([x for x in syms if x not in skip])
        market = None
        if s.get("market_filter"):
            m = self.history.load(s["market_filter"]["symbol"])
            market = m if len(m) else None
        r = run_backtest(s, data, market, capital=capital, commission_pct=self.st["settings"]["commission_pct"],
                         start=start, monthly_add=monthly, min_fee=self.st["settings"].get("min_fee_egp", 2.0))
        eq = r.equity
        if eq.empty:
            return self._err("No prices for that period yet. Try a later start year.")
        bench_name, bench = None, None
        for b in self.BENCHMARKS:
            px = self.history.load(b)
            if len(px) >= 200 and px.index[0] <= eq.index[0] + pd.Timedelta(days=10):
                bench_name, bench = b, buy_and_hold(px, eq.index, capital, monthly, self.st["settings"]["commission_pct"],
                                                         self.st["settings"].get("min_fee_egp", 2.0))
                break
        step = max(1, len(eq) // 200)
        idx = eq.index[::step].append(eq.index[-1:]).unique()
        curve = [[str(d.date()), round(float(eq[d]), 2), round(float(r.put_in[d]), 2),
                  (round(float(bench[d]), 2) if bench is not None and bench[d] == bench[d] else None)] for d in idx]
        st = dict(r.stats)
        if which == "draft":
            self._draft_test = {k: st.get(k) for k in ("start", "end", "put_in", "final", "profit_pct", "cagr_pct",
                                                       "max_drawdown_pct", "trades", "win_rate_pct")}
            self._draft_test.update(capital=capital, monthly=monthly)
            self._draft_test_for = id(s)
        if bench is not None:
            st["bench_final"] = round(float(bench.dropna().iloc[-1]), 2)
            st["bench_name"] = bench_name
        return self._ok(stats=st, curve=curve, rules=S.describe(s), name=s["name"],
                        market_index=market is not None, monthly=monthly, capital=capital, start=str(eq.index[0].date()))

    def system_info(self) -> dict:
        """The running system in plain words, for the "About my system" window on the home screen."""
        s = self.st["settings"]["system"]
        if not s:
            return self._err("No system chosen yet.")
        return self._ok(name=s.get("name", ""), description=s.get("description", ""), rules=S.describe(s),
                        code=S.to_code(s), last_test=self.profile.get("last_test"))

    def test_my_system(self) -> dict:
        """Open the running system on the test screen (without changing anything)."""
        s = self.st["settings"]["system"]
        if not s:
            return self._err("No system chosen yet.")
        self.draft_system = s
        return self._ok(name=s.get("name", ""), rules=S.describe(s))

    def ai_build(self, messages: list[dict]) -> dict:
        """Ask the AI builder (through Mo Green's cloud) to turn plain words into a system."""
        if not self.cloud:
            return self._err("The AI builder needs the internet.")
        r = self.cloud.build(self.profile.get("token"), messages)
        if not r.get("ok"):
            return r
        if r.get("system"):
            try:
                s = S.load(r["system"])
            except S.SystemError_ as exc:
                return self._ok(reply=r.get("reply", ""), problem=str(exc))
            self.draft_system = s
            return self._ok(reply=r.get("reply", ""), name=s["name"], rules=S.describe(s), code=S.to_code(s))
        return self._ok(reply=r.get("reply", ""))

    def use_system(self, keep_holdings: bool = True) -> dict:
        if not self.draft_system:
            return self._err("Choose a system first.")
        if self.st["settings"]["system"] and (self.st["positions"] or self.st["settings"]["running"]):
            self.robot.change_system(self.draft_system, keep_holdings)
        else:
            self.st["settings"]["system"] = self.draft_system
            self.st.save()
        test = getattr(self, "_draft_test", None) if getattr(self, "_draft_test_for", None) == id(self.draft_system) else None
        self.profile["last_test"] = test if test else None
        self._save_profile()
        threading.Thread(target=lambda: self._report(every=0), daemon=True).start()  # Telegram/website: new system now
        return self._ok()

    # ------------------------------------------------------------ money & running
    def account_cash(self) -> dict:
        if not self._connect_saved():
            return self._err("Not connected to your broker.")
        try:
            return self._ok(cash=self.broker.cash())
        except BrokerError:
            return self._err("Couldn't reach your broker.")

    def fees(self) -> dict:
        s = self.st["settings"]
        return self._ok(pct=s["commission_pct"], min=s.get("min_fee_egp", 2.0))

    def set_fees(self, pct: float, min_egp: float) -> dict:
        try:
            pct, min_egp = float(pct), float(min_egp)
        except (TypeError, ValueError):
            return self._err("Please enter numbers.")
        if not (0 <= pct <= 5 and 0 <= min_egp <= 50):
            return self._err("Fees must be 0–5% and the minimum EGP 0–50.")
        with self.lock:
            self.st["settings"].update(commission_pct=pct, min_fee_egp=min_egp)
            self.st.save()
        return self._ok()

    def set_limit(self, amount: float, confirm: float) -> dict:
        try:
            amount, confirm = float(amount), float(confirm)
        except (TypeError, ValueError):
            return self._err("Type the amount as a number, like 10000.")
        if amount != confirm:
            return self._err("The two amounts don't match. Type the same amount twice.")
        if amount <= 0:  # no minimum: the amount is the user's choice (and the limit follows results anyway)
            return self._err("Type an amount above zero.")
        self.robot.set_limit(amount)
        return self._ok()

    def go_live(self) -> dict:
        if not self.profile.get("email"):
            return self._err("Log in to your Mo Green account first.")
        if not self._connect_saved():
            return self._err("Not connected to your broker.")
        if not self.st["settings"]["system"] or not self.st["settings"]["limit_egp"]:
            return self._err("Choose a system and a money limit first.")
        self.robot.start()
        self.profile["went_live"] = True
        self._save_profile()
        threading.Thread(target=self._safe_tick, daemon=True).start()
        self._wake.set()  # recheck the pace (day trading checks every minute) at once
        self._report(every=0)
        return self._ok()

    def stop(self, sell_everything: bool) -> dict:
        with self.lock:
            self.robot.stop(bool(sell_everything))
        if sell_everything:  # start selling now, not at the next check (23 Dec: it looked like nothing happened)
            threading.Thread(target=self._safe_tick, daemon=True).start()
            self._wake.set()
        self._report(every=0)
        return self._ok()

    def resume(self) -> dict:
        return self.go_live()

    def reconnect(self) -> dict:
        self.broker = None
        if not self._connect_saved():
            return self._err("Still can't reach your broker. Check your internet.")
        self._safe_tick()
        return self._ok()

    def holdings_view(self) -> dict:
        """Robot's stocks with live prices, cash and totals, for the home screen."""
        if not self._connect_saved():
            return self._err("Not connected.")
        # The screen refreshes every 15 s, but asking the broker that often can trip its firewall
        # ("API gateway rejected the request"). Ask at most every 2 minutes; show the last answer meanwhile.
        cached = self._last_holdings
        if cached and time.time() - cached[0] < 120 and set(r["symbol"] for r in cached[1].get("rows", [])) == set(self.st["positions"]):
            c = cached[1]
            return self._ok(rows=c["rows"], invested=c["invested"], open_gain=c["gain"], cash=c["cash"],
                            **self._money_view(c["invested"], c["gain"]))
        if self.st["status"].get("pause") == "unreachable":
            return self._err("Couldn't reach your broker.")  # the robot is already retrying; don't add to it
        try:
            rows, invested, pnl = [], 0.0, 0.0
            for sym, p in self.st["positions"].items():
                q = self.broker.quote(sym)
                value = p["qty"] * q.last
                gain = value - p["qty"] * p["entry_price"]
                invested += value
                pnl += gain
                rows.append({"symbol": sym, "qty": p["qty"], "price": q.last, "entry": p["entry_price"],
                             "value": value, "gain": gain})
            cash = self.broker.cash()  # what you can spend now (the broker's buying power)
            self._last_holdings = (time.time(), {"invested": invested, "gain": pnl, "cash": cash, "rows": rows})
            return self._ok(rows=rows, invested=invested, open_gain=pnl, cash=cash, **self._money_view(invested, pnl))
        except BrokerError:
            return self._err("Couldn't reach your broker.")

    def _money_view(self, invested: float, open_gain: float) -> dict:
        """Limit use = money in the robot's stocks + money waiting in its buy orders (not cash it could use).
        Today's result = what today's sales made (after estimated fees) + the open gain on what it holds."""
        limit = self.st["settings"]["limit_egp"]
        pending = sum(o["qty"] * o["price"] for o in self.robot._open_records() if o["side"] == "buy")
        rz = self.st.d.get("realized") or {}
        closed = rz.get("today", 0.0) if rz.get("date") == str(now_cairo().date()) else 0.0
        return {"limit": limit, "using": round(invested + pending, 2), "closed_today": round(closed, 2),
                "today_result": round(closed + open_gain, 2), "closed_total": round(rz.get("total", 0.0), 2)}

    # ------------------------------------------------------------ telegram alerts
    def _tg(self, what: str) -> dict:
        if not self.cloud:
            return self._err("Telegram alerts need the internet.")
        if not self.profile.get("token"):
            return self._err("Sign in to your Mo Green account first (Mo Green's online account, made when you signed up).")
        r = self.cloud.telegram(self.profile["token"], what)
        return r if isinstance(r, dict) else self._err("No answer from Mo Green's server.")

    def telegram_info(self) -> dict:
        return self._tg("info")

    def telegram_connect(self) -> dict:
        """Open Telegram on the Mo Green bot with a one-time code that links this account."""
        r = self._tg("link")
        if r.get("ok") and r.get("url"):
            import webbrowser

            webbrowser.open(r["url"])
            self._report(every=0)  # send the robot's state now, so the first messages are up to date
        return r

    def telegram_test(self) -> dict:
        return self._tg("test")

    def telegram_disconnect(self) -> dict:
        return self._tg("unlink")

    # ------------------------------------------------------------ check everything
    def health_check(self) -> dict:
        """Every reason the robot could fail to trade, checked now. Reads only; never places an order."""
        from . import health

        if not self.lock.acquire(timeout=45):  # the robot is busy placing orders (they're paced 16 s apart)
            return self._err("The robot is busy placing orders. Try again in a minute.")
        try:
            rows = health.run(self, net=getattr(self, "net", None))
        except Exception as exc:  # noqa: BLE001  a check must never break the program
            self._record_crash(exc)
            return self._err(f"The check itself hit a problem: {type(exc).__name__}: {str(exc)[:160]}")
        finally:
            self.lock.release()
        lang = "ar" if self.profile.get("lang") == "ar" else "en"
        s = health.summary(rows)
        out = [{"area": r["area"], "level": r["level"], "title": r["title"][lang], "text": r["text"][lang]}
               for r in rows]
        report = "\n".join(f"[{r['level'].upper()}] {r['title']['en']}. {r['text']['en']}".rstrip(". ") for r in rows)
        report = f"Mo Green {VERSION} check, {now_cairo():%Y-%m-%d %H:%M}\n{s['en']}\n\n{report}"
        return self._ok(rows=out, summary={"level": s["level"], "text": s[lang]}, report=report)

    # ------------------------------------------------------------ updates
    def install_update(self) -> dict:
        return self.updater.request_install(self.quit_app)

    def check_update(self) -> dict:
        self.updater.check(force=True)
        return self._ok(update=self.updater.view())

    # ------------------------------------------------------------ status report for the admin
    PAUSE_TEXT = {"key": "API key expired or wrong", "unreachable": "Can't reach the broker"}

    # ------------------------------------------------------------ subscription (25 Dec 2026)
    WHATSAPP = "201006835328"

    def _mode(self) -> str | None:
        tid = (self.profile.get("trading_id") or "").strip().lower()
        return None if not tid else "demo" if tid == "demo" else "practice" if self.profile.get("paper") else "real"

    def _store_sub(self, sub: dict) -> None:
        keep = {k: sub.get(k) for k in ("state", "trial_started", "trial_ends", "paid_from", "paid_until", "plan",
                                         "ends", "code", "plans", "pay", "trial_days")}
        if keep != self.profile.get("sub"):
            self.profile["sub"] = keep
            self._save_profile()

    def refresh_sub(self) -> dict:
        """Ask the server for the latest subscription (e.g. right after the admin activated a payment)."""
        if not (self.cloud and self.profile.get("token")):
            return self._ok(sub=self.sub_info())
        r = self.cloud.sub(self.profile["token"])
        if r.get("ok") and isinstance(r.get("sub"), dict):
            self._store_sub(r["sub"])
        return self._ok(sub=self.sub_info())

    def sub_info(self) -> dict:
        """The subscription as the screens show it. Days left are worked out now, from the saved end date,
        so they stay right even when the server can't be reached for a while."""
        from datetime import datetime, timezone

        sub = dict(self.profile.get("sub") or {})
        mode = self._mode()
        ends = sub.get("ends")
        now = datetime.now(timezone.utc)
        left = None
        state = sub.get("state") or "none"
        if ends:
            try:
                end = datetime.fromisoformat(ends.replace("Z", "+00:00"))
                left = (end - now).total_seconds() / 86400
                if left <= 0:
                    state = "expired"
                elif state == "expired":
                    state = "active"
            except ValueError:
                pass
        return {**sub, "state": state, "mode": mode, "free_mode": mode in ("demo", "practice"),
                "days_left": None if left is None else max(0, int(-(-left // 1))),
                "blocked": mode == "real" and state == "expired"}

    def _apply_sub(self) -> None:
        """No new buys with real money once the subscription (or the free week) has ended. Selling goes on."""
        blocked = self.sub_info()["blocked"]
        was = bool(self.robot.buys_blocked)
        self.robot.buys_blocked = "subscription" if blocked else None
        if blocked and not was:
            self.robot.log("Subscription ended: no new buys. The robot still sells by your rules.", "red")
        elif was and not blocked:
            self.robot.log("Subscription active: buying again.")

    def open_whatsapp(self, text: str) -> dict:
        """Open WhatsApp to Mo Green's number with the payment message filled in."""
        import urllib.parse
        import webbrowser

        webbrowser.open(f"https://wa.me/{self.WHATSAPP}?text={urllib.parse.quote(str(text)[:600])}")
        return self._ok()

    def status_report(self) -> dict:
        """The robot's state, its money and its trades, for the admin dashboard. Never the API key."""
        st = self.st.d
        tid = (self.profile.get("trading_id") or "").strip().lower()
        mode = None if not tid else "demo" if tid == "demo" else "practice" if self.profile.get("paper") else "real"
        state = st["status"]["state"]
        if not st["settings"]["running"] and state == "running":
            state = "stopped"
        pause = st["status"].get("pause")
        if pause and state == "running":
            state = "paused"
        lang = "ar" if self.profile.get("lang") == "ar" else "en"
        return {"version": VERSION, "state": state, "mode": mode,
                "system": (st["settings"]["system"] or {}).get("name"),
                "pause": self.PAUSE_TEXT.get(pause, pause),
                "alerts": [f"{a.get('title', '')} {a.get('text', '')}".strip() for a in st["alerts"].values()][:5],
                "positions": len(st["positions"]), "last_check": st["status"].get("last_check"),
                "money": self._money(), "trades": [({**t, "reason": _reason(t["reason"])} if lang == "ar" and t.get("reason") else t)
                           for t in list(st.get("trades_out", []))[:200]],
                "lang": "ar" if self.profile.get("lang") == "ar" else "en",
                "alerts_full": self._alerts_full(), "holdings": self._holdings_brief(),
                # For the admin's problem history: always in English, with the alert's kind and level.
                "alerts_admin": [{"key": k, "level": a.get("level"), "title": a.get("title", ""), "text": a.get("text", "")}
                                 for k, a in list(st["alerts"].items())[:10]]}

    def _alerts_full(self) -> list[dict]:
        """Alerts with their level, in the user's language, for Telegram messages."""
        tr = to_arabic if self.profile.get("lang") == "ar" else (lambda x: x)
        return [{"key": k, "level": a.get("level"), "title": tr(a.get("title", "")), "text": tr(a.get("text", ""))}
                for k, a in list(self.st.d["alerts"].items())[:10]]

    def _holdings_brief(self) -> list[dict]:
        """The robot's stocks (and their last price, if the home screen fetched it lately), for the daily report."""
        last = {}
        if self._last_holdings and time.time() - self._last_holdings[0] < 1800:
            last = {r["symbol"]: r["price"] for r in self._last_holdings[1].get("rows", [])}
        return [{"symbol": sym, "qty": p["qty"], "entry": round(p["entry_price"], 3),
                 "last": round(last[sym], 3) if sym in last else None} for sym, p in self.st.d["positions"].items()]

    def _money(self) -> dict:
        """The robot's money, for the admin's totals: its limit and what it has invested."""
        st = self.st.d
        cost = sum(p["qty"] * p["entry_price"] for p in st["positions"].values())
        m = {"limit": round(st["settings"]["limit_egp"] or 0, 2), "invested": round(cost, 2), "gain": None, "cash": None}
        if self._last_holdings and time.time() - self._last_holdings[0] < 1800:
            h = self._last_holdings[1]
            m.update(invested=round(h["invested"], 2), gain=round(h["gain"], 2), cash=round(h["cash"], 2))
        return m

    def _send_crash_reports(self) -> None:
        """New crash, freeze and fatal-error reports in errors.log go to the admin (secrets removed).
        The first time, only remembers where the log ends: old history isn't sent."""
        if not (self.cloud and self.profile.get("token")):
            return
        path = self.dir / "errors.log"
        try:
            size = path.stat().st_size if path.exists() else 0
            pos = self.profile.get("crash_pos")
            if not isinstance(pos, int) or pos > size:
                self.profile["crash_pos"] = size
                self._save_profile()
                return
            if size == pos:
                return
            with open(path, "rb") as f:
                f.seek(pos)
                raw = f.read(300_000)
            self.profile["crash_pos"] = pos + len(raw)
            self._save_profile()
            reports = crashreport.find_reports(raw.decode("utf-8", errors="replace"))[:5]
        except OSError:
            return
        if not reports:
            return
        token = self.profile["token"]

        def send():
            for r in reports:
                self.cloud.crash(token, {"version": VERSION, **r})

        threading.Thread(target=send, daemon=True).start()

    def _report(self, every: float = 290) -> None:
        if not (self.cloud and self.profile.get("token")) or time.time() - self._reported_at < every:
            return
        try:
            self._send_crash_reports()
        except Exception:  # noqa: BLE001  reporting must never stop the robot
            pass
        self._reported_at = time.time()
        body = self.status_report()
        token = self.profile["token"]
        sent = {t["uid"] for t in body["trades"]}

        def send():
            r = self.cloud.status(token, body)
            if r.get("ok") and isinstance(r.get("sub"), dict):
                self._store_sub(r["sub"])
            if r.get("ok") and r.get("latest"):
                self.updater.heard(str(r["latest"]))
            if r.get("ok") and sent:
                with self.lock:  # forget only the trades the cloud confirmed
                    self.st.d["trades_out"] = [t for t in self.st.d.get("trades_out", []) if t["uid"] not in sent]
                    self.st.save()

        threading.Thread(target=send, daemon=True).start()

    # ------------------------------------------------------------ scheduler
    RELOGIN_EVERY = 300  # seconds between fresh logins while the broker refuses the current one

    def _maybe_relogin(self) -> None:
        """The broker refused Mo Green's login (e.g. the account logged in on the broker's app): retrying
        with the same login never works, so start a fresh one, at most every 5 minutes."""
        s = self.st["status"]
        if not (s.get("needs_login") and s.get("pause") == "unreachable" and self.broker is not None):
            return
        if time.time() - getattr(self, "_last_relogin", 0.0) < self.RELOGIN_EVERY:
            return
        self._last_relogin = time.time()
        self.broker = None
        self.robot.log("Logging in to your broker again.")

    def _safe_tick(self) -> None:
        with self.lock:
            try:
                self._maybe_relogin()
                if not self._connect_saved():
                    err = getattr(self, "_connect_error", None)
                    now = now_cairo()
                    in_hours = is_trading_day(now.date()) and (10, 0) <= (now.hour, now.minute) < (14, 30)
                    if err is not None and self.st["settings"]["running"] and in_hours:
                        self._connect_error = None
                        self.robot._handle_error(err)  # show the failed try (and its time) on screen
                        self.st.save()
                    return
                self._apply_sub()
                self.robot.tick()
                if "crash" in self.st["alerts"]:
                    self.robot.clear("crash")
                    self.st.save()
            except Exception as exc:  # noqa: BLE001  the robot must keep running, but never silently
                self._record_crash(exc)

    def _record_crash(self, exc: Exception) -> None:
        tb = traceback.format_exc()
        try:
            with open(self.dir / "errors.log", "a", encoding="utf-8") as f:
                f.write(f"--- {now_cairo().isoformat(timespec='seconds')} v{VERSION}\n{tb}\n")
        except OSError:
            pass
        where = tb.strip().splitlines()
        loc = next((ln.strip() for ln in reversed(where) if ln.strip().startswith("File ")), "")
        short = f"{type(exc).__name__}: {str(exc)[:160]}"
        try:
            self.robot.alert("crash", "red", "Something went wrong in the robot.",
                             f"{short}. It will try again at the next check. Send this to Mo.")
            if self.st.d.get("_last_crash") != short:
                self.robot.log(f"Problem: {short} ({loc[-120:]})", "red")
                self.st.d["_last_crash"] = short
            self.st.save()
        except Exception:  # noqa: BLE001
            pass

    def _maybe_record_intraday(self, now) -> None:
        """After the close, save today's minute candles (see intraday.py). Runs in the background."""
        folder = self.dir / "intraday"
        if getattr(self, "_recording", False) or getattr(self.broker, "demo", False):
            return
        if not (self.broker is not None and hasattr(self.broker, "c") and intraday.due(now, folder)):
            return
        self._recording = True

        def work():
            try:
                have = self.history.load_all([p.stem for p in self.history.folder.glob("*.csv") if not p.stem.startswith("_")])
                liquid = sorted(liquid_symbols(have, 5_000_000),  # stocks trading ~EGP 2.5M+ a day
                                key=lambda x: -float((have[x]["close"] * have[x]["volume"]).tail(60).mean()))
                syms = intraday.eligible(self.broker.c, liquid)
                saved = intraday.record_day(self.broker.c, syms, folder, now.date())
                got = {p.stem for p in (folder / str(now.date())).glob("*.csv")}
                with open(self.dir / "errors.log", "a", encoding="utf-8") as f:  # 17 Dec: only 13 saved, find out why
                    f.write(f"--- {now:%Y-%m-%d %H:%M} minute prices: {len(liquid)} busy stocks, {len(syms)} on the "
                            f"same-day list, {saved} saved now, {len(got)} in today's folder. "
                            f"Missing: {', '.join(s for s in syms if s not in got)[:600]}\n")
            except Exception:  # noqa: BLE001  never disturb the robot
                traceback.print_exc()
            finally:
                self._recording = False

        threading.Thread(target=work, daemon=True).start()

    def scheduler(self, stop_event: threading.Event) -> None:
        while not stop_event.is_set():
            watchdog_arm(self.dir)
            now = now_cairo()
            needs_prices = self.download.get("finished_on") != str(date.today())
            if needs_prices and self._connect_saved() and not self.download["running"]:
                self.start_download()
            self._safe_tick()  # sells and checks go on even while prices download
            # A trade just happened: tell Telegram/the website now, not at the next 5-minute report.
            self._report(every=20 if self.st.d.get("trades_out") else 290)
            self.updater.check()
            self._maybe_record_intraday(now)
            if self.updater.due():
                self.updater.install(self.quit_app)
            intraday_hours = (is_intraday(self.st["settings"]["system"]) and self.st["settings"]["running"]
                              and (10, 0) <= (now.hour, now.minute) < (14, 30))
            watchdog_disarm()
            # Orders waiting at the broker: check every 20 s so fills show (and the next step starts) quickly.
            waiting = self.st["settings"]["running"] and any(
                o["status"] in ("open", "partial", "sending") for o in self.st["orders"].values())
            if waiting and (10, 0) <= (now.hour, now.minute) < (14, 30):
                pause = 20
            else:
                pause = 60 if intraday_hours or now.hour < 10 else TICK_SECONDS
            self._wake.wait(pause)
            self._wake.clear()
