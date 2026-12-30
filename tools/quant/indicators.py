"""技术指标计算 (pandas 向量化)。

MACD 采用国内惯例: 柱 = 2 × (DIF − DEA)。
RSI 用 Wilder 平滑; KDJ 用 9 日 RSV + 3 日平滑。
"""

import numpy as np
import pandas as pd

from tools.base import Tool, register
from tools.quant.market import fetch_kline, resolve_symbol


def ma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def macd(close: pd.Series, fast=12, slow=26, signal=9) -> pd.DataFrame:
    dif = ema(close, fast) - ema(close, slow)
    dea = ema(dif, signal)
    return pd.DataFrame({"DIF": dif, "DEA": dea, "MACD": 2 * (dif - dea)})


def rsi(close: pd.Series, n=14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / n, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / n, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    out = out.mask(avg_loss.eq(0) & avg_gain.gt(0), 100.0)
    out = out.mask(avg_loss.eq(0) & avg_gain.eq(0), 50.0)
    return out


def kdj(df: pd.DataFrame, n=9) -> pd.DataFrame:
    low_n = df["low"].rolling(n).min()
    high_n = df["high"].rolling(n).max()
    rsv = ((df["close"] - low_n) / (high_n - low_n) * 100).fillna(50)
    k = rsv.ewm(com=2, adjust=False).mean()  # K = 2/3·prevK + 1/3·RSV
    d = k.ewm(com=2, adjust=False).mean()
    return pd.DataFrame({"K": k, "D": d, "J": 3 * k - 2 * d})


def boll(close: pd.Series, n=20, k=2) -> pd.DataFrame:
    mid = ma(close, n)
    std = close.rolling(n).std()
    return pd.DataFrame({"MID": mid, "UPPER": mid + k * std, "LOWER": mid - k * std})


def compute(df: pd.DataFrame, indicator: str, p: dict) -> pd.DataFrame:
    ind = indicator.upper()
    close = df["close"]
    if ind == "MA":
        return pd.DataFrame({f"MA{p.get('n', 5)}": ma(close, p.get("n", 5))})
    if ind == "EMA":
        return pd.DataFrame({f"EMA{p.get('n', 12)}": ema(close, p.get("n", 12))})
    if ind == "MACD":
        return macd(close, p.get("fast", 12), p.get("slow", 26), p.get("signal", 9))
    if ind == "RSI":
        return pd.DataFrame({f"RSI{p.get('n', 14)}": rsi(close, p.get("n", 14))})
    if ind == "KDJ":
        return kdj(df, p.get("n", 9))
    if ind == "BOLL":
        return boll(close, p.get("n", 20), p.get("k", 2))
    raise RuntimeError(f"不支持的指标: {indicator} (可选 MA/EMA/MACD/RSI/KDJ/BOLL)")


@register
class CalcIndicator(Tool):
    name = "calc_indicator"
    description = (
        "计算技术指标并返回最新值与近期序列。indicator: MA/EMA/MACD/RSI/KDJ/BOLL。"
        "params 例: MA={\"n\":20}, MACD={\"fast\":12,\"slow\":26,\"signal\":9}, RSI={\"n\":14}。"
        "symbol 支持代码或名称(如 600519 / 茅台)。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "symbol": {"type": "string", "description": "股票代码或名称"},
            "indicator": {"type": "string", "description": "MA/EMA/MACD/RSI/KDJ/BOLL"},
            "period": {"type": "string", "enum": ["daily", "weekly", "monthly"], "description": "默认 daily"},
            "count": {"type": "integer", "description": "K线根数, 默认 250"},
            "params": {"type": "object", "description": "指标参数, 如 {\"n\":20}"},
        },
        "required": ["symbol", "indicator"],
    }
    risk = "read"

    def execute(self, symbol: str, indicator: str, period: str = "daily",
                count: int = 250, params: dict | None = None) -> str:
        code, name = resolve_symbol(symbol)
        df = fetch_kline(code, period, count)
        result = compute(df, indicator, params or {})
        latest = result.iloc[-1]
        vals = ", ".join(f"{c}={latest[c]:.3f}" for c in result.columns if pd.notna(latest[c]))
        tail = pd.concat([df[["date", "close"]], result], axis=1).tail(8)
        lines = [
            f"{name}({code}) {indicator} {period}  最新({df['date'].iloc[-1]}): {vals}",
            "近 8 日:",
            tail.round(3).to_string(index=False),
        ]
        return "\n".join(lines)