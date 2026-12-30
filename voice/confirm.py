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
    if tool_name == "delete_file":
        return f"删除文件 {a.get('path', '')}"
    if tool_name == "run_command":
        return f"执行命令 {str(a.get('command', ''))[:60]}"
    if tool_name == "run_python":
        return "运行一段 Python 代码"
    if tool_name == "write_file":
        return f"写入文件 {a.get('path', '')}"
    if tool_name == "move_files":
        return f"移动 {len(a.get('paths', []))} 个文件到 {a.get('destination', '')}"
    if tool_name in ("click", "click_element", "type_text", "hotkey", "press_key", "scroll", "drag"):
        return f"操作鼠标键盘 ({tool_name})"
    if tool_name == "organize_files":
        return f"整理文件夹 {a.get('directory', '')}"
    return f"{tool_name} 操作"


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