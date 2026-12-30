"""鼠标键盘输入工具。全部 🔴 danger 级 + 经过 core.guard 五重保护。

中文输入: pyautogui.write 只支持 ASCII, 非 ASCII 文本自动走剪贴板粘贴 (会覆盖剪贴板)。
"""

import time

import pyautogui
import pyperclip

from core.guard import GUARD
from tools.base import Tool, register

pyautogui.FAILSAFE = True   # 鼠标甩到屏幕左上角 → 立即中断
pyautogui.PAUSE = 0.05      # 精细间隔由 GUARD 统一控制


@register
class Click(Tool):
    name = "click"
    description = "在屏幕坐标 (x,y) 点击鼠标。优先用 click_element(元素编号) 更可靠; 坐标可从 get_ui_tree 或视觉模型获得。"
    parameters = {
        "type": "object",
        "properties": {
            "x": {"type": "integer"}, "y": {"type": "integer"},
            "button": {"type": "string", "enum": ["left", "right", "middle"], "description": "默认 left"},
            "clicks": {"type": "integer", "description": "点击次数, 2=双击, 默认 1"},
        },
        "required": ["x", "y"],
    }
    risk = "danger"

    def execute(self, x: int, y: int, button: str = "left", clicks: int = 1) -> str:
        GUARD.before_action("click", {"x": x, "y": y, "button": button, "clicks": clicks})
        pyautogui.click(x=x, y=y, button=button, clicks=clicks)
        return f"已{('双击' if clicks == 2 else '点击')} ({x},{y}) {button}"


@register
class TypeText(Tool):
    name = "type_text"
    description = "输入文本。ASCII 逐字键入; 中文等其他文本自动用剪贴板粘贴 (会覆盖当前剪贴板内容)。输入前先点击目标输入框。"
    parameters = {
        "type": "object",
        "properties": {"text": {"type": "string", "description": "要输入的文本"}},
        "required": ["text"],
    }
    risk = "danger"

    def execute(self, text: str) -> str:
        GUARD.before_action("type_text", {"chars": len(text), "preview": text[:50]})
        if all(ord(c) < 128 for c in text):
            pyautogui.write(text, interval=0.02)
            return f"已键入 {len(text)} 个字符"
        pyperclip.copy(text)
        pyautogui.hotkey("ctrl", "v")
        return f"已通过剪贴板粘贴 {len(text)} 个字符"


@register
class PressKey(Tool):
    name = "press_key"
    description = "按单个键: enter / tab / esc / backspace / delete / up / down / left / right / home / end / f1-f12 / win 等。"
    parameters = {
        "type": "object",
        "properties": {"key": {"type": "string", "description": "键名"}},
        "required": ["key"],
    }
    risk = "danger"

    def execute(self, key: str) -> str:
        GUARD.before_action("press_key", {"key": key})
        pyautogui.press(key)
        return f"已按键: {key}"


@register
class Hotkey(Tool):
    name = "hotkey"
    description = "组合键, 如 [\"ctrl\",\"s\"] 保存、[\"alt\",\"tab\"] 切窗口、[\"win\",\"d\"] 显示桌面。"
    parameters = {
        "type": "object",
        "properties": {
            "keys": {"type": "array", "items": {"type": "string"}, "description": "按顺序的键名列表"},
        },
        "required": ["keys"],
    }
    risk = "danger"

    def execute(self, keys: list[str]) -> str:
        GUARD.before_action("hotkey", {"keys": keys})
        pyautogui.hotkey(*keys)
        return f"已按组合键: {'+'.join(keys)}"


@register
class Scroll(Tool):
    name = "scroll"
    description = "滚动滚轮。clicks 正数向上、负数向下; 可指定位置 (先移动再滚)。"
    parameters = {
        "type": "object",
        "properties": {
            "clicks": {"type": "integer", "description": "滚动格数, 正=上 负=下"},
            "x": {"type": "integer"}, "y": {"type": "integer"},
        },
        "required": ["clicks"],
    }
    risk = "danger"

    def execute(self, clicks: int, x: int | None = None, y: int | None = None) -> str:
        GUARD.before_action("scroll", {"clicks": clicks, "x": x, "y": y})
        if x is not None and y is not None:
            pyautogui.scroll(clicks, x=x, y=y)
        else:
            pyautogui.scroll(clicks)
        return f"已滚动 {clicks} 格"


@register
class Drag(Tool):
    name = "drag"
    description = "按住左键从 (x1,y1) 拖拽到 (x2,y2)。"
    parameters = {
        "type": "object",
        "properties": {
            "x1": {"type": "integer"}, "y1": {"type": "integer"},
            "x2": {"type": "integer"}, "y2": {"type": "integer"},
            "duration": {"type": "number", "description": "拖拽耗时秒, 默认 0.5"},
        },
        "required": ["x1", "y1", "x2", "y2"],
    }
    risk = "danger"

    def execute(self, x1: int, y1: int, x2: int, y2: int, duration: float = 0.5) -> str:
        GUARD.before_action("drag", {"from": [x1, y1], "to": [x2, y2]})
        pyautogui.moveTo(x1, y1)
        pyautogui.drag(x2 - x1, y2 - y1, duration=max(0.1, duration), button="left")
        return f"已拖拽 ({x1},{y1}) → ({x2},{y2})"


@register
class Wait(Tool):
    name = "wait"
    description = "等待若干秒 (等窗口加载/动画完成), 最长 10 秒。"
    parameters = {
        "type": "object",
        "properties": {"seconds": {"type": "number", "description": "等待秒数"}},
        "required": ["seconds"],
    }
    risk = "read"

    def execute(self, seconds: float) -> str:
        time.sleep(max(0, min(float(seconds), 10)))
        return f"已等待 {seconds} 秒"


@register
class EmergencyStop(Tool):
    name = "emergency_stop"
    description = "立即冻结所有鼠标键盘操作 (等同 Ctrl+Alt+Q)。用户说'停下/别动了'时调用。"
    parameters = {"type": "object", "properties": {}}
    risk = "read"

    def execute(self) -> str:
        GUARD.stop()
        return "已紧急停止。所有输入动作被冻结, 需用户明确同意后调用 resume_control 恢复。"


@register
class ResumeControl(Tool):
    name = "resume_control"
    description = "解除紧急停止, 恢复电脑控制。必须在用户明确同意后调用。"
    parameters = {"type": "object", "properties": {}}
    risk = "write"

    def execute(self) -> str:
        GUARD.resume()
        return "已恢复电脑控制。"