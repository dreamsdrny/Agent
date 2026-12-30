"""窗口管理: 列出 / 聚焦 / 启动应用。"""

import os
import subprocess

import pyautogui

from tools.base import Tool, register


@register
class ListWindows(Tool):
    name = "list_windows"
    description = "列出当前所有可见窗口的标题和位置大小。"
    parameters = {"type": "object", "properties": {}}
    risk = "read"

    def execute(self) -> str:
        wins = [w for w in pyautogui.getAllWindows() if w.title][:50]
        if not wins:
            return "没有可见窗口"
        lines = [f"共 {len(wins)} 个窗口:"]
        for w in wins:
            lines.append(f"  「{w.title}」 ({w.left},{w.top}) {w.width}x{w.height}"
                         + (" [最小化]" if w.isMinimized else "")
                         + (" [激活]" if w.isActive else ""))
        return "\n".join(lines)


@register
class FocusWindow(Tool):
    name = "focus_window"
    description = "按标题 (子串匹配) 激活窗口到前台, 最小化的会先还原。"
    parameters = {
        "type": "object",
        "properties": {"title": {"type": "string", "description": "窗口标题的一部分"}},
        "required": ["title"],
    }
    risk = "write"

    def execute(self, title: str) -> str:
        for w in pyautogui.getAllWindows():
            if w.title and title.lower() in w.title.lower():
                if w.isMinimized:
                    w.restore()
                w.activate()
                return f"已激活窗口: 「{w.title}」"
        return f"错误: 未找到标题含 '{title}' 的窗口, 先用 list_windows 查看"


@register
class OpenApp(Tool):
    name = "open_app"
    description = "启动应用或打开文件/目录。支持应用名 (notepad、calc、mspaint、explorer) 或完整路径。"
    parameters = {
        "type": "object",
        "properties": {"target": {"type": "string", "description": "应用名或文件/目录路径"}},
        "required": ["target"],
    }
    risk = "write"

    def execute(self, target: str) -> str:
        if os.path.exists(target):
            os.startfile(target)  # noqa: S606 (Windows 关联打开)
            return f"已打开: {target}"
        safe = target.replace("'", "''")
        subprocess.Popen(
            ["powershell", "-NoProfile", "-Command", f"Start-Process '{safe}'"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return f"已尝试启动: {target} (用 list_windows / wait 确认是否打开)"