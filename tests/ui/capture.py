"""Screenshots of every screen for the guide deck (fake broker, example data)."""
import sys, pathlib, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from harness import serve
from walk import SHIM
from playwright.sync_api import sync_playwright
from mogreen.broker import Holding

out = pathlib.Path(sys.argv[1]); out.mkdir(exist_ok=True)
api, srv = serve(pathlib.Path(tempfile.mkdtemp()), port=8766)
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
    pg = b.new_page(viewport={"width": 1100, "height": 720}, device_scale_factor=2)
    pg.add_init_script(SHIM)
    pg.goto("http://127.0.0.1:8766/index.html"); pg.wait_for_timeout(600)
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
    pg.click("#hStop"); shot("10_stop"); pg.click("#mStop button.btn2")
    pg.click("#s-home button.btn >> text=Add money"); pg.wait_for_timeout(700); shot("11_add_money")
    pg.click("text=← Back to home"); pg.wait_for_timeout(300)
    st["status"].update(pause="unreachable", state="paused")
    r.alert("unreachable", "red", "Robot paused: can't reach your broker.", "No new buys until it's back. It keeps trying to sell.", "reconnect")
    r.alert("stuck-ETEL", "red", "Trying to sell ETEL: not done yet.", "It's at limit-down. The robot keeps trying, and tries again at the next open.")
    r.alert("cash", "info", "Your account has EGP 5,000.", "The robot uses only that. Add money to your broker account and it will use it, up to your EGP 10,000 limit.")
    r.log("Paused: couldn't reach your broker.", "red"); st.save()
    pg.evaluate("refresh()"); shot("12_problems")
    st["status"].update(pause=None, state="running"); st["alerts"].clear()
    r.alert("key", "amber", "Your API key expires in 2 days.", "Renew it now so the robot doesn't stop. It takes 1 minute.", "update_key"); st.save()
    pg.evaluate("refresh()"); pg.wait_for_timeout(400); pg.click("#hAlerts button"); shot("13_key")
    pg.evaluate("closeM()")
    pg.evaluate("S.settings.running=true; S.positions=[1,2,3]; draft={name:'x'}; $('chSub').textContent=t('change_sub',{n:3}); openM('mChange')"); shot("14_change")
    pg.evaluate("closeM()"); pg.click("#langBtn"); pg.wait_for_timeout(900); shot("15_arabic")
    b.close()
print("done")
