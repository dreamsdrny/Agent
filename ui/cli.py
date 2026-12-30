"""CLI 交互层: rich 终端渲染。

· LLM 回答以 Markdown 实时流式渲染
· 工具调用过程可视化 (参数面板 + 结果预览)
· 内置命令: /help /tools /clear /exit
"""

import json

from rich.console import Console
from rich.live import Live
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table

from tools.base import REGISTRY

BANNER = r"""
     ██╗ █████╗ ██████╗ ██╗   ██╗██╗███████╗
     ██║██╔══██╗██╔══██╗██║   ██║██║██╔════╝
     ██║███████║██████╔╝██║   ██║██║███████╗
██   ██║██╔══██║██╔══██╗╚██╗ ██╔╝██║╚════██║
╚█████╔╝██║  ██║██║  ██║ ╚████╔╝ ██║███████║
 ╚════╝ ╚═╝  ╚═╝╚═╝  ╚═╝  ╚═══╝  ╚═╝╚══════╝
"""

HELP_TEXT = """\
[bold]内置命令[/]
  /help    显示帮助
  /tools   列出可用工具
  /clear   清空对话历史 (开新对话)
  /new     开启新对话
  /sessions  列出已保存的历史会话
  /load <id> 恢复指定历史会话
  /delete <id> 删除指定会话
  /exit    退出 (Ctrl+C 亦可)

直接输入自然语言即可, 例如:
  · 看看当前目录有什么文件
  · 写一个 Python 脚本统计文本词频并运行
  · 把 D:\\Downloads 里的 PDF 都移到 D:\\Docs
  · 整理 D:\\Downloads 文件夹 / 找出重复文件
"""


class CLI:
    """实现 Agent 所需的回调: on_text / on_tool_call / on_tool_result。"""

    def __init__(self, console: Console):
        self.console = console
        self._live: Live | None = None
        self._buf = ""

    # ---- Agent 回调 ----

    def on_text(self, delta: str):
        self._buf += delta
        if self._live is None:
            self._live = Live(
                Markdown(self._buf),
                console=self.console,
                refresh_per_second=8,
                vertical_overflow="visible",
            )
            self._live.start()
        else:
            self._live.update(Markdown(self._buf))

    def on_tool_call(self, name: str, args: dict):
        self._stop_live()
        args_text = json.dumps(args, ensure_ascii=False, indent=2)
        if len(args_text) > 800:
            args_text = args_text[:800] + "\n... [已截断]"
        self.console.print(
            Panel(args_text, title=f"🔧 调用工具: {name}", border_style="blue", expand=False)
        )

    def on_tool_result(self, name: str, result: str, ok: bool):
        preview = result if len(result) <= 400 else result[:400] + " ..."
        style = "dim" if ok else "red"
        icon = "✔" if ok else "✘"
        self.console.print(f"  [{style}]{icon} {name} → {preview}[/]\n")

    def finish_turn(self):
        """一轮对话结束, 收尾流式渲染。"""
        self._stop_live()

    def _stop_live(self):
        if self._live is not None:
            self._live.stop()
            self._live = None
        self._buf = ""

    # ---- 界面 ----

    def show_banner(self, model: str, base_url: str):
        self.console.print(BANNER, style="bold cyan", highlight=False)
        self.console.print(
            f"  个人 AI 助手  ·  模型: [bold]{model}[/]  ·  接口: {base_url}",
            style="dim",
        )
        self.console.print("  输入 /help 查看帮助, /exit 退出\n", style="dim")

    def show_help(self):
        self.console.print(HELP_TEXT)

    def show_tools(self):
        table = Table(title="可用工具", show_lines=False)
        table.add_column("名称", style="cyan")
        table.add_column("风险")
        table.add_column("说明")
        risk_style = {"read": "green", "write": "yellow", "danger": "red"}
        for t in REGISTRY.values():
            table.add_row(
                t.name,
                f"[{risk_style.get(t.risk, 'white')}]{t.risk}[/]",
                t.description,
            )
        self.console.print(table)

    def show_sessions(self, store):
        if store is None:
            self.console.print("[yellow]会话保存未启用 (启动时加了 --no-save)。[/]")
            return
        sessions = store.list()
        if not sessions:
            self.console.print("[dim]暂无历史会话。[/]")
            return
        import time
        table = Table(title="历史会话 (/load <id> 恢复)", show_lines=False)
        table.add_column("id", style="cyan")
        table.add_column("标题")
        table.add_column("消息数", justify="right")
        table.add_column("最近更新", style="dim")
        for s in sessions[:30]:
            updated = time.strftime("%m-%d %H:%M", time.localtime(s["updated_at"]))
            table.add_row(s["id"], s["title"], str(s["n"]), updated)
        self.console.print(table)

    def prompt(self) -> str:
        return self.console.input("\n[bold cyan]你 ›[/] ").strip()