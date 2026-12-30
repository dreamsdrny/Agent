"""文件系统工具: 读 / 写 / 列目录 / 搜索 / 移动 / 删除。"""

import shutil
from pathlib import Path

from tools.base import Tool, register, truncate


def _resolve(path: str) -> Path:
    """相对路径基于当前工作目录解析。"""
    return Path(path).expanduser().resolve()


@register
class ReadFile(Tool):
    name = "read_file"
    description = "读取文本文件内容。适合查看代码、配置、文档等。"
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "文件路径 (绝对或相对)"},
        },
        "required": ["path"],
    }
    risk = "read"

    def execute(self, path: str) -> str:
        p = _resolve(path)
        if not p.is_file():
            return f"错误: 文件不存在: {p}"
        text = p.read_text(encoding="utf-8", errors="replace")
        return f"文件: {p} ({p.stat().st_size} 字节)\n\n{truncate(text, 15_000)}"


@register
class WriteFile(Tool):
    name = "write_file"
    description = "写入文本文件 (覆盖已有内容), 自动创建父目录。适合写代码、生成文档。"
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "目标文件路径"},
            "content": {"type": "string", "description": "要写入的完整内容"},
        },
        "required": ["path", "content"],
    }
    risk = "write"

    def execute(self, path: str, content: str) -> str:
        p = _resolve(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return f"已写入 {p} ({len(content)} 字符, {p.stat().st_size} 字节)"


@register
class ListDirectory(Tool):
    name = "list_directory"
    description = "列出目录下的文件和子目录, 含大小信息。"
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "目录路径, 默认当前目录"},
        },
        "required": [],
    }
    risk = "read"

    def execute(self, path: str = ".") -> str:
        p = _resolve(path)
        if not p.is_dir():
            return f"错误: 目录不存在: {p}"
        lines = [f"目录: {p}"]
        entries = sorted(p.iterdir(), key=lambda x: (x.is_file(), x.name.lower()))
        for e in entries[:300]:
            if e.is_dir():
                lines.append(f"  [DIR]  {e.name}/")
            else:
                lines.append(f"  [FILE] {e.name}  ({e.stat().st_size:,} 字节)")
        if len(entries) > 300:
            lines.append(f"  ... 共 {len(entries)} 项, 仅显示前 300 项")
        return "\n".join(lines)


@register
class FindFiles(Tool):
    name = "find_files"
    description = "按通配符模式搜索文件, 如 *.pdf、report_*.xlsx。支持递归子目录。"
    parameters = {
        "type": "object",
        "properties": {
            "pattern": {"type": "string", "description": "通配符模式, 如 *.pdf"},
            "directory": {"type": "string", "description": "搜索起始目录, 默认当前目录"},
            "recursive": {"type": "boolean", "description": "是否递归子目录, 默认 true"},
        },
        "required": ["pattern"],
    }
    risk = "read"

    def execute(self, pattern: str, directory: str = ".", recursive: bool = True) -> str:
        p = _resolve(directory)
        if not p.is_dir():
            return f"错误: 目录不存在: {p}"
        it = p.rglob(pattern) if recursive else p.glob(pattern)
        matches = [m for m in it if m.is_file()][:200]
        if not matches:
            return f"在 {p} 中未找到匹配 '{pattern}' 的文件"
        lines = [f"找到 {len(matches)} 个文件 (上限200):"]
        lines += [f"  {m}  ({m.stat().st_size:,} 字节)" for m in matches]
        return "\n".join(lines)


@register
class MoveFiles(Tool):
    name = "move_files"
    description = "批量移动文件到目标目录 (自动创建), 也可用于重命名 (单个文件时目标可为新文件名)。"
    parameters = {
        "type": "object",
        "properties": {
            "paths": {
                "type": "array",
                "items": {"type": "string"},
                "description": "要移动的文件路径列表",
            },
            "destination": {"type": "string", "description": "目标目录 (或单文件时的目标路径)"},
        },
        "required": ["paths", "destination"],
    }
    risk = "write"

    def execute(self, paths: list[str], destination: str) -> str:
        dest = _resolve(destination)
        # 单文件且目标不像已存在目录 → 视为重命名/指定目标文件
        single_target = len(paths) == 1 and not dest.is_dir() and not destination.endswith(("/", "\\"))
        if not single_target:
            dest.mkdir(parents=True, exist_ok=True)
        results, errors = [], []
        for src_str in paths:
            src = _resolve(src_str)
            if not src.is_file():
                errors.append(f"{src}: 不存在")
                continue
            target = dest if single_target else dest / src.name
            if target.exists():
                errors.append(f"{src.name}: 目标已存在 {target}")
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(target))
            results.append(f"{src} → {target}")
        out = [f"成功移动 {len(results)} 个文件:"] + results
        if errors:
            out += [f"失败 {len(errors)} 个:"] + errors
        return "\n".join(out)


@register
class DeleteFile(Tool):
    name = "delete_file"
    description = "删除单个文件 (不可恢复, 需用户确认)。"
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "要删除的文件路径"},
        },
        "required": ["path"],
    }
    risk = "danger"

    def execute(self, path: str) -> str:
        p = _resolve(path)
        if not p.is_file():
            return f"错误: 文件不存在: {p}"
        size = p.stat().st_size
        p.unlink()
        return f"已删除 {p} ({size:,} 字节)"