"""长期记忆工具: 记住 / 回忆 / 遗忘 用户偏好与事实。"""

from memory.knowledge import default_store
from tools.base import Tool, register


@register
class Remember(Tool):
    name = "remember"
    description = (
        "把关于用户的长期事实/偏好存入记忆 (跨会话生效), 如 '用户偏好 Python'、'文档放 D:\\Docs'、"
        "\"用户做 A 股量化\"。category 可选: preference/path/fact/project。不要记临时任务细节。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "content": {"type": "string", "description": "要记住的事实或偏好"},
            "category": {"type": "string", "description": "分类, 默认 general"},
        },
        "required": ["content"],
    }
    risk = "write"

    def execute(self, content: str, category: str = "general") -> str:
        item = default_store.remember(content, category)
        return f"已记住 [{item['id']}] ({item['category']}): {item['content']}"


@register
class Recall(Tool):
    name = "recall"
    description = "回忆长期记忆。query 为空则列出全部; 否则按关键词过滤。"
    parameters = {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "关键词, 缺省=全部"}},
        "required": [],
    }
    risk = "read"

    def execute(self, query: str = "") -> str:
        items = default_store.recall(query)
        if not items:
            return "没有相关记忆" if query else "长期记忆为空"
        return "\n".join(f"[{it['id']}] ({it['category']}) {it['content']}  @{it['created']}" for it in items)


@register
class ForgetMemory(Tool):
    name = "forget_memory"
    description = "按 id 删除一条长期记忆 (id 见 recall)。"
    parameters = {
        "type": "object",
        "properties": {"item_id": {"type": "string", "description": "记忆 id"}},
        "required": ["item_id"],
    }
    risk = "write"

    def execute(self, item_id: str) -> str:
        return "已删除该记忆" if default_store.forget(item_id) else f"未找到 id={item_id}"