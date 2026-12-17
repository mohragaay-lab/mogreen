"""Technical indicators used by Mo Green systems.

Every function takes a price table (pandas DataFrame with columns
open, high, low, close, volume, indexed by date) and returns a pandas Series
aligned to it. Values are NaN until there is enough history.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    out = s.ewm(span=n, adjust=False, min_periods=n).mean()
    return out


def wilder(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    diff = close.diff()
    gain = wilder(diff.clip(lower=0), n)
    loss = wilder(-diff.clip(upper=0), n)
    rs = gain / loss.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    out[(loss == 0) & gain.notna()] = 100.0
    return out


def true_range(df: pd.DataFrame) -> pd.Series:
    prev = df["close"].shift(1)
    return pd.concat(
        [df["high"] - df["low"], (df["high"] - prev).abs(), (df["low"] - prev).abs()], axis=1
    ).max(axis=1)


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    return wilder(true_range(df), n)


def dmi(df: pd.DataFrame, n: int = 14) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Return (+DI, -DI, ADX)."""
    up = df["high"].diff()
    down = -df["low"].diff()
    plus_dm = pd.Series(np.where((up > down) & (up > 0), up, 0.0), index=df.index)
    minus_dm = pd.Series(np.where((down > up) & (down > 0), down, 0.0), index=df.index)
    tr = wilder(true_range(df), n)
    plus_di = 100 * wilder(plus_dm, n) / tr.replace(0, np.nan)
    minus_di = 100 * wilder(minus_dm, n) / tr.replace(0, np.nan)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    adx = wilder(dx, n)
    return plus_di, minus_di, adx


def psar(df: pd.DataFrame, step: float = 0.02, max_step: float = 0.2) -> pd.Series:
    """Parabolic SAR."""
    high, low = df["high"].to_numpy(float), df["low"].to_numpy(float)
    n = len(df)
    out = np.full(n, np.nan)
    if n < 2:
        return pd.Series(out, index=df.index)
    up = True
    af = step
    ep = high[0]
    sar = low[0]
    for i in range(1, n):
        sar = sar + af * (ep - sar)
        if up:
            sar = min(sar, low[i - 1], low[i - 2] if i > 1 else low[i - 1])
            if low[i] < sar:
                up, sar, ep, af = False, ep, low[i], step
            elif high[i] > ep:
                ep, af = high[i], min(af + step, max_step)
        else:
            sar = max(sar, high[i - 1], high[i - 2] if i > 1 else high[i - 1])
            if high[i] > sar:
                up, sar, ep, af = True, ep, high[i], step
            elif low[i] < ep:
                ep, af = low[i], min(af + step, max_step)
        out[i] = sar
    return pd.Series(out, index=df.index)


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9):
    line = ema(close, fast) - ema(close, slow)
    sig = line.ewm(span=signal, adjust=False, min_periods=signal).mean()
    return line, sig


def compute(df: pd.DataFrame, ind: str, period: int | None = None) -> pd.Series:
    """Compute one named indicator. Raises ValueError on an unknown name."""
    c = df["close"]
    p = period
    if ind in ("close", "open", "high", "low", "volume"):
        return df[ind].astype(float)
    if ind in ("opening_high", "opening_low", "opening_volume"):  # meaningful on today's candles (daytrade.BarEvaluator)
        return df[{"opening_high": "high", "opening_low": "low", "opening_volume": "volume"}[ind]].astype(float)
    if ind == "value":  # traded value in EGP for the day
        return df["close"] * df["volume"]
    if ind == "sma":
        return sma(c, p or 20)
    if ind == "ema":
        return ema(c, p or 21)
    if ind == "rsi":
        return rsi(c, p or 14)
    if ind == "atr":
        return atr(df, p or 14)
    if ind in ("adx", "plus_di", "minus_di"):
        pdi, mdi, adx = dmi(df, p or 14)
        return {"adx": adx, "plus_di": pdi, "minus_di": mdi}[ind]
    if ind == "psar":
        return psar(df)
    if ind in ("macd", "macd_signal"):
        line, sig = macd(c)
        return line if ind == "macd" else sig
    if ind == "highest_close":
        return c.rolling(p or 20, min_periods=p or 20).max()
    if ind == "lowest_close":
        return c.rolling(p or 20, min_periods=p or 20).min()
    if ind == "highest_high":
        return df["high"].rolling(p or 20, min_periods=p or 20).max()
    if ind == "lowest_low":
        return df["low"].rolling(p or 20, min_periods=p or 20).min()
    if ind == "avg_volume":
        return sma(df["volume"].astype(float), p or 20)
    if ind == "avg_value":
        return sma(df["close"] * df["volume"], p or 60)
    if ind == "return_pct":
        return (c / c.shift(p or 20) - 1) * 100
    raise ValueError(f"Unknown indicator: {ind}")


INDICATORS = [
    "close", "open", "high", "low", "volume", "value", "sma", "ema", "rsi", "atr",
    "adx", "plus_di", "minus_di", "psar", "macd", "macd_signal", "highest_close",
    "lowest_close", "highest_high", "lowest_low", "avg_volume", "avg_value", "return_pct",
    "opening_high", "opening_low",  # day trading: high / low of the session's first N minutes ("period")
    "opening_volume",  # day trading: shares traded in the session's first N minutes ("stocks in play" filter)
]
