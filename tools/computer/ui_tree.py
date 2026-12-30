"""⭐ G2 核心: Windows UIA 元素树 → 文本。

把窗口里的按钮/输入框/菜单等导出成带编号的文本清单, 纯文本 LLM (DeepSeek)
即可"看懂"界面并按编号点击 —— 无需视觉模型、零额外 Key。

screenshot_marked: Set-of-Mark 标注截图 (元素画框+编号), 供视觉模型选编号。
"""

import pyautogui
import uiautomation as auto

from core.guard import GUARD
from tools.base import Tool, register, truncate
from tools.computer.screen import take_screenshot

# 可交互控件 + 文本 (TextControl 用于读取界面文字)
INTERACTIVE_TYPES = {
    "ButtonControl", "EditControl", "HyperlinkControl", "MenuItemControl",
    "TabItemControl", "ListItemControl", "CheckBoxControl", "ComboBoxControl",
    "TreeItemControl", "RadioButtonControl", "DocumentControl", "SliderControl",
    "SplitButtonControl", "TextControl",
}

# 元素编号缓存: id → {name, type, center, rect}。每次 collect 刷新。
ELEMENT_CACHE: dict[int, dict] = {}


def collect_elements(window_title: str | None = None,
                     max_elements: int = 150, max_depth: int = 10) -> tuple[str, list[dict]]:
    """遍历 (前台或指定) 窗口的 UIA 树, 返回 (窗口标题, 元素列表) 并刷新编号缓存。"""
    auto.SetGlobalSearchTimeout(3)
    if window_title:
        root = auto.WindowControl(searchDepth=1, SubName=window_title)
        if not root.Exists(2):
            raise RuntimeError(f"未找到标题含 '{window_title}' 的窗口")
    else:
        try:
            root = auto.GetForegroundControl()
        except Exception:
            root = auto.GetRootControl()

    elements = []
    for ctrl, _depth in auto.WalkControl(root, includeTop=True, maxDepth=max_depth):
        try:
            ctype = ctrl.ControlTypeName
            if ctype not in INTERACTIVE_TYPES:
                continue
            name = (ctrl.Name or "").strip()
            if ctype == "TextControl" and not name:
                continue
            rect = ctrl.BoundingRectangle
            w, h = rect.right - rect.left, rect.bottom - rect.top
            if w <= 0 or h <= 0:
                continue
            elements.append({
                "name": name[:80],
                "type": ctype.replace("Control", ""),
                "center": ((rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2),
                "rect": (rect.left, rect.top, rect.right, rect.bottom),
            })
            if len(elements) >= max_elements:
                break
        except Exception:
            continue  # 个别控件取属性失败不影响整体

    ELEMENT_CACHE.clear()
    for i, el in enumerate(elements, 1):
        ELEMENT_CACHE[i] = el
    return root.Name or "(未知窗口)", elements


def format_elements(title: str, elements: list[dict]) -> str:
    lines = [f"窗口: {title}", f"共 {len(elements)} 个元素 (用 click_element(编号) 点击):"]
    for i, el in enumerate(elements, 1):
        x, y = el["center"]
        name = f' "{el["name"]}"' if el["name"] else ""
        lines.append(f"  [{i}] {el['type']}{name} center=({x},{y})")
    return truncate("\n".join(lines), 15_000)


@register
class GetUiTree(Tool):
    name = "get_ui_tree"
    description = (
        "⭐观察屏幕首选: 导出窗口内所有按钮/输入框/菜单/文本的编号清单(含坐标)。"
        "之后用 click_element(编号) 点击, 比裸坐标可靠。默认前台窗口, 可指定标题。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "window_title": {"type": "string", "description": "窗口标题子串, 缺省=前台窗口"},
            "max_elements": {"type": "integer", "description": "最多返回元素数, 默认 150"},
        },
        "required": [],
    }
    risk = "read"

    def execute(self, window_title: str | None = None, max_elements: int = 150) -> str:
        title, elements = collect_elements(window_title, max_elements)
        if not elements:
            return (f"窗口: {title}\n未找到可交互元素 (可能是自绘界面/游戏)。"
                    "改用 screenshot + analyze_screen 视觉路线。")
        return format_elements(title, elements)


@register
class ClickElement(Tool):
    name = "click_element"
    description = "按 get_ui_tree 返回的编号点击元素 (推荐, 比坐标点击可靠)。编号在下次 get_ui_tree 前有效。"
    parameters = {
        "type": "object",
        "properties": {"element_id": {"type": "integer", "description": "元素编号"}},
        "required": ["element_id"],
    }
    risk = "danger"

    def execute(self, element_id: int) -> str:
        el = ELEMENT_CACHE.get(element_id)
        if el is None:
            return "错误: 编号无效或已过期, 请先调用 get_ui_tree 刷新元素清单"
        x, y = el["center"]
        GUARD.before_action("click_element", {"id": element_id, "name": el["name"], "x": x, "y": y})
        pyautogui.click(x=x, y=y)
        return f"已点击 [{element_id}] {el['type']} \"{el['name']}\" ({x},{y})"


@register
class ScreenshotMarked(Tool):
    name = "screenshot_marked"
    description = (
        "Set-of-Mark: 截图并给每个 UIA 元素画框标编号, 返回标注图路径+元素清单。"
        "把标注图交给 analyze_screen, 视觉模型按编号选择目标, 再 click_element。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "window_title": {"type": "string", "description": "窗口标题子串, 缺省=前台窗口"},
        },
        "required": [],
    }
    risk = "read"

    def execute(self, window_title: str | None = None) -> str:
        import mss
        from PIL import Image, ImageDraw, ImageFont

        title, elements = collect_elements(window_title)
        path, w, h = take_screenshot()
        with mss.mss() as sct:
            mon = sct.monitors[1]  # 主屏原点 (多显示器时元素坐标需平移)
        img = Image.open(path).convert("RGB")
        draw = ImageDraw.Draw(img)
        try:
            font = ImageFont.load_default(size=16)
        except TypeError:
            font = ImageFont.load_default()
        for i, el in enumerate(elements, 1):
            l, t, r, b = el["rect"]
            box = (l - mon["left"], t - mon["top"], r - mon["left"], b - mon["top"])
            draw.rectangle(box, outline=(34, 211, 238), width=2)
            label = str(i)
            lx, ly = box[0], max(0, box[1] - 18)
            draw.rectangle((lx, ly, lx + 10 + 9 * len(label), ly + 18), fill=(34, 211, 238))
            draw.text((lx + 4, ly), label, fill=(0, 0, 0), font=font)
        marked = path.with_name(path.stem + "_marked.png")
        img.save(marked)
        return (f"标注截图: {marked} ({w}x{h})\n" + format_elements(title, elements))