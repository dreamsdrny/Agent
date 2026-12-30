"""安全网关: 风险分级 + 可插拔确认通道。

风险等级:
  read   🟢 直接放行
  write  🟡 AUTO_APPROVE_WRITE=true 时放行, 否则询问
  danger 🔴 始终询问

确认通道 (ConfirmChannel): 终端 rich 弹窗 / Web 浏览器弹窗, 可扩展语音确认。
ask() 返回: y=允许一次 / a=本会话始终允许该工具 / n=拒绝
"""

import json

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt

RISK_LABEL = {"read": "🟢 只读", "write": "🟡 写入", "danger": "🔴 危险"}


class ConfirmChannel:
    """确认通道接口。"""

    def ask(self, tool_name: str, risk: str, args: dict) -> str:
        raise NotImplementedError


class TerminalChannel(ConfirmChannel):
    """终端确认: rich 面板 + y/a/n 提示。"""

    def __init__(self, console: Console):
        self.console = console

    def ask(self, tool_name: str, risk: str, args: dict) -> str:
        args_text = json.dumps(args, ensure_ascii=False, indent=2)
        if len(args_text) > 1500:
            args_text = args_text[:1500] + "\n... [已截断]"
        self.console.print(
            Panel(
                args_text,
                title=f"{RISK_LABEL.get(risk, risk)} 操作确认: {tool_name}",
                border_style="yellow" if risk == "write" else "red",
            )
        )
        return Prompt.ask(
            "允许执行? [y]一次 / [a]本会话始终允许 / [n]拒绝",
            choices=["y", "a", "n"],
            default="n",
            console=self.console,
        )


class SafetyGate:
    def __init__(self, channel: ConfirmChannel, auto_approve_write: bool = False):
        self.channel = channel
        self.auto_approve_write = auto_approve_write
        self.session_allowed: set[str] = set()  # 用户选择 "始终允许" 的工具

    def check(self, tool, args: dict) -> bool:
        if tool.risk == "read":
            return True
        if tool.risk == "write" and self.auto_approve_write:
            return True
        if tool.name in self.session_allowed:
            return True

        answer = self.channel.ask(tool.name, tool.risk, args)
        if answer == "a":
            self.session_allowed.add(tool.name)
            return True
        return answer == "y"