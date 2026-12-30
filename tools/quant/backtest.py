"""简易策略回测 (单标的、日线、只做多)。

防前视: 信号在 T 日收盘生成, T+1 日才持仓 (position = signal.shift(1))。
含手续费 (按持仓变动双边计)。策略: ma_cross 均线交叉 / rsi 超买超卖 / buy_hold 基准。
"""

import numpy as np
import pandas as pd

from tools.base import Tool, register
from tools.quant.indicators import ma, rsi
from tools.quant.market import fetch_kline, resolve_symbol, save_kline_csv


def _signals(close: pd.Series, strategy: str, fast: int, slow: int,
             rsi_buy: float, rsi_sell: float) -> pd.Series:
    if strategy == "buy_hold":
        return pd.Series(1, index=close.index)
    if strategy == "ma_cross":
        return (ma(close, fast) > ma(close, slow)).astype(int)
    if strategy == "rsi":
        r = rsi(close, 14)
        pos, out = 0, []
        for v in r:
            if pd.notna(v):
                if v < rsi_buy:
                    pos = 1
                elif v > rsi_sell:
                    pos = 0
            out.append(pos)
        return pd.Series(out, index=close.index)
    raise RuntimeError(f"不支持的策略: {strategy} (可选 ma_cross/rsi/buy_hold)")


def backtest(df: pd.DataFrame, strategy="ma_cross", fast=5, slow=20,
             rsi_buy=30, rsi_sell=70, capital=100_000, fee=0.0003) -> dict:
    close = df["close"].reset_index(drop=True)
    raw = _signals(close, strategy, fast, slow, rsi_buy, rsi_sell)
    position = raw.shift(1).fillna(0)          # T+1 执行, 防前视
    ret = close.pct_change().fillna(0)
    turnover = position.diff().abs().fillna(0)
    strat_ret = position * ret - turnover * fee
    equity = capital * (1 + strat_ret).cumprod()

    n = len(df)
    total = equity.iloc[-1] / capital - 1
    annual = (1 + total) ** (252 / max(n, 1)) - 1
    max_dd = (equity / equity.cummax() - 1).min()
    sharpe = (strat_ret.mean() / strat_ret.std() * np.sqrt(252)) if strat_ret.std() > 0 else 0.0
    bh = close.iloc[-1] / close.iloc[0] - 1

    #  round-trip 交易统计 (0→1 进场, 1→0 出场)
    entries = list(np.where((position.diff() > 0))[0])
    exits = list(np.where((position.diff() < 0))[0])
    trades, wins = 0, 0
    for en in entries:
        ex = next((x for x in exits if x > en), None)
        if ex is not None:
            trades += 1
            if close.iloc[ex] > close.iloc[en]:
                wins += 1
    win_rate = wins / trades if trades else 0.0

    return {
        "strategy": strategy, "bars": n,
        "start": df["date"].iloc[0], "end": df["date"].iloc[-1],
        "total_return": total, "annual_return": annual, "max_drawdown": max_dd,
        "sharpe": sharpe, "buy_hold_return": bh, "excess_return": total - bh,
        "trades": trades, "win_rate": win_rate,
        "final_equity": equity.iloc[-1], "capital": capital,
        "equity": equity,
    }


def format_report(m: dict) -> str:
    return (
        f"策略 {m['strategy']}  {m['start']} ~ {m['end']} ({m['bars']} 根K线)\n"
        f"  总收益:   {m['total_return']:+.2%}   (基准买入持有 {m['buy_hold_return']:+.2%})\n"
        f"  超额收益: {m['excess_return']:+.2%}\n"
        f"  年化收益: {m['annual_return']:+.2%}\n"
        f"  最大回撤: {m['max_drawdown']:.2%}\n"
        f"  夏普比率: {m['sharpe']:.2f}\n"
        f"  交易次数: {m['trades']}   胜率: {m['win_rate']:.1%}\n"
        f"  期末资金: {m['final_equity']:,.0f} 元 (本金 {m['capital']:,.0f})"
    )


@register
class BacktestStrategy(Tool):
    name = "backtest_strategy"
    description = (
        "回测交易策略并与买入持有对比。strategy: ma_cross(均线交叉, fast/slow)、"
        "rsi(超买超卖, rsi_buy/rsi_sell)、buy_hold。返回总收益/年化/最大回撤/夏普/胜率等。"
        "信号次日成交防前视, 含手续费。结果仅供参考, 不构成投资建议。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "symbol": {"type": "string", "description": "股票代码或名称"},
            "strategy": {"type": "string", "enum": ["ma_cross", "rsi", "buy_hold"], "description": "默认 ma_cross"},
            "fast": {"type": "integer", "description": "快线周期, 默认 5"},
            "slow": {"type": "integer", "description": "慢线周期, 默认 20"},
            "rsi_buy": {"type": "number", "description": "RSI 低于此值买入, 默认 30"},
            "rsi_sell": {"type": "number", "description": "RSI 高于此值卖出, 默认 70"},
            "count": {"type": "integer", "description": "回测K线根数, 默认 500"},
            "capital": {"type": "number", "description": "初始资金, 默认 100000"},
        },
        "required": ["symbol"],
    }
    risk = "read"

    def execute(self, symbol: str, strategy="ma_cross", fast=5, slow=20,
                rsi_buy=30, rsi_sell=70, count=500, capital=100_000) -> str:
        code, name = resolve_symbol(symbol)
        df = fetch_kline(code, "daily", count)
        if len(df) < slow + 5:
            return f"错误: K线不足 ({len(df)} 根), 无法回测 {strategy}"
        m = backtest(df, strategy, fast, slow, rsi_buy, rsi_sell, capital)
        # 保存净值曲线供 run_python 进一步分析
        eq = pd.DataFrame({"date": df["date"], "equity": m["equity"].values})
        path = save_kline_csv(f"{code}_bt_{strategy}", eq, "daily")
        return f"{name}({code})\n{format_report(m)}\n净值曲线: {path}\n(历史回测仅供参考, 不构成投资建议)"