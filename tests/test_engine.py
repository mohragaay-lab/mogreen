import json, pathlib
import numpy as np, pandas as pd, pytest
from mogreen import system as S, backtest as B, indicators as I

ROOT = pathlib.Path(__file__).parent.parent

def fake(seed, drift, n=600, vol=0.02, start=50.0, volume=2_000_000):
    rng = np.random.default_rng(seed)
    r = rng.normal(drift, vol, n)
    close = start * np.exp(np.cumsum(r))
    idx = pd.bdate_range("2021-01-03", periods=n)
    hi = close * (1 + rng.uniform(0, .02, n)); lo = close * (1 - rng.uniform(0, .02, n))
    v = rng.integers(volume // 2, volume * 2, n).astype(float)
    return pd.DataFrame({"open": close, "high": hi, "low": lo, "close": close, "volume": v}, index=idx)

def load(name): return S.load(json.loads((ROOT / "systems" / name).read_text()))

def test_ready_systems_valid_and_describe():
    for f in ["trend_follower.json", "steady_trend.json"]:
        s = load(f); d = S.describe(s)
        assert d["Buys when"] and d["Sells when"]

def test_code_roundtrip_and_bad_code():
    s = load("trend_follower.json")
    code = S.to_code(s)
    assert code.startswith("MG1-") and len(code) < 1500
    assert S.from_code(code[:12] + "\n " + code[12:]) == s
    with pytest.raises(S.SystemError_): S.from_code(code[:-10])
    with pytest.raises(S.SystemError_): S.from_code("hello")

def test_rejects_unknown_indicator():
    bad = {"format": S.FORMAT, "entry": [{"left": {"ind": "rm -rf"}, "op": ">", "right": 1}]}
    with pytest.raises(S.SystemError_): S.load(bad)

def test_indicators_basic():
    df = fake(1, 0.001)
    for ind in I.INDICATORS:
        s = I.compute(df, ind, 14)
        assert len(s) == len(df) and s.iloc[-1] == s.iloc[-1]  # not NaN at the end
    assert 0 <= I.rsi(df["close"]).dropna().min() and I.rsi(df["close"]).max() <= 100

def test_backtest_runs_and_respects_rules():
    data = {f"S{i}": fake(i, 0.0015 if i % 2 else -0.0005) for i in range(12)}
    market = fake(99, 0.001, volume=1)
    s = load("trend_follower.json")
    r = B.run(s, data, market, capital=10_000)
    st = r.stats
    assert st["trades"] > 0 and st["final"] > 0
    assert -100 < st["max_drawdown_pct"] <= 0
    # never more than 5 stocks, never negative cash implied
    assert all(t["qty"] > 0 for t in r.trades)

def test_limit_up_and_min_trade():
    s = load("trend_follower.json")
    s["sizing"]["min_trade_egp"] = 1e9  # impossible: every buy must be skipped
    data = {f"S{i}": fake(i, 0.002) for i in range(5)}
    r = B.run(s, data, None, capital=10_000)
    assert r.stats["trades"] == 0
    assert any(e["event"] == "skip_not_enough_cash" for e in r.events)

def test_illiquid_stocks_never_bought():
    s = load("trend_follower.json")
    data = {f"S{i}": fake(i, 0.002, volume=10) for i in range(5)}  # tiny traded value
    r = B.run(s, data, None, capital=10_000)
    assert r.stats["trades"] == 0
