"""TTS 语音合成: edge-tts 免费神经网络音色 → MP3。

· CLI 播放: Windows MCI (纯标准库 ctypes, 零额外依赖)
· Web 播放: MP3 字节直接给浏览器 <audio> / Audio API
· 后续可换 CosyVoice 等后端, 只需替换 synth()。
"""

import asyncio
import ctypes
import os
import re
import tempfile

import edge_tts

DEFAULT_VOICE = "zh-CN-XiaoxiaoNeural"  # 晓晓(女); 男声: zh-CN-YunxiNeural


async def synth(text: str, voice: str | None = None) -> bytes:
    """文字 → MP3 字节。"""
    voice = voice or os.getenv("TTS_VOICE", DEFAULT_VOICE)
    comm = edge_tts.Communicate(text, voice=voice)
    chunks = []
    async for ch in comm.stream():
        if ch["type"] == "audio":
            chunks.append(ch["data"])
    if not chunks:
        raise RuntimeError("TTS 未返回音频 (检查网络或文本是否为空)")
    return b"".join(chunks)


def play_mp3(data: bytes):
    """Windows MCI 播放 MP3, 阻塞到播完。"""
    winmm = ctypes.windll.winmm
    winmm.mciSendStringW.argtypes = [
        ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p
    ]

    def mci(cmd: str):
        buf = ctypes.create_unicode_buffer(256)
        err = winmm.mciSendStringW(cmd, buf, 255, None)
        if err:
            errbuf = ctypes.create_unicode_buffer(256)
            winmm.mciGetErrorStringW(err, errbuf, 255)
            raise RuntimeError(f"音频播放失败 (MCI {err}): {errbuf.value}")

    fd, path = tempfile.mkstemp(suffix=".mp3", prefix="jarvis_tts_")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        mci(f'open "{path}" type mpegvideo alias jarvis_tts')
        try:
            mci("play jarvis_tts wait")
        finally:
            mci("close jarvis_tts")
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def speak(text: str, voice: str | None = None):
    """同步: 合成并播放 (阻塞到播完)。"""
    play_mp3(asyncio.run(synth(text, voice)))


def strip_for_speech(text: str, limit: int = 1500) -> str:
    """把回答处理成适合朗读的纯文本: 去代码块/Markdown 符号, 截断超长。"""
    text = re.sub(r"```.*?```", "（代码略，详见屏幕）", text, flags=re.S)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[#*_>|]", "", text)
    text = re.sub(r"\n{2,}", "\n", text)
    return text.strip()[:limit]