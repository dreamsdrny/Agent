"""麦克风录音: sounddevice + 能量 VAD 自动断句。

流程: 等待开口(带预滚缓冲防切字) → 录音 → 连续静音自动结束。
零重型依赖: 不需要 webrtcvad/torch, 安静环境下能量阈值足够可靠。
"""

import io
import wave
from collections import deque

import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16000
BLOCK = 1600  # 100ms 一块


def rms_level(block: np.ndarray) -> float:
    """归一化音量 0~1。"""
    return float(np.sqrt(np.mean(block.astype(np.float32) ** 2)) / 32768)


def encode_wav(pcm_int16: np.ndarray) -> bytes:
    """int16 单声道 PCM → WAV 字节 (ASR 接口通用格式)。"""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(pcm_int16.tobytes())
    return buf.getvalue()


def record_utterance(
    threshold: float = 0.012,
    silence_sec: float = 0.8,
    max_sec: float = 60,
    wait_sec: float = 15,
) -> bytes | None:
    """录一句话。返回 WAV 字节; wait_sec 内没检测到说话返回 None。

    threshold   触发/静音判定的音量阈值 (嘈杂环境调高)
    silence_sec 连续静音多久判定说完
    max_sec     单句最长录音
    wait_sec    等待开口的最长时间
    """
    frames: list[np.ndarray] = []
    preroll: deque = deque(maxlen=3)  # 保留开口前 300ms, 防止切掉第一个字
    speaking = False
    silent_blocks = 0
    waited_blocks = 0
    need_silence = max(1, int(silence_sec * 10))
    max_blocks = int(max_sec * 10)
    wait_blocks = int(wait_sec * 10)

    with sd.InputStream(
        samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=BLOCK
    ) as stream:
        while True:
            chunk, _overflowed = stream.read(BLOCK)
            block = chunk[:, 0].copy()
            level = rms_level(block)

            if not speaking:
                preroll.append(block)
                waited_blocks += 1
                if level > threshold:
                    speaking = True
                    frames.extend(preroll)
                    frames.append(block)
                elif waited_blocks >= wait_blocks:
                    return None
            else:
                frames.append(block)
                silent_blocks = silent_blocks + 1 if level < threshold else 0
                if silent_blocks >= need_silence or len(frames) >= max_blocks:
                    break

    return encode_wav(np.concatenate(frames))