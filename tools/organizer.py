"""文件整理工具: 按类型/日期归类 + 查找重复文件。

organize_files 默认 dry_run=True 先预览, 确认后再实际移动 (write 级, 走安全确认)。
find_duplicates 按 大小+SHA256 精确判重 (只读)。
"""

import hashlib
import shutil
import time
from collections import defaultdict
from pathlib import Path

from tools.base import Tool, register, truncate

CATEGORIES = {
    "文档": [".pdf", ".doc", ".docx", ".txt", ".md", ".xlsx", ".xls", ".ppt", ".pptx", ".csv", ".rtf"],
    "图片": [".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".ico", ".tiff"],
    "视频": [".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".webm", ".m4v"],
    "音频": [".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".wma"],
    "代码": [".py", ".js", ".ts", ".java", ".c", ".cpp", ".go", ".rs", ".html", ".css",
             ".json", ".yaml", ".yml", ".sh", ".ps1", ".sql", ".ipynb"],
    "压缩包": [".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz"],
    "可执行": [".exe", ".msi", ".bat", ".dll", ".apk"],
}
EXT_TO_CAT = {ext: cat for cat, exts in CATEGORIES.items() for ext in exts}


def _resolve(path: str) -> Path:
    return Path(path).expanduser().resolve()


def _category_of(p: Path) -> str:
    return EXT_TO_CAT.get(p.suffix.lower(), "其他")


def _date_folder(p: Path) -> str:
    return time.strftime("%Y-%m", time.localtime(p.stat().st_mtime))


@register
class OrganizeFiles(Tool):
    name = "organize_files"
    description = (
        "把目录顶层文件按类型(文档/图片/视频/音频/代码/压缩包/可执行/其他)或日期(YYYY-MM)归类到子文件夹。"
        "默认 dry_run=true 只返回预览计划; 用户认可后再以 dry_run=false 实际移动。不递归处理已有子目录。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "directory": {"type": "string", "description": "要整理的目录"},
            "by": {"type": "string", "enum": ["type", "date"], "description": "归类依据, 默认 type"},
            "dry_run": {"type": "boolean", "description": "true=仅预览(默认), false=实际移动"},
        },
        "required": ["directory"],
    }
    risk = "write"

    def execute(self, directory: str, by: str = "type", dry_run: bool = True) -> str:
        root = _resolve(directory)
        if not root.is_dir():
            return f"错误: 目录不存在: {root}"
        files = [p for p in root.iterdir() if p.is_file()]
        if not files:
            return f"{root} 顶层没有文件可整理"

        plan: dict[str, list[Path]] = defaultdict(list)
        for p in files:
            folder = _category_of(p) if by == "type" else _date_folder(p)
            plan[folder].append(p)

        lines = [f"整理计划 ({'按类型' if by == 'type' else '按日期'}): {root}"]
        moved, skipped = 0, 0
        for folder in sorted(plan):
            lines.append(f"  {folder}/  ({len(plan[folder])} 个)")
            for p in plan[folder]:
                target = root / folder / p.name
                if target.exists():
                    lines.append(f"    [跳过-已存在] {p.name}")
                    skipped += 1
                    continue
                if dry_run:
                    lines.append(f"    {p.name} → {folder}/")
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(p), str(target))
                    moved += 1
        if dry_run:
            lines.append(f"\n预览模式: 将移动 {sum(len(v) for v in plan.values()) - skipped} 个文件, "
                         f"跳过 {skipped} 个。确认后以 dry_run=false 执行。")
        else:
            lines.append(f"\n完成: 移动 {moved} 个, 跳过 {skipped} 个。")
        return truncate("\n".join(lines), 15_000)


@register
class FindDuplicates(Tool):
    name = "find_duplicates"
    description = "查找目录中的重复文件 (先按大小分组, 再按 SHA256 精确判重)。只读, 返回重复组供用户决定删除。"
    parameters = {
        "type": "object",
        "properties": {
            "directory": {"type": "string", "description": "要扫描的目录"},
            "recursive": {"type": "boolean", "description": "是否递归子目录, 默认 true"},
            "min_size": {"type": "integer", "description": "最小文件字节数, 默认 1 (忽略空文件)"},
        },
        "required": ["directory"],
    }
    risk = "read"

    def execute(self, directory: str, recursive: bool = True, min_size: int = 1) -> str:
        root = _resolve(directory)
        if not root.is_dir():
            return f"错误: 目录不存在: {root}"
        it = root.rglob("*") if recursive else root.glob("*")
        by_size: dict[int, list[Path]] = defaultdict(list)
        for p in it:
            if p.is_file():
                try:
                    sz = p.stat().st_size
                    if sz >= min_size:
                        by_size[sz].append(p)
                except OSError:
                    continue

        groups = []
        for sz, paths in by_size.items():
            if len(paths) < 2:
                continue
            by_hash: dict[str, list[Path]] = defaultdict(list)
            for p in paths:
                try:
                    h = hashlib.sha256(p.read_bytes()).hexdigest()
                    by_hash[h].append(p)
                except OSError:
                    continue
            for h, same in by_hash.items():
                if len(same) >= 2:
                    groups.append((sz, same))

        if not groups:
            return f"在 {root} 未发现重复文件"
        groups.sort(key=lambda g: g[0] * (len(g[1]) - 1), reverse=True)
        lines = [f"发现 {len(groups)} 组重复 (按可释放空间排序):"]
        waste = 0
        for sz, same in groups[:50]:
            waste += sz * (len(same) - 1)
            lines.append(f"  [{sz:,} 字节 × {len(same)} 份]")
            lines += [f"    {p}" for p in same]
        lines.append(f"\n删除每组多余副本约可释放 {waste:,} 字节。")
        return truncate("\n".join(lines), 15_000)