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
}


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
    return s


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
}
OP_WORDS = {">": "is above", "<": "is below", ">=": "is at or above", "<=": "is at or below",
            "crosses_above": "crosses above", "crosses_below": "crosses below"}


def expr_words(e: Any) -> str:
    if isinstance(e, (int, float)):
        return f"{e:g}"
    name = NAMES.get(e["ind"], e["ind"])
    p = e.get("period")
    if e["ind"] in ("sma", "ema", "rsi", "atr", "adx", "plus_di", "minus_di") and p:
        text = f"{name}{p}"
    elif p and name.endswith("last"):
        text = f"{name} {p} days"
    else:
        text = name
    if e.get("mult") not in (None, 1):
        text = f"{e['mult']:g}× the {text}"
    if e.get("shift"):
        text += f" ({e['shift']} days ago)"
    return text


def cond_words(c: dict) -> str:
    text = f"{expr_words(c['left'])} {OP_WORDS[c['op']]} {expr_words(c['right'])}"
    if c.get("for_days", 1) > 1:
        text += f" for {c['for_days']} days in a row"
    return text[0].upper() + text[1:]


def describe(s: dict) -> dict[str, list[str]]:
    """The system in plain words, for the Review screen."""
    u = s["universe"]
    buys_only = [f"Stocks trading over EGP {u['min_avg_value_egp'] / 1e6:g}M a day on average"]
    if u.get("symbols"):
        buys_only.append("Only these stocks: " + ", ".join(u["symbols"]))
    sells = [cond_words(c) for c in s["exit"]]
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
    return {
        "Buys only": buys_only,
        "Buys when": [cond_words(c) for c in s["entry"]],
        "How much": [f"Up to {sz['max_positions']} stocks, {sz['pct_per_position']:g}% of your limit each"],
        "Sells when": sells or ["Only when you stop the robot"],
        "Does nothing": nothing or ["No market filter: it can buy in any market"],
    }
