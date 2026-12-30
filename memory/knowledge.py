"""长期记忆 (P2): 跨会话保存用户偏好与事实, 注入系统提示词。

JSON 存储 (data/knowledge.json), 零依赖。与 sessions.py 的"对话历史"互补:
sessions 记"聊过什么", knowledge 记"用户是谁/偏好什么"。
"""

import json
import time
import uuid
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "knowledge.json"


class KnowledgeStore:
    def __init__(self, path: str | Path = DEFAULT_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._items: list[dict] = []
        if self.path.exists():
            try:
                self._items = json.loads(self.path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                self._items = []

    def _flush(self):
        self.path.write_text(json.dumps(self._items, ensure_ascii=False, indent=2), encoding="utf-8")

    def remember(self, content: str, category: str = "general") -> dict:
        item = {
            "id": uuid.uuid4().hex[:8],
            "content": content.strip(),
            "category": category,
            "created": time.strftime("%Y-%m-%d %H:%M"),
        }
        self._items.append(item)
        self._flush()
        return item

    def recall(self, query: str = "") -> list[dict]:
        if not query:
            return list(self._items)
        q = query.lower()
        return [it for it in self._items
                if q in it["content"].lower() or q in it["category"].lower()]

    def forget(self, item_id: str) -> bool:
        before = len(self._items)
        self._items = [it for it in self._items if it["id"] != item_id]
        if len(self._items) < before:
            self._flush()
            return True
        return False

    def render(self, limit: int = 30, max_chars: int = 2000) -> str:
        """渲染成注入系统提示词的文本 (取最近 limit 条, 截断防膨胀)。"""
        if not self._items:
            return ""
        lines = [f"- [{it['category']}] {it['content']}" for it in self._items[-limit:]]
        text = "\n".join(lines)
        return text[:max_chars]


default_store = KnowledgeStore()