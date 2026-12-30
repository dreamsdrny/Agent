"""唤醒词模式 (P3): 说 "贾维斯" 激活, 再说指令。

实现方式: 能量 VAD 本地监听(免费) → 检测到说话才调 ASR → 匹配唤醒词。
零新依赖, 复用 recorder/asr/tts。相比专用唤醒词模型(onnxruntime), 此法无需
额外重型依赖、支持任意中文唤醒词; 代价是每次有人说话会有一次 ASR 调用。

唤醒词与指令可同句 ("贾维斯，打开记事本") 或分两句。
"""

import os

from rich.console import Console

from voice.asr import create_asr
from voice.recorder import record_utterance
from voice.tts import speak, strip_for_speech


def _split_command(text: str, wake: str) -> str:
    """去掉唤醒词及其后的标点, 返回剩余指令。"""
    idx = text.lower().find(wake)
    rest = text[idx + len(wake):] if idx >= 0 else text
    return rest.strip(" ，,。.!！?？、 ")


def run_wakeword(agent, cli, console: Console):
    try:
        import sounddevice  # noqa: F401
    except ImportError:
        console.print("[red]缺少语音依赖:[/] pip install -r requirements-voice.txt")
        return
    try:
        asr = create_asr()
    except RuntimeError as e:
        console.print(f"[red]{e}[/]")
        return

    wakes = [w.strip().lower() for w in os.getenv("WAKE_WORD", "贾维斯,jarvis").split(",") if w.strip()]
    idle_threshold = float(os.getenv("WAKE_THRESHOLD", "0.02"))
    silence = float(os.getenv("VOICE_SILENCE_SEC", "0.8"))

    console.print(
        f"[bold cyan]🎙 唤醒词模式[/]  说 [{' / '.join(wakes)}] 激活 · Ctrl+C 退出\n"
        f"[dim]待机监听中(本地能量检测, 说话才识别)。唤醒后直接说指令, 或同句 '贾维斯，打开记事本'。[/]\n"
    )

    while True:
        try:
            # 待机: 等待有人说话 (长时间等待, 仅本地能量检测, 不耗 ASR)
            wav = record_utterance(threshold=idle_threshold, silence_sec=silence, wait_sec=3600)
            if wav is None:
                continue
            text = asr.transcribe(wav)
            if not text:
                continue
            matched = next((w for w in wakes if w in text.lower()), None)
            if not matched:
                continue  # 不是对 Jarvis 说话, 忽略

            console.print(f"[bold cyan]🎙 唤醒: {text}[/]")
            command = _split_command(text, matched)
            if not command:
                try:
                    speak("在的，请说。")
                except Exception:
                    pass
                wav2 = record_utterance(threshold=idle_threshold, silence_sec=silence, wait_sec=15)
                if wav2 is None:
                    continue
                command = asr.transcribe(wav2)
                if not command:
                    continue

            console.print(f"[bold cyan]你 ›[/] {command}")
            answer = agent.run(command)
            cli.finish_turn()
            if answer:
                speech = strip_for_speech(answer)
                if speech:
                    try:
                        speak(speech)
                    except KeyboardInterrupt:
                        pass

        except KeyboardInterrupt:
            console.print("\n[dim]退出唤醒词模式。[/]")
            break
        except Exception as e:
            console.print(f"[red]出错了: {type(e).__name__}: {e}[/]")
            cli.finish_turn()