"""OpenAI 兼容 LLM 客户端: 流式输出 + 工具调用 + 自动重试。

只依赖 OpenAI 协议, 改 .env 即可切换 DeepSeek / Qwen / GPT / Ollama。
"""

import time

from openai import APIConnectionError, APITimeoutError, OpenAI, RateLimitError

RETRYABLE = (APIConnectionError, APITimeoutError, RateLimitError)
MAX_RETRIES = 3


class LLMClient:
    def __init__(self, base_url: str, api_key: str, model: str):
        self.client = OpenAI(base_url=base_url, api_key=api_key, timeout=120)
        self.model = model

    def chat_stream(self, messages: list[dict], tools: list[dict], on_text=None) -> dict:
        """流式请求一次补全。

        文本增量通过 on_text 回调实时输出;
        返回组装好的 assistant 消息 (含 content 和 tool_calls), 可直接入历史。
        """
        kwargs = {"model": self.model, "messages": messages, "stream": True}
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        last_err = None
        for attempt in range(MAX_RETRIES):
            try:
                return self._stream_once(kwargs, on_text)
            except RETRYABLE as e:
                last_err = e
                if attempt < MAX_RETRIES - 1:
                    time.sleep(2 ** attempt)
        raise last_err

    def summarize(self, prompt: str, max_tokens: int = 800) -> str:
        """非流式补全, 用于上下文摘要等内部任务。"""
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens,
        )
        return resp.choices[0].message.content or ""

    def _stream_once(self, kwargs: dict, on_text) -> dict:
        content_parts: list[str] = []
        tool_calls: dict[int, dict] = {}

        stream = self.client.chat.completions.create(**kwargs)
        for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta is None:
                continue
            # 文本增量
            if delta.content:
                content_parts.append(delta.content)
                if on_text:
                    on_text(delta.content)
            # 工具调用增量 (按 index 分片拼接)
            for tc in delta.tool_calls or []:
                slot = tool_calls.setdefault(
                    tc.index,
                    {"id": "", "type": "function",
                     "function": {"name": "", "arguments": ""}},
                )
                if tc.id:
                    slot["id"] = tc.id
                if tc.function:
                    if tc.function.name:
                        slot["function"]["name"] += tc.function.name
                    if tc.function.arguments:
                        slot["function"]["arguments"] += tc.function.arguments

        msg: dict = {"role": "assistant", "content": "".join(content_parts) or None}
        if tool_calls:
            msg["tool_calls"] = [tool_calls[i] for i in sorted(tool_calls)]
        return msg