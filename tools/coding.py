"""代码工具: run_python 直接运行代码, 支撑 "写→跑→读报错→自修复" 循环。"""

import subprocess
import sys
import tempfile
from pathlib import Path

from tools.base import Tool, register, truncate


@register
class RunPython(Tool):
    name = "run_python"
    description = (
        "直接运行一段 Python 代码并返回 stdout/stderr/退出码 (用当前解释器)。"
        "适合验证脚本、数据处理、量化计算。报错时读 traceback 修改代码后重跑 (自修复, 最多 3 轮)。"
        "需要持久化的脚本请先 write_file 再运行。默认超时 60 秒。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "code": {"type": "string", "description": "要执行的 Python 代码"},
            "timeout": {"type": "integer", "description": "超时秒数, 默认 60, 最大 600"},
        },
        "required": ["code"],
    }
    risk = "danger"

    def execute(self, code: str, timeout: int = 60) -> str:
        timeout = max(1, min(int(timeout), 600))
        with tempfile.TemporaryDirectory(prefix="jarvis_py_") as tmp:
            script = Path(tmp) / "snippet.py"
            script.write_text(code, encoding="utf-8")
            try:
                proc = subprocess.run(
                    [sys.executable, str(script)],
                    capture_output=True, timeout=timeout, cwd=tmp,
                )
            except subprocess.TimeoutExpired:
                return f"错误: 代码执行超时 ({timeout} 秒) 被终止"
        stdout = proc.stdout.decode("utf-8", errors="replace").strip()
        stderr = proc.stderr.decode("utf-8", errors="replace").strip()
        parts = [f"exit_code: {proc.returncode}"]
        if stdout:
            parts.append(f"--- stdout ---\n{truncate(stdout, 12_000)}")
        if stderr:
            parts.append(f"--- stderr ---\n{truncate(stderr, 6_000)}")
        if not stdout and not stderr:
            parts.append("(无输出)")
        return "\n".join(parts)