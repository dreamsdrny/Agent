"""上下文管理: 估算 token + 超长自动摘要压缩。

压缩策略 (保证 ReAct 历史完整):
  · 保留 system 提示词与最近若干条消息
  · 在 "user 消息边界" 处切割, 绝不拆散 assistant(tool_calls)+tool 结果组
  · 把被裁掉的旧对话交给 LLM 摘要成一条备注, 注入历史开头
"""

import json

# 触发压缩的估算 token 阈值 / 至少保留的最近消息数
DEFAULT_MAX_TOKENS = 24_000
KEEP_RECENT = 8

SUMMARIZE_PROMPT = (
    "请把下面的对话历史压缩成简洁摘要, 保留: 用户的目标与偏好、已完成的关键操作及结果、"
    "重要的文件路径/数据/结论、尚未完成的事项。用中文, 不超过 300 字, 直接输出摘要。\n\n"
)


def estimate_tokens(messages: list[dict]) -> int:
    """粗估 token: 中文约 1 字/ token, 其他约 4 字符/ token。"""
    total = 0.0
    for m in messages:
        text = str(m.get("content") or "")
        if m.get("tool_calls"):
            text += json.dumps(m["tool_calls"], ensure_ascii=False)
        cjk = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
        total += cjk + (len(text) - cjk) / 4
    return int(total)


def _render_transcript(messages: list[dict], limit: int = 12_000) -> str:
    lines = []
    for m in messages:
        role = m.get("role")
        content = str(m.get("content") or "")
        if role == "user":
            lines.append(f"用户: {content}")
        elif role == "assistant":
            if content:
                lines.append(f"助手: {content}")
            for tc in m.get("tool_calls") or []:
                fn = tc.get("function", {})
                lines.append(f"助手调用工具: {fn.get('name')}({fn.get('arguments', '')[:200]})")
        elif role == "tool":
            lines.append(f"工具结果: {content[:500]}")
    text = "\n".join(lines)
    return text[:limit]


def compress_messages(messages: list[dict], llm,
                      max_tokens: int = DEFAULT_MAX_TOKENS,
                      keep_recent: int = KEEP_RECENT) -> list[dict]:
    """超预算则压缩; 否则原样返回。压缩失败时安全降级为不压缩。"""
    if estimate_tokens(messages) <= max_tokens:
        return messages
    if len(messages) <= keep_recent + 2:
        return messages

    # 从尾部往前找一个 user 边界作为切割点, 保证保留 >= keep_recent 条
    cut = None
    for i in range(len(messages) - keep_recent, 1, -1):
        if messages[i].get("role") == "user":
            cut = i
            break
    if not cut or cut <= 1:
        return messages

    old, recent = messages[1:cut], messages[cut:]
    try:
        summary = llm.summarize(SUMMARIZE_PROMPT + _render_transcript(old))
    except Exception:
        return messages  # 摘要失败不影响主流程
    if not summary:
        return messages

    note = {"role": "user", "content": f"[以下是之前对话的摘要, 供参考]\n{summary}"}
    return [messages[0], note] + recent