"""Serve the screens in a normal browser with a fake broker, for testing without Windows."""
import json, sys, threading, pathlib, http.server
from datetime import datetime
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import pandas as pd
from mogreen import app as A
from mogreen.broker import Quote
from test_robot import FakeBroker, breakout_series, bars
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
A.save_secret = lambda n, v: SECRETS.__setitem__(n, v)
A.load_secret = lambda n: SECRETS.get(n)
SECRETS = {}

class FakeCloud:
    def signup(self, *a): return {"ok": True, "token": "t"}
    def login(self, e, p): return {"ok": True, "name": "Mo", "token": "t"}
    def build(self, tok, msgs):
        s = json.loads((ROOT / "systems" / "trend_follower.json").read_text())
        s["name"] = "My breakout system"
        return {"ok": True, "reply": "Got it. I made a breakout system. Test it on past prices.", "system": s}

def make_broker(tid, key, paper=False):
    b = FakeBroker(cash=6000)
    for sym in ["COMI", "ETEL", "TMGH"]:
        b.prices[sym] = Quote(sym, 80.0, 64.0, 96.0)
    return b

def seed_prices(folder):
    folder.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(3)
    for i, sym in enumerate(["COMI", "ETEL", "TMGH", "SWDY", "ABUK", "HRHO"]):
        n = 2000
        c = 40 * np.exp(np.cumsum(rng.normal(0.0006 + 0.0002 * i, 0.02, n)))
        idx = pd.bdate_range(end="2026-12-03", periods=n)
        df = pd.DataFrame({"open": c, "high": c * 1.01, "low": c * .99, "close": c, "volume": rng.lognormal(13.5, 0.5, n)}, index=idx)
        df.to_csv(folder / f"{sym}.csv")
    c = 20000 * np.exp(np.cumsum(rng.normal(0.0005, 0.01, 2000)))
    idx = pd.bdate_range(end="2026-12-03", periods=2000)
    pd.DataFrame({"open": c, "high": c, "low": c, "close": c, "volume": 1.0}, index=idx).to_csv(folder / "EGX30.csv")

def serve(folder, port=8765):
    seed_prices(folder / "prices")
    api = A.Api(folder=folder, broker_factory=make_broker, cloud=FakeCloud())
    api.start_download = lambda full=False: api.download.update(total=6, done=6, finished_on="x") or {"ok": True}
    api.history.universe = lambda: ["COMI", "ETEL", "TMGH", "SWDY", "ABUK", "HRHO"]

    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(s, *a, **k): super().__init__(*a, directory=str(ROOT / "ui"), **k)
        def log_message(s, *a): pass
        def do_POST(s):
            name = s.path.strip("/")
            args = json.loads(s.rfile.read(int(s.headers["Content-Length"])) or b"[]")
            try:
                out = getattr(api, name)(*args)
            except Exception as e:
                import traceback; traceback.print_exc(); out = {"ok": False, "error": repr(e)}
            body = json.dumps(out, default=str).encode()
            s.send_response(200); s.send_header("Content-Type", "application/json"); s.end_headers(); s.wfile.write(body)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return api, srv
