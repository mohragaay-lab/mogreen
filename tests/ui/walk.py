import sys, pathlib, tempfile, json
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from harness import serve
from playwright.sync_api import sync_playwright

SHIM = """
window.pywebview = {api: new Proxy({}, {get: (_, name) => async (...args) => {
  const r = await fetch('/' + name, {method: 'POST', body: JSON.stringify(args)}); return r.json(); }})};
window.addEventListener('load', () => setTimeout(() => window.dispatchEvent(new Event('pywebviewready')), 50));
"""
out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots"); out.mkdir(exist_ok=True)
folder = pathlib.Path(tempfile.mkdtemp())
api, srv = serve(folder)
errors = []
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
    pg = b.new_page(viewport={"width": 1100, "height": 760})
    pg.on("console", lambda m: m.type == "error" and errors.append(m.text))
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.add_init_script(SHIM)
    pg.goto("http://127.0.0.1:8765/index.html")
    pg.wait_for_timeout(500)
    def shot(n): pg.wait_for_timeout(400); pg.screenshot(path=str(out / f"{n}.png"))
    shot("01_welcome")
    pg.click("text=English"); shot("02_signup")
    pg.click("#suBtn"); pg.wait_for_timeout(200)
    assert pg.inner_text("#suErr"), "empty form should show an error"
    pg.fill("#suName", "Mohamed Ragab"); pg.fill("#suMobile", "01001234567"); pg.fill("#suEmail", "mo@example.com"); pg.fill("#suPass", "greenrobot1")
    pg.click("#suBtn"); shot("03_connect")
    pg.fill("#cTid", "12345"); pg.fill("#cKey", "abc"); pg.check("#cPaper"); pg.click("#cBtn"); shot("04_connected")
    pg.click("#cNext"); shot("05_choose")
    pg.fill("#codeIn", "nonsense"); pg.click("text=Load my system"); pg.wait_for_timeout(200)
    assert "doesn't look like" in pg.inner_text("#codeErr")
    pg.click("text=Open the AI builder"); pg.fill("#aiIn", "buy breakouts, sell at 8% loss"); pg.click("#s-builder button.btn >> text=Send"); shot("06_builder")
    pg.click("#aiTest"); pg.wait_for_timeout(1500); shot("07_review")
    assert pg.inner_text("#rvTrades") not in ("–", "…"), "backtest should fill stats"
    pg.check("#rvOk"); pg.click("#rvGo"); pg.wait_for_timeout(600); shot("08_limit")
    pg.fill("#limAmt", "10000"); pg.fill("#limAmt2", "9000"); pg.click("#limBtn"); pg.wait_for_timeout(200)
    assert "match" in pg.inner_text("#limErr")
    pg.fill("#limAmt2", "10000"); pg.click("#limBtn"); shot("09_golive")
    pg.click("text=Start my robot"); pg.wait_for_timeout(800)
    # put some life into home: a position, alerts and log lines
    api.st["positions"]["COMI"] = {"qty": 20, "entry_price": 75.0, "entry_date": "2026-11-20"}
    api.broker.hold["COMI"] = __import__("mogreen.broker", fromlist=["Holding"]).Holding("COMI", 20, 20, 75, 80)
    api.robot.alert("cash", "info", "Your account has EGP 6,000.", "The robot uses only that. Add money to your broker account and it will use it, up to your EGP 10,000 limit.")
    api.robot.alert("key", "amber", "Your API key expires in 2 days.", "Renew it now so the robot doesn't stop. It takes 1 minute.", "update_key")
    api.robot.log("Bought 20 COMI at EGP 75.00. Your rule: buy signal.", "green"); api.st.save()
    pg.evaluate("refresh()"); shot("10_home")
    pg.click("#hStop"); shot("11_stop_dialog"); pg.click("#mStop button.btn2")
    pg.click("#s-home button.btn >> text=Add money"); pg.wait_for_timeout(500); shot("12_add_money")
    pg.click("text=← Back to home"); pg.click("#langBtn"); pg.wait_for_timeout(800); shot("13_home_arabic")
    b.close()
print("console errors:", errors)
print("state step:", api.get_state()["step"], "running:", api.st["settings"]["running"], "limit:", api.st["settings"]["limit_egp"])
