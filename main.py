"""Jarvis — 个人 AI 助手入口。

用法:
  python main.py           文字 CLI 模式
  python main.py --voice   CLI 语音模式 (方案 A: 麦克风 + 云端 ASR + edge-tts)
  python main.py --wake    唤醒词模式 (说 "贾维斯" 激活)
  python main.py --web     Web 界面 (方案 B: 浏览器语音, 推荐 Edge)

首次使用: 复制 .env.example 为 .env, 填入 API Key; pip install -r requirements.txt
语音/Web 额外依赖: requirements-voice.txt / requirements-web.txt
"""

import argparse
import os
import sys
from pathlib import Path

# Windows 控制台/重定向默认 GBK, 强制 UTF-8 防止 emoji/中文输出崩溃
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")

from dotenv import load_dotenv
from rich.console import Console

# 确保从任意目录启动都能找到包, 且工作目录固定为项目目录
ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from core.agent import Agent  # noqa: E402
from core.llm import LLMClient  # noqa: E402
from core.safety import SafetyGate, TerminalChannel  # noqa: E402
from memory.sessions import SessionStore  # noqa: E402
from ui.cli import CLI  # noqa: E402
import tools  # noqa: E402,F401  (导入即注册所有工具)


def main():
    parser = argparse.ArgumentParser(description="Jarvis 个人 AI 助手")
    parser.add_argument("--voice", action="store_true", help="CLI 语音模式 (方案 A)")
    parser.add_argument("--wake", action="store_true", help="唤醒词模式 (说 '贾维斯' 激活)")
    parser.add_argument("--web", action="store_true", help="Web 界面 + 浏览器语音 (方案 B)")
    parser.add_argument("--host", default="127.0.0.1", help="Web 监听地址")
    parser.add_argument("--port", type=int, default=int(os.getenv("WEB_PORT", "8000")))
    parser.add_argument("--no-save", action="store_true", help="不持久化会话 (默认自动保存到 data/sessions.db)")
    args = parser.parse_args()

    console = Console()
    cli = CLI(console)

    base_url = os.getenv("LLM_BASE_URL", "https://api.deepseek.com")
    api_key = os.getenv("LLM_API_KEY", "")
    model = os.getenv("LLM_MODEL", "deepseek-chat")
    max_turns = int(os.getenv("MAX_TURNS", "20"))
    auto_write = os.getenv("AUTO_APPROVE_WRITE", "false").lower() == "true"

    if not api_key or api_key.startswith("sk-your"):
        console.print(
            "[red]未配置 API Key。[/] 请复制 .env.example 为 .env 并填入 LLM_API_KEY。"
        )
        sys.exit(1)

    llm = LLMClient(base_url, api_key, model)

    # ---- 方案 B: Web 模式 ----
    if args.web:
        try:
            import uvicorn
            from web.server import create_app
        except ImportError:
            console.print("[red]缺少 Web 依赖:[/] pip install -r requirements-web.txt")
            sys.exit(1)
        app = create_app(llm, auto_approve_write=auto_write, max_turns=max_turns)
        console.print(
            f"[bold cyan]Jarvis Web[/] → http://{args.host}:{args.port}\n"
            "[dim]语音功能推荐使用 Edge 浏览器 (中文识别国内可用)。Ctrl+C 停止服务。[/]"
        )
        uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
        return

    # ---- 终端模式 (文字 / 语音 / 唤醒词) ----
    # 定时任务: CLI/语音模式启动后台调度器
    from core.scheduler import init_scheduler
    init_scheduler(llm, console, max_turns)

    voice_mode = args.voice or args.wake
    channel = TerminalChannel(console)
    if voice_mode and os.getenv("VOICE_CONFIRM", "true").lower() == "true":
        try:
            from voice.confirm import VoiceChannel
            channel = VoiceChannel(console)
            console.print("[dim]危险操作将语音询问确认 (说 确认/取消)。[/]")
        except Exception as e:
            console.print(f"[yellow]语音确认不可用 ({e}), 改用终端按键确认。[/]")
    safety = SafetyGate(channel, auto_approve_write=auto_write)
    store = None if args.no_save else SessionStore()
    agent = Agent(llm, safety, callbacks=cli, max_turns=max_turns, store=store)

    if args.wake:
        from voice.wakeword import run_wakeword
        cli.show_banner(model, base_url)
        run_wakeword(agent, cli, console)
        return

    if args.voice:
        from voice.loop import run_voice
        cli.show_banner(model, base_url)
        run_voice(agent, cli, console)
        return

    cli.show_banner(model, base_url)
    if store:
        console.print("[dim]会话自动保存 · /sessions 查看历史 · /load <id> 恢复 · /new 新对话[/]\n")
    while True:
        try:
            user_input = cli.prompt()
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]再见 👋[/]")
            break

        if not user_input:
            continue
        cmd = user_input.lower()
        if cmd in ("/exit", "/quit", "exit", "quit"):
            console.print("[dim]再见 👋[/]")
            break
        if cmd == "/help":
            cli.show_help()
            continue
        if cmd == "/tools":
            cli.show_tools()
            continue
        if cmd in ("/clear", "/new"):
            agent.reset()
            console.print("[dim]已开启新对话。[/]")
            continue
        if cmd == "/sessions":
            cli.show_sessions(store)
            continue
        if cmd.startswith("/load"):
            parts = user_input.split(maxsplit=1)
            if len(parts) < 2:
                console.print("[yellow]用法: /load <会话id>  (用 /sessions 查看)[/]")
            elif agent.load_session(parts[1].strip()):
                console.print(f"[dim]已恢复会话 {parts[1].strip()}。[/]")
            else:
                console.print("[red]未找到该会话或为空。[/]")
            continue
        if cmd == "/delete":
            parts = user_input.split(maxsplit=1)
            if store and len(parts) == 2:
                store.delete(parts[1].strip())
                console.print("[dim]已删除会话。[/]")
            continue
        if cmd == "/tasks":
            from tools.base import REGISTRY
            console.print(REGISTRY["list_tasks"].execute())
            continue

        try:
            agent.run(user_input)
        except KeyboardInterrupt:
            console.print("\n[yellow]已中断当前任务。[/]")
        except Exception as e:
            console.print(f"\n[red]出错了: {type(e).__name__}: {e}[/]")
        finally:
            cli.finish_turn()


if __name__ == "__main__":
    main()