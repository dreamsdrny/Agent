"""屏幕工具: 截图 (mss, 纯 Python 极快)。"""

import time
from pathlib import Path

import mss
import mss.tools

from tools.base import Tool, register

SHOT_DIR = Path(__file__).resolve().parent.parent.parent / "logs" / "screenshots"


def take_screenshot(save_path: str | None = None, monitor: int = 1) -> tuple[Path, int, int]:
    """截图存 PNG, 返回 (路径, 宽, 高)。供 screenshot / analyze_screen / screenshot_marked 共用。"""
    with mss.mss() as sct:
        monitor = max(1, min(monitor, len(sct.monitors) - 1))
        mon = sct.monitors[monitor]
        img = sct.grab(mon)
        if save_path:
            path = Path(save_path).resolve()
        else:
            SHOT_DIR.mkdir(parents=True, exist_ok=True)
            path = SHOT_DIR / f"shot_{time.strftime('%Y%m%d_%H%M%S')}_{int(time.time()*1000)%1000:03d}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        mss.tools.to_png(img.rgb, img.size, output=str(path))
        return path, img.width, img.height


@register
class Screenshot(Tool):
    name = "screenshot"
    description = (
        "截取屏幕保存为 PNG, 返回路径和分辨率。用于观察当前画面; "
        "配合 analyze_screen 可让视觉模型理解截图内容。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "save_path": {"type": "string", "description": "保存路径, 默认 logs/screenshots/ 自动命名"},
            "monitor": {"type": "integer", "description": "显示器编号, 默认 1 (主屏)"},
        },
        "required": [],
    }
    risk = "read"

    def execute(self, save_path: str | None = None, monitor: int = 1) -> str:
        path, w, h = take_screenshot(save_path, monitor)
        return f"截图已保存: {path} ({w}x{h}, 显示器{monitor})"