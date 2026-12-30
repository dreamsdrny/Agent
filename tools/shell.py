"""Shell 工具: 在 Windows PowerShell 中执行命令。"""

import subprocess

from tools.base import Tool, register, truncate


@register
class RunCommand(Tool):
    name = "run_command"
    description = (
        "在 PowerShell 中执行命令并返回输出。适合运行脚本、安装依赖、查看系统信息、"
        "git 操作等。危险命令需用户确认。默认超时 60 秒。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "command": {"type": "string", "description": "要执行的 PowerShell 命令"},
            "workdir": {"type": "string", "description": "工作目录, 默认当前目录"},
            "timeout": {"type": "integer", "description": "超时秒数, 默认 60, 最大 600"},
        },
        "required": ["command"],
    }
    risk = "danger"

    def execute(self, command: str, workdir: str = ".", timeout: int = 60) -> str:
        timeout = max(1, min(int(timeout), 600))
        # 强制 PowerShell 以 UTF-8 输出, 避免中文乱码
        wrapped = "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; " + command
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", wrapped],
                capture_output=True,
                timeout=timeout,
                cwd=workdir,
            )
        except subprocess.TimeoutExpired:
            return f"错误: 命令超时 ({timeout} 秒) 被终止: {command}"
        except FileNotFoundError:
            return "错误: 找不到 powershell, 请确认系统环境"

        stdout = proc.stdout.decode("utf-8", errors="replace").strip()
        stderr = proc.stderr.decode("utf-8", errors="replace").strip()
        parts = [f"exit_code: {proc.returncode}"]
        if stdout:
            parts.append(f"--- stdout ---\n{truncate(stdout, 12_000)}")
        if stderr:
            parts.append(f"--- stderr ---\n{truncate(stderr, 4_000)}")
        if not stdout and not stderr:
            parts.append("(无输出)")
        return "\n".join(parts)