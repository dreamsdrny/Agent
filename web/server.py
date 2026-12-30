"""Web 服务 (方案 B): FastAPI + WebSocket。

· 浏览器 Web Speech API 做 ASR/TTS (Edge 国内可用, 零额外 Key)
· 可选服务端 edge-tts (更好的音色), 通过 /api/tts 提供 MP3
· 复用 Agent 核心; 安全确认通过 WebSocket 弹到浏览器
· 每个连接独立会话 (独立 Agent + 历史), 互不串扰
"""

import asyncio
import threading
import uuid
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response

from core.agent import Agent
from core.safety import ConfirmChannel, SafetyGate
from voice.tts import synth

STATIC = Path(__file__).parent / "static"
CONFIRM_TIMEOUT = 300  # 秒, 超时视为拒绝


def _send(ws: WebSocket, loop: asyncio.AbstractEventLoop, obj: dict):
    """从工作线程安全地向 WebSocket 发送消息。"""
    asyncio.run_coroutine_threadsafe(ws.send_json(obj), loop)


class WebChannel(ConfirmChannel):
    """把确认请求弹到浏览器, 阻塞工作线程等待用户点击。"""

    def __init__(self, ws: WebSocket, loop):
        self.ws = ws
        self.loop = loop
        self.pending: dict[str, tuple[threading.Event, dict]] = {}

    def ask(self, tool_name: str, risk: str, args: dict) -> str:
        cid = uuid.uuid4().hex
        ev = threading.Event()
        box = {"choice": "n"}
        self.pending[cid] = (ev, box)
        _send(self.ws, self.loop, {
            "type": "confirm", "id": cid,
            "name": tool_name, "risk": risk, "args": args,
        })
        try:
            if not ev.wait(timeout=CONFIRM_TIMEOUT):
                return "n"
            return box["choice"]
        finally:
            self.pending.pop(cid, None)

    def respond(self, cid: str, choice: str):
        item = self.pending.get(cid)
        if item:
            item[1]["choice"] = choice if choice in ("y", "a", "n") else "n"
            item[0].set()

    def cancel_all(self):
        """连接断开时放行所有等待中的确认 (视为拒绝), 避免线程卡死。"""
        for ev, box in list(self.pending.values()):
            box["choice"] = "n"
            ev.set()


class WebCallbacks:
    """Agent 回调 → WebSocket 事件流。"""

    def __init__(self, ws: WebSocket, loop):
        self.ws = ws
        self.loop = loop

    def on_text(self, delta: str):
        _send(self.ws, self.loop, {"type": "text", "delta": delta})

    def on_tool_call(self, name: str, args: dict):
        _send(self.ws, self.loop, {"type": "tool_call", "name": name, "args": args})

    def on_tool_result(self, name: str, result: str, ok: bool):
        preview = result if len(result) <= 400 else result[:400] + " ..."
        _send(self.ws, self.loop, {
            "type": "tool_result", "name": name, "ok": ok, "preview": preview,
        })


def create_app(llm, auto_approve_write: bool = False, max_turns: int = 20) -> FastAPI:
    app = FastAPI(title="Jarvis")

    @app.get("/")
    async def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/api/tts")
    async def tts(text: str, voice: str | None = None):
        """服务端 edge-tts: 返回 MP3, 浏览器直接播放。"""
        text = text.strip()[:1500]
        if not text:
            return Response(status_code=400)
        try:
            data = await synth(text, voice)
        except Exception as e:
            return Response(content=f"TTS 失败: {e}", status_code=502)
        return Response(content=data, media_type="audio/mpeg")

    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket):
        await ws.accept()
        loop = asyncio.get_running_loop()
        channel = WebChannel(ws, loop)
        gate = SafetyGate(channel, auto_approve_write)
        agent = Agent(llm, gate, WebCallbacks(ws, loop), max_turns)
        busy = False
        await ws.send_json({"type": "ready"})

        async def run_task(text: str):
            nonlocal busy
            try:
                answer = await asyncio.to_thread(agent.run, text)
                await ws.send_json({"type": "done", "answer": answer or ""})
            except Exception as e:
                await ws.send_json({"type": "error", "message": f"{type(e).__name__}: {e}"})
            finally:
                busy = False

        try:
            while True:
                msg = await ws.receive_json()
                t = msg.get("type")
                if t == "confirm_response":
                    channel.respond(msg.get("id", ""), msg.get("choice", "n"))
                elif t == "clear":
                    if not busy:
                        agent.reset()
                        await ws.send_json({"type": "cleared"})
                elif t == "user":
                    if busy:
                        await ws.send_json({"type": "error", "message": "上一个任务还在执行, 请稍候"})
                        continue
                    text = (msg.get("text") or "").strip()
                    if not text:
                        continue
                    busy = True
                    asyncio.create_task(run_task(text))
        except WebSocketDisconnect:
            pass
        finally:
            channel.cancel_all()

    return app