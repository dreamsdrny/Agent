"""CLI 语音主循环 (方案 A): 回车说话 → ASR → Agent → TTS 朗读。

也支持直接打字: 提示符下输入文字回车 = 文字指令, 直接回车 = 开始录音。
危险操作确认仍在终端按键完成 (y/a/n)。
"""

import os

from rich.console import Console

from voice.asr import create_asr
from voice.recorder import record_utterance
from voice.tts import speak, strip_for_speech


def run_voice(agent, cli, console: Console):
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

    silence = float(os.getenv("VOICE_SILENCE_SEC", "0.8"))
    threshold = float(os.getenv("VOICE_THRESHOLD", "0.012"))

    console.print(
        "[bold cyan]🎤 语音模式[/]  回车=开始说话(停顿自动结束) · "
        "直接打字=文字指令 · /clear 清空 · /exit 退出\n"
        f"[dim]识别: {asr.model} · 朗读: {os.getenv('TTS_VOICE', 'zh-CN-XiaoxiaoNeural')}[/]\n"
    )

    while True:
        try:
            line = console.input("[bold cyan]你 ›[/] ").strip()
            if line.lower() in ("/exit", "/quit", "exit", "quit"):
                console.print("[dim]再见 👋[/]")
                break
            if line == "/clear":
                agent.reset()
                console.print("[dim]对话历史已清空。[/]")
                continue

            if line:
                text = line  # 打字输入
            else:
                console.print(f"[dim]🎤 聆听中... 说完停顿 {silence}s 自动结束[/]")
                wav = record_utterance(threshold=threshold, silence_sec=silence)
                if wav is None:
                    console.print("[dim]未检测到说话, 已取消。[/]")
                    continue
                console.print("[dim]识别中...[/]")
                text = asr.transcribe(wav)
                if not text:
                    console.print("[dim]没听清, 请再说一次。[/]")
                    continue

            console.print(f"[bold cyan]你(语音) ›[/] {text}")
            answer = agent.run(text)
            cli.finish_turn()

            if answer:
                speech = strip_for_speech(answer)
                if speech:
                    console.print("[dim]🔊 朗读中... Ctrl+C 跳过[/]")
                    try:
                        speak(speech)
                    except KeyboardInterrupt:
                        console.print("[dim]已跳过朗读。[/]")

        except KeyboardInterrupt:
            console.print("\n[dim]Ctrl+C 退出语音模式 (输入 /exit 亦可)。[/]")
            break
        except Exception as e:
            console.print(f"[red]出错了: {type(e).__name__}: {e}[/]")
            cli.finish_turn()