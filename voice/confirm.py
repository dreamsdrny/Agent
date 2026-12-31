"""语音确认通道 (P3): 危险操作朗读询问 → 听语音回答 确认/取消。

实现 core.safety.ConfirmChannel, 与终端/网页确认共用同一套安全分级逻辑。
回答关键词: 确认/确定/允许/是/好 → y;  始终/一直/都允许 → a;  其余/超时 → n。
"""

import json

from rich.console import Console
from rich.panel import Panel

from core.safety import ConfirmChannel, RISK_LABEL
from voice.asr import create_asr
from voice.recorder import record_utterance
from voice.tts import speak

_YES = ["确认", "确定", "允许", "可以", "执行", "是", "好", "yes", "ok", "confirm", "sure"]
_ALWAYS = ["始终", "一直", "都允许", "每次", "always"]


def _action_summary(tool_name: str, args: dict) -> str:
    """把工具动作转成适合朗读的简短描述。"""
    a = args or {}
    
    # 定义各个工具的解析规则 (Key: 工具名, Value: 处理函数)
    handlers = {
        "delete_file": lambda: f"删除文件 {a.get('path') or '未知路径'}",
        "run_command": lambda: f"执行命令 {str(a.get('command') or '')[:60]}",
        "run_python": lambda: "运行一段 Python 代码",
        "write_file": lambda: f"写入文件 {a.get('path') or '未知路径'}",
        "move_files": lambda: f"移动 {len(a.get('paths') or [])} 个文件到 {a.get('destination') or '未知位置'}",
        "organize_files": lambda: f"整理文件夹 {a.get('directory') or '未知目录'}",
    }

    # 处理鼠标键盘类操作的集合
    ui_actions = {"click", "click_element", "type_text", "hotkey", "press_key", "scroll", "drag"}
    if tool_name in ui_actions:
        return f"操作鼠标键盘 ({tool_name})"

    # 查找对应的处理函数，找不到则使用默认兜底逻辑
    handler = handlers.get(tool_name)
    return handler() if handler else f"{tool_name} 操作"


class VoiceChannel(ConfirmChannel):
    def __init__(self, console: Console, asr=None, listen_sec: float = 12):
        self.console = console
        self.asr = asr or create_asr()
        self.listen_sec = listen_sec

    def ask(self, tool_name: str, risk: str, args: dict) -> str:
        args_text = json.dumps(args, ensure_ascii=False, indent=2)
        if len(args_text) > 1000:
            args_text = args_text[:1000] + "\n... [已截断]"
        self.console.print(
            Panel(args_text,
                  title=f"{RISK_LABEL.get(risk, risk)} 语音确认: {tool_name}",
                  border_style="yellow" if risk == "write" else "red")
        )
        summary = _action_summary(tool_name, args)
        try:
            speak(f"请确认：{summary}。说 确认 执行，说 取消 放弃。")
        except Exception as e:
            self.console.print(f"[yellow]朗读失败 ({e}), 请语音回答 确认 或 取消。[/]")

        wav = record_utterance(wait_sec=self.listen_sec, silence_sec=1.0)
        if wav is None:
            self.console.print("[dim]未回应, 视为取消。[/]")
            return "n"
        try:
            text = self.asr.transcribe(wav).lower()
        except Exception as e:
            self.console.print(f"[yellow]识别失败 ({e}), 视为取消。[/]")
            return "n"
        self.console.print(f"[cyan]语音回应: {text}[/]")
        if any(w in text for w in _ALWAYS):
            return "a"
        if any(w in text for w in _YES):
            return "y"
        return "n"