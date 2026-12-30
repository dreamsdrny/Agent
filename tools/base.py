"""工具基类与注册中心。

每个工具 = 名称 + 描述 + JSON Schema 参数 + execute()。
用 @register 装饰器注册, Agent 启动时自动收集, 新增工具无需改动核心代码。

风险等级:
  read   🟢 只读操作, 直接执行
  write  🟡 写操作, 可通过 AUTO_APPROVE_WRITE 免确认
  danger 🔴 危险操作 (删除/执行命令), 始终需要用户确认
"""

REGISTRY: dict[str, "Tool"] = {}

# 工具结果回传给 LLM 的最大字符数, 防止爆上下文
MAX_RESULT_CHARS = 20_000


def register(cls):
    """类装饰器: 实例化并注册工具。"""
    instance = cls()
    REGISTRY[instance.name] = instance
    return cls


def truncate(text: str, limit: int = MAX_RESULT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... [结果过长, 已截断, 共 {len(text)} 字符]"


class Tool:
    name: str = ""
    description: str = ""
    parameters: dict = {"type": "object", "properties": {}}
    risk: str = "read"

    def execute(self, **kwargs) -> str:
        """执行工具, 返回给 LLM 的文本结果。异常由 Agent 统一捕获。"""
        raise NotImplementedError

    def schema(self) -> dict:
        """生成 OpenAI Function Calling 格式的工具描述。"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }