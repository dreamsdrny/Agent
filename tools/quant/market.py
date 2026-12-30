"""量化数据层 (akshare, 免费无需 Key)。

设计要点:
  · 只用稳定的历史K线端点 (stock_zh_a_hist_em) + 代码名称表 (stock_info_a_code_name)
  · 避开易被东财限流的实时 push2 端点; "最新报价" 由最近交易日K线推导
  · 代码名称表本地缓存 7 天 (data/quant/code_name.csv)
  · akshare 懒加载, 不拖慢 Agent 启动
"""

import os
import time
from pathlib import Path

import pandas as pd

os.environ.setdefault("TQDM_DISABLE", "1")  # 关掉 akshare 进度条

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "quant"
CODE_NAME_CACHE = DATA_DIR / "code_name.csv"
_CN_MEM = None

_ADJUST = {"qfq": "qfq", "hfq": "hfq", "none": ""}
_RENAME = {
    "日期": "date", "开盘": "open", "收盘": "close", "最高": "high", "最低": "low",
    "成交量": "volume", "成交额": "amount", "涨跌幅": "pct_chg", "换手率": "turnover",
}
_NUM_COLS = ["open", "close", "high", "low", "volume", "amount", "pct_chg", "turnover"]


def _ak():
    import akshare as ak
    return ak


def _ak_call(fn, *args, **kwargs):
    """调用 akshare, 把东财限流翻译成友好提示 (限流时不重试, 避免延长封禁)。"""
    try:
        return fn(*args, **kwargs)
    except Exception as e:
        if "RateLimit" in type(e).__name__ or "Push2" in type(e).__name__:
            raise RuntimeError(
                "东财行情接口临时限流 (短时间请求过多)。请等待约 5~40 分钟后再试, "
                "期间不要频繁调用行情接口, 否则会延长限流。可稍后重试量化分析。"
            ) from e
        raise


def _code_name_df() -> pd.DataFrame:
    global _CN_MEM
    if _CN_MEM is not None:
        return _CN_MEM
    if CODE_NAME_CACHE.exists() and time.time() - CODE_NAME_CACHE.stat().st_mtime < 7 * 86400:
        _CN_MEM = pd.read_csv(CODE_NAME_CACHE, dtype=str)
        return _CN_MEM
    df = _ak_call(_ak().stock_info_a_code_name)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(CODE_NAME_CACHE, index=False)
    _CN_MEM = df
    return df


def resolve_symbol(keyword: str) -> tuple[str, str]:
    """名称/代码 → (6位代码, 名称)。支持 '600519' / '茅台' / '贵州茅台'。"""
    kw = keyword.strip()
    df = _code_name_df()
    if kw.isdigit() and len(kw) == 6:
        row = df[df["code"] == kw]
        return kw, (row.iloc[0]["name"] if len(row) else kw)
    hit = df[df["name"].str.contains(kw, na=False) | df["code"].str.contains(kw, na=False)]
    if len(hit) == 0:
        raise RuntimeError(f"未找到股票 '{keyword}' (仅限 A 股)")
    exact = hit[hit["name"] == kw]
    row = exact.iloc[0] if len(exact) else hit.iloc[0]
    return str(row["code"]), str(row["name"])


def fetch_kline(code: str, period: str = "daily", count: int = 250, adjust: str = "qfq") -> pd.DataFrame:
    """取K线, 标准化为英文列, 返回最近 count 根。"""
    end = time.strftime("%Y%m%d")
    days = int(count * 1.6) + 40  # 交易日→日历日缓冲
    start = time.strftime("%Y%m%d", time.localtime(time.time() - days * 86400))
    df = _ak_call(
        _ak().stock_zh_a_hist_em,
        symbol=code, period=period, start_date=start, end_date=end,
        adjust=_ADJUST.get(adjust, "qfq"),
    )
    df = df.rename(columns=_RENAME)
    cols = [c for c in ["date", *_NUM_COLS] if c in df.columns]
    df = df[cols].copy()
    df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
    for c in _NUM_COLS:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.tail(count).reset_index(drop=True)


def save_kline_csv(code: str, df: pd.DataFrame, period: str) -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = DATA_DIR / f"{code}_{period}.csv"
    df.to_csv(path, index=False)
    return path


# ================= 工具 =================
from tools.base import Tool, register, truncate  # noqa: E402


@register
class SearchStock(Tool):
    name = "search_stock"
    description = "按名称或代码搜索 A 股, 返回匹配的代码与名称 (如 '茅台'→600519 贵州茅台)。用于把用户说的股票名转成代码。"
    parameters = {
        "type": "object",
        "properties": {"keyword": {"type": "string", "description": "股票名称或代码片段"}},
        "required": ["keyword"],
    }
    risk = "read"

    def execute(self, keyword: str) -> str:
        df = _code_name_df()
        kw = keyword.strip()
        hit = df[df["name"].str.contains(kw, na=False) | df["code"].str.contains(kw, na=False)]
        if len(hit) == 0:
            return f"未找到匹配 '{keyword}' 的 A 股"
        lines = [f"匹配 {len(hit)} 只 (显示前 20):"]
        lines += [f"  {r['code']}  {r['name']}" for _, r in hit.head(20).iterrows()]
        return "\n".join(lines)


@register
class GetKline(Tool):
    name = "get_kline"
    description = (
        "获取 A 股K线 (默认日线前复权), 保存 CSV 并返回最近 10 根与文件路径。"
        "symbol 支持代码或名称。period: daily/weekly/monthly; adjust: qfq前复权/hfq后复权/none不复权。"
        "CSV 可供 run_python 做自定义分析。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "symbol": {"type": "string", "description": "股票代码或名称"},
            "period": {"type": "string", "enum": ["daily", "weekly", "monthly"], "description": "默认 daily"},
            "count": {"type": "integer", "description": "K线根数, 默认 250"},
            "adjust": {"type": "string", "enum": ["qfq", "hfq", "none"], "description": "默认 qfq"},
        },
        "required": ["symbol"],
    }
    risk = "read"

    def execute(self, symbol: str, period="daily", count=250, adjust="qfq") -> str:
        code, name = resolve_symbol(symbol)
        df = fetch_kline(code, period, count, adjust)
        if len(df) == 0:
            return f"{name}({code}) 未取到K线数据"
        path = save_kline_csv(code, df, period)
        tail = df.tail(10).round(2).to_string(index=False)
        return (
            f"{name}({code}) {period} {adjust}  共 {len(df)} 根  "
            f"{df['date'].iloc[0]} ~ {df['date'].iloc[-1]}\n"
            f"最近 10 根:\n{tail}\n完整CSV: {path}"
        )


@register
class GetQuote(Tool):
    name = "get_quote"
    description = "获取个股最新报价 (最近交易日收盘, 含涨跌幅)。基于稳定历史端点, 非实时盘中价。symbol 支持代码或名称。"
    parameters = {
        "type": "object",
        "properties": {"symbol": {"type": "string", "description": "股票代码或名称"}},
        "required": ["symbol"],
    }
    risk = "read"

    def execute(self, symbol: str) -> str:
        code, name = resolve_symbol(symbol)
        df = fetch_kline(code, "daily", 2)
        if len(df) == 0:
            return f"{name}({code}) 无数据"
        r = df.iloc[-1]
        return (
            f"{name}({code})  截至 {r['date']} (最近交易日收盘)\n"
            f"  收盘: {r['close']:.2f}   涨跌幅: {r.get('pct_chg', 0):+.2f}%\n"
            f"  开 {r['open']:.2f} / 高 {r['high']:.2f} / 低 {r['low']:.2f}   成交量 {r['volume']:,.0f} 手"
        )