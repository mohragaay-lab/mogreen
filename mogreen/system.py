"""Trading system files: format, validation, system codes and plain-word rules.

A system is plain JSON data, never code. Mo Green only understands the
indicators and comparisons listed here, so a system file or code can't make
the program do anything else.
"""

from __future__ import annotations

import base64
import copy
import json
import zlib
from typing import Any

from .indicators import INDICATORS

FORMAT = "mogreen-system/1"
OPS = (">", "<", ">=", "<=", "crosses_above", "crosses_below")

DEFAULTS: dict[str, Any] = {
    "format": FORMAT,
    "name": "My system",
    "description": "",
    "universe": {
        "min_avg_value_egp": 20_000_000,  # average daily traded value
        "avg_days": 60,
        "min_history_days": 220,
        "symbols": None,  # optional: only these stocks
        "exclude": [],
    },
    "market_filter": None,  # {"symbol": "EGX30", "conditions": [...]}
    "entry": [],  # all must be true
    "exit": [],  # any one is enough
    "stop_loss_pct": 8.0,
    "take_profit_pct": None,
    "max_hold_days": None,
    "rank_by": {"ind": "return_pct", "period": 126},
    "sizing": {"max_positions": 5, "pct_per_position": 20.0, "min_trade_egp": 1000.0},
    "orders": {"buy_limit_pct_above_close": 1.0, "retry_max_pct": 2.0},
    # "daily": rules on daily closes, orders the next day. "intraday": day trading (see INTRADAY).
    "timeframe": "daily",
    "intraday": None,
}

# Day trading: rules are checked on today's candles (bars) of `bar_minutes`, every stock is bought and sold
# in the same session (same-day sell), and everything is sold by `close_all`. Only stocks on the exchange's
# live Intraday (T+0) list can be traded. A value with "tf": "daily" in a rule uses daily prices instead
# (yesterday and before), e.g. {"ind": "close", "tf": "daily"} is yesterday's close.
INTRADAY = {
    "bar_minutes": 5,
    "first_entry": "10:30",  # no buys before
    "last_entry": "13:45",  # no new buys after
    "close_all": "14:05",  # sell everything still held, at the latest (the robot stops trading at 14:15)
    "max_trades_per_day": 5,  # new buys a day, in total
    "watch": 15,  # how many stocks it follows (busiest first); more means slower checks
    "buy_limit_pct": 0.5,  # buy at up to this % above the last price
    "pick": "busiest",  # "busiest": follow the busiest first; "random": a random order among them, new each day
    "hold_minutes": None,  # sell each stock this many minutes after it was bought, whatever the price
    "batch": False,  # true: buy a new group only when everything from the last group is sold
    "overnight": False,  # true: keep today's buys and sell them at the next session (T+1 sell); no sell-all today
    # stocks bought on earlier days: keep the top N by a measure, sell the rest at the start of the session.
    # e.g. {"n": 1, "by": "avg_volume", "days": 30}; the kept ones are sold at the next session.
    "carry_keep": None,
}
BAR_SIZES = (1, 5, 10, 15, 30, 60)


class SystemError_(ValueError):
    """A system file or code is not valid."""


def _merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def _check_expr(e: Any, where: str) -> None:
    if isinstance(e, (int, float)) and not isinstance(e, bool):
        return
    if not isinstance(e, dict) or e.get("ind") not in INDICATORS:
        raise SystemError_(f"{where}: unknown value {e!r}")
    for key in ("period", "shift"):
        if key in e and (not isinstance(e[key], int) or not 0 <= e[key] <= 400):
            raise SystemError_(f"{where}: {key} must be a whole number 0-400")
    if "mult" in e and not isinstance(e["mult"], (int, float)):
        raise SystemError_(f"{where}: mult must be a number")
    if e.get("tf") not in (None, "daily", "bars"):
        raise SystemError_(f"{where}: tf must be \"daily\" or left out")


def _check_cond(c: Any, where: str) -> None:
    if not isinstance(c, dict):
        raise SystemError_(f"{where}: a rule must be an object")
    if c.get("op") not in OPS:
        raise SystemError_(f"{where}: unknown comparison {c.get('op')!r}")
    _check_expr(c.get("left"), where)
    _check_expr(c.get("right"), where)
    days = c.get("for_days", 1)
    if not isinstance(days, int) or not 1 <= days <= 20:
        raise SystemError_(f"{where}: for_days must be 1-20")


def load(data: dict | str) -> dict:
    """Validate a system and fill in defaults. Raises SystemError_."""
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError as exc:
            raise SystemError_("This isn't a Mo Green system file.") from exc
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise SystemError_("This isn't a Mo Green system file.")
    s = _merge(DEFAULTS, data)
    if not s["entry"]:
        raise SystemError_("The system has no buy rules.")
    for i, c in enumerate(s["entry"]):
        _check_cond(c, f"Buy rule {i + 1}")
    for i, c in enumerate(s["exit"]):
        _check_cond(c, f"Sell rule {i + 1}")
    mf = s["market_filter"]
    if mf is not None:
        if not isinstance(mf.get("symbol"), str):
            raise SystemError_("Market filter needs an index symbol.")
        for i, c in enumerate(mf.get("conditions", [])):
            _check_cond(c, f"Market rule {i + 1}")
    if s["rank_by"] is not None:
        _check_expr(s["rank_by"], "Ranking")
    sz = s["sizing"]
    if not 1 <= int(sz["max_positions"]) <= 20:
        raise SystemError_("Max stocks must be 1-20.")
    if not 1 <= float(sz["pct_per_position"]) <= 100:
        raise SystemError_("Share per stock must be 1-100%.")
    sl = s["stop_loss_pct"]
    if sl is not None and not 0.5 <= float(sl) <= 50:
        raise SystemError_("Stop loss must be 0.5-50%.")
    if s["timeframe"] not in ("daily", "intraday"):
        raise SystemError_("Timeframe must be daily or intraday.")
    if s["timeframe"] == "intraday":
        s["intraday"] = _merge(INTRADAY, s.get("intraday") or {})
        d = s["intraday"]
        if d["bar_minutes"] not in BAR_SIZES:
            raise SystemError_("Day trading: candle size must be 1, 5, 10, 15, 30 or 60 minutes.")
        times = [_hm(d[k], k) for k in ("first_entry", "last_entry", "close_all")]
        if not ((10, 0) <= times[0] <= times[1] < times[2] <= (14, 10)):
            raise SystemError_("Day trading: times must run first buy ≤ last buy < sell-all ≤ 14:10, from 10:00.")
        if not 1 <= int(d["max_trades_per_day"]) <= 50:
            raise SystemError_("Day trading: trades a day must be 1-50.")
        if not 1 <= int(d["watch"]) <= 30:
            raise SystemError_("Day trading: stocks to follow must be 1-30.")
        if not 0 <= float(d["buy_limit_pct"]) <= 3:
            raise SystemError_("Day trading: buy price room must be 0-3%.")
        if d["pick"] not in ("busiest", "random"):
            raise SystemError_('Day trading: pick must be "busiest" or "random".')
        if d["hold_minutes"] is not None and not 1 <= int(d["hold_minutes"]) <= 240:
            raise SystemError_("Day trading: minutes to hold must be 1-240.")
        d["batch"] = bool(d["batch"])
        d["overnight"] = bool(d.get("overnight"))
        ck = d.get("carry_keep")
        if ck is not None:
            if not isinstance(ck, dict) or ck.get("by", "avg_volume") not in ("avg_volume", "avg_value", "return_pct") \
                    or not 0 <= int(ck.get("n", 1)) <= 20 or not 1 <= int(ck.get("days", 30)) <= 250:
                raise SystemError_('Day trading: carry_keep must be like {"n": 1, "by": "avg_volume", "days": 30}.')
            d["carry_keep"] = {"n": int(ck.get("n", 1)), "by": ck.get("by", "avg_volume"), "days": int(ck.get("days", 30))}
        s["max_hold_days"] = None
    return s


def _hm(text: Any, what: str) -> tuple[int, int]:
    try:
        h, m = str(text).split(":")
        return int(h), int(m)
    except ValueError as exc:
        raise SystemError_(f"Day trading: {what} must be a time like 13:45.") from exc


def _intraday_sells(s: dict) -> list[str]:
    d = s["intraday"]
    if d.get("overnight"):
        return ["At the next session, with a next-day (T+1) sell"]
    out = [f"{d['hold_minutes']} minutes after buying"] if d.get("hold_minutes") else []
    return out + [f"Everything still held by {d['close_all']} (same-day sell)"]


def is_intraday(s: dict | None) -> bool:
    return bool(s) and s.get("timeframe") == "intraday"


def to_code(system: dict) -> str:
    """Turn a system into a short text code users can copy and paste."""
    raw = json.dumps(system, separators=(",", ":"), sort_keys=True).encode()
    body = base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode().rstrip("=")
    return "MG1-" + body


def from_code(code: str) -> dict:
    code = "".join(code.split())  # ignore spaces and line breaks from chat apps
    if not code.startswith("MG1-"):
        raise SystemError_("This code doesn't look like a Mo Green system code.")
    body = code[4:]
    try:
        raw = zlib.decompress(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except Exception as exc:  # noqa: BLE001
        raise SystemError_("This code is incomplete. Copy it again.") from exc
    return load(raw.decode())


# ---------------------------------------------------------------- plain words

NAMES = {
    "close": "price", "open": "open price", "high": "high", "low": "low",
    "volume": "volume", "value": "traded value", "sma": "SMA", "ema": "EMA",
    "rsi": "RSI", "atr": "ATR", "adx": "ADX", "plus_di": "+DI", "minus_di": "-DI",
    "psar": "Parabolic SAR", "macd": "MACD", "macd_signal": "MACD signal line",
    "highest_close": "highest close of the last", "lowest_close": "lowest close of the last",
    "highest_high": "highest high of the last", "lowest_low": "lowest low of the last",
    "avg_volume": "average volume of the last", "avg_value": "average traded value of the last",
    "return_pct": "% change over the last",
    "opening_high": "high of the first", "opening_low": "low of the first",
    "opening_volume": "volume traded in the first",
}
OP_WORDS = {">": "is above", "<": "is below", ">=": "is at or above", "<=": "is at or below",
            "crosses_above": "crosses above", "crosses_below": "crosses below"}


def expr_words(e: Any, unit: str = "days") -> str:
    if isinstance(e, (int, float)):
        return f"{e:g}"
    if e.get("tf") == "daily":
        unit = "days"
    name = NAMES.get(e["ind"], e["ind"])
    p = e.get("period")
    if e["ind"] in ("opening_high", "opening_low", "opening_volume"):
        text = f"{name} {p or 15} minutes of the session"
    elif e["ind"] in ("sma", "ema", "rsi", "atr", "adx", "plus_di", "minus_di") and p:
        text = f"{name}{p}"
    elif p and name.endswith("last"):
        text = f"{name} {p} {unit}"
    else:
        text = name
    if e.get("tf") == "daily" and unit == "days" and e["ind"] in ("close", "open", "high", "low", "volume", "value"):
        text = f"yesterday's {text}"
    elif e.get("tf") == "daily":
        text = f"daily {text}"
    if e.get("mult") not in (None, 1):
        text = f"{e['mult']:g}× {'' if text.startswith('yesterday') else 'the '}{text}"
    if e.get("shift"):
        text += f" ({e['shift']} {unit} ago)"
    return text


def cond_words(c: dict, unit: str = "days") -> str:
    text = f"{expr_words(c['left'], unit)} {OP_WORDS[c['op']]} {expr_words(c['right'], unit)}"
    if c.get("for_days", 1) > 1:
        text += f" for {c['for_days']} {unit} in a row"
    return text[0].upper() + text[1:]


def describe(s: dict) -> dict[str, list[str]]:
    """The system in plain words, for the Review screen."""
    u = s["universe"]
    intra = is_intraday(s)
    unit = f"{s['intraday']['bar_minutes']}-minute candles" if intra else "days"
    buys_only = [f"Stocks trading over EGP {u['min_avg_value_egp'] / 1e6:g}M a day on average"]
    if intra:
        buys_only.insert(0, "Day trading: only stocks on the exchange's Intraday (T+0) list today")
    if u.get("exclude"):
        buys_only.append("Never: " + ", ".join(u["exclude"]))
    if u.get("symbols"):
        buys_only.append("Only these stocks: " + ", ".join(u["symbols"]))
    sells = [cond_words(c, unit) for c in s["exit"]]
    if s.get("stop_loss_pct"):
        sells.insert(0, f"The price falls {s['stop_loss_pct']:g}% below what you paid")
    if s.get("take_profit_pct"):
        sells.append(f"The price rises {s['take_profit_pct']:g}% above what you paid")
    if s.get("max_hold_days"):
        sells.append(f"It has held the stock for {s['max_hold_days']} trading days")
    sz = s["sizing"]
    nothing = []
    if s.get("market_filter"):
        mf = s["market_filter"]
        nothing = [f"Unless {mf['symbol']}: " + "; ".join(cond_words(c) for c in mf["conditions"])
                   + ". Otherwise it sells and keeps cash."]
    out = {
        "Buys only": buys_only,
        "Buys when": [cond_words(c, unit) for c in s["entry"]],
        "How much": [f"Up to {sz['max_positions']} stocks, {sz['pct_per_position']:g}% of your limit each"],
        "Sells when": (sells + _intraday_sells(s)) if intra else (sells or ["Only when you stop the robot"]),
        "Does nothing": nothing or ["No market filter: it can buy in any market"],
    }
    if intra:
        d = s["intraday"]
        out["Day trading"] = [
            f"Checks every {d['bar_minutes']}-minute candle; buys from {d['first_entry']} to {d['last_entry']}",
            ("Keeps today's buys overnight and sells them at the next session (T+1 sell)" if d.get("overnight") else
             f"Sells everything still held by {d['close_all']} (same-day sell): nothing is kept overnight"),
            f"At most {d['max_trades_per_day']} buys a day; never buys the same stock twice in a day",
            (f"Follows the {d['watch']} busiest matching stocks in a random order (new each day)" if d["pick"] == "random"
             else f"Follows the {d['watch']} busiest matching stocks")
            + f"; buys at up to {d['buy_limit_pct']:g}% above the last price",
        ]
        if d.get("hold_minutes") and not d.get("overnight"):
            out["Day trading"].insert(1, f"Sells each stock {d['hold_minutes']} minutes after buying it, whatever the price")
        if d.get("batch"):
            out["Day trading"].insert(1, "Buys in groups: a new group only after the whole last group is sold")
        if d.get("carry_keep"):
            ck = d["carry_keep"]
            by = {"avg_volume": "average volume", "avg_value": "average traded value", "return_pct": "% change"}[ck["by"]]
            out["Day trading"].insert(0, f"First, of the stocks bought on earlier days: keeps the {ck['n']} with the highest "
                                         f"{by} over {ck['days']} days (sold at the next session) and sells the rest")
    return out
