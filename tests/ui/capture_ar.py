"""Screenshots of every screen for the guide deck (fake broker, example data)."""
import sys, pathlib, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from harness import serve
from walk import SHIM
from playwright.sync_api import sync_playwright
from mogreen.broker import Holding

out = pathlib.Path(sys.argv[1]); out.mkdir(exist_ok=True)
api, srv = serve(pathlib.Path(tempfile.mkdtemp()), port=8767)
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
    pg = b.new_page(viewport={"width": 1100, "height": 720}, device_scale_factor=2)
    pg.add_init_script(SHIM)
    pg.goto("http://127.0.0.1:8767/index.html"); pg.wait_for_timeout(600)
    def shot(n): pg.wait_for_timeout(450); pg.screenshot(path=str(out / f"{n}.png"))
    shot("01_welcome")
    pg.click("text=English"); shot("02_signup")
    pg.fill("#suName", "Mohamed Ragab"); pg.fill("#suMobile", "01001234567"); pg.fill("#suEmail", "mo@example.com"); pg.fill("#suPass", "greenrobot1")
    pg.click("#suBtn"); pg.wait_for_timeout(300)
    pg.fill("#cTid", "12345"); pg.fill("#cKey", "abc"); pg.check("#cPaper"); pg.click("#cBtn"); shot("03_connect")
    pg.click("#cNext"); shot("04_choose")
    pg.click("text=Open the AI builder"); pg.fill("#aiIn", "Buy strong stocks breaking out on high volume, sell at 8% loss"); pg.click("#s-builder button.btn >> text=Send"); shot("05_builder")
    pg.click("#aiTest"); pg.wait_for_timeout(1500); pg.check("#rvOk"); shot("06_review")
    pg.click("#rvGo"); pg.wait_for_timeout(600); pg.fill("#limAmt", "10,000"); pg.fill("#limAmt2", "10000"); pg.evaluate("perLine()"); shot("07_limit")
    pg.click("#limBtn"); shot("08_golive")
    pg.click("text=Start my robot"); pg.wait_for_timeout(600)
    st, r = api.st, api.robot
    for sym, q, e in [("COMI", 40, 75.0), ("ETEL", 60, 31.0), ("TMGH", 25, 52.0)]:
        st["positions"][sym] = {"qty": q, "entry_price": e, "entry_date": "2026-11-20"}
        api.broker.hold[sym] = Holding(sym, q, q, e, e)
    api.broker.prices["ETEL"] = api.broker.prices["ETEL"].__class__("ETEL", 33.4, 26, 40)
    api.broker.prices["TMGH"] = api.broker.prices["TMGH"].__class__("TMGH", 49.8, 40, 60)
    api.broker.prices["COMI"] = api.broker.prices["COMI"].__class__("COMI", 79.2, 64, 96)
    for t, k in [("Today's plan: sell 0, buy 1.", "info"), ("Bought 25 TMGH at EGP 52.00. Your rule: buy signal.", "green"),
                 ("Skipped HRHO: at limit-up.", "info"), ("Sold 30 SWDY at EGP 44.10, +EGP 186. Your rule: sell rule.", "green")]:
        r.log(t, k)
    st.save(); pg.evaluate("refresh()"); shot("09_home")
    pg.click("#langBtn"); pg.wait_for_timeout(900); shot("ar_home")
    pg.evaluate("go('choose')"); pg.wait_for_timeout(700); shot("ar_choose")
    pg.evaluate("go('connect')"); pg.wait_for_timeout(500); shot("ar_connect")
    pg.evaluate("openLimit(true)"); pg.wait_for_timeout(900); shot("ar_addmoney")
    pg.evaluate("go('home')"); pg.wait_for_timeout(400)
    st["status"].update(pause="unreachable", state="paused")
    r.alert("unreachable", "red", "Robot paused: can't reach your broker.", "No new buys until it's back. It keeps trying to sell.", "reconnect")
    st.save(); pg.evaluate("refresh()"); pg.wait_for_timeout(900); shot("ar_alert")
    b.close()
print("done")
