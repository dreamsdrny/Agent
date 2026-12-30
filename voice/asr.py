"""ASR 语音识别: 可插拔后端。

当前实现 cloud: 任何 OpenAI 兼容的 /audio/transcriptions 接口
  · 硅基流动 SenseVoiceSmall (免费, 推荐): https://api.siliconflow.cn/v1
  · OpenAI whisper-1 / 其他兼容服务
后续可扩展 local (faster-whisper) 等后端, 只需新增一个类 + create_asr 分支。
"""

import io
import os

from openai import OpenAI


class CloudASR:
    def __init__(self, base_url: str, api_key: str, model: str):
        self.client = OpenAI(base_url=base_url, api_key=api_key, timeout=60)
        self.model = model

    def transcribe(self, wav_bytes: bytes) -> str:
        resp = self.client.audio.transcriptions.create(
            model=self.model,
            file=("audio.wav", io.BytesIO(wav_bytes), "audio/wav"),
        )
        return (resp.text or "").strip()


def create_asr():
    """按 .env 的 ASR_BACKEND 创建识别后端。"""
    backend = os.getenv("ASR_BACKEND", "cloud").lower()
    if backend == "cloud":
        key = os.getenv("ASR_API_KEY", "")
        if not key or key.startswith("sk-your"):
            raise RuntimeError(
                "未配置 ASR_API_KEY。推荐硅基流动 SenseVoice (免费): "
                "https://cloud.siliconflow.cn 注册后在 .env 填入 ASR_API_KEY"
            )
        return CloudASR(
            base_url=os.getenv("ASR_BASE_URL", "https://api.siliconflow.cn/v1"),
            api_key=key,
            model=os.getenv("ASR_MODEL", "FunAudioLLM/SenseVoiceSmall"),
        )
    raise RuntimeError(f"未知 ASR_BACKEND: {backend} (当前支持 cloud, 可扩展 local)")