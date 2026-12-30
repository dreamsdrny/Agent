"""G3 视觉理解: 截图 → VLM (OpenAI 兼容多模态接口)。

可插拔后端, .env 配置:
  · DashScope:  https://dashscope.aliyuncs.com/compatible-mode/v1  qwen-vl-max
  · 硅基流动:   https://api.siliconflow.cn/v1   Qwen/Qwen2.5-VL-72B-Instruct
  · OpenAI:     https://api.openai.com/v1       gpt-4o
DeepSeek 本身无视觉能力, 此模块是它的"眼睛"; 未配置时 UIA 文本路线仍可用。
"""

import base64
import os
from pathlib import Path

from openai import OpenAI

from tools.base import Tool, register
from tools.computer.screen import take_screenshot


class VisionModel:
    def __init__(self, base_url: str, api_key: str, model: str):
        self.client = OpenAI(base_url=base_url, api_key=api_key, timeout=120)
        self.model = model

    def analyze(self, image_path: str | Path, question: str) -> str:
        b64 = base64.b64encode(Path(image_path).read_bytes()).decode()
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": question},
                    {"type": "image_url",
                     "image_url": {"url": f"data:image/png;base64,{b64}"}},
                ],
            }],
            max_tokens=1500,
        )
        return resp.choices[0].message.content or "(视觉模型无返回)"


def create_vlm() -> VisionModel:
    key = os.getenv("VISION_API_KEY", "")
    if not key or key.startswith("sk-your"):
        raise RuntimeError(
            "未配置 VISION_API_KEY (截图理解需要视觉模型, DeepSeek 无视觉能力)。"
            "可选: DashScope qwen-vl-max 或 硅基流动 Qwen2.5-VL, 在 .env 填入 VISION_* 三项。"
            "不配置也可用 get_ui_tree 文本路线控制电脑。"
        )
    return VisionModel(
        base_url=os.getenv("VISION_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
        api_key=key,
        model=os.getenv("VISION_MODEL", "qwen-vl-max"),
    )


@register
class AnalyzeScreen(Tool):
    name = "analyze_screen"
    description = (
        "用视觉模型理解屏幕/截图: 描述画面、读取文字、定位目标坐标。"
        "question 例: '保存按钮在哪? 给出坐标' 或 '这张标注图里要点哪个编号才能关闭弹窗?'。"
        "不传 image_path 则自动截当前屏幕; 配合 screenshot_marked 的标注图效果最好。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "question": {"type": "string", "description": "关于画面的问题"},
            "image_path": {"type": "string", "description": "已有截图路径, 缺省=现截屏幕"},
        },
        "required": ["question"],
    }
    risk = "read"

    def execute(self, question: str, image_path: str | None = None) -> str:
        vlm = create_vlm()
        if not image_path:
            image_path, w, h = take_screenshot()
            question = f"{question}\n(截图分辨率 {w}x{h}, 坐标请以此为准)"
        return vlm.analyze(image_path, question)