"""定时任务调度器 (P3): 后台线程按日程执行 Agent 任务。

日程语法 (v1, 够用且直观):
  · "daily 08:00" / "08:00" / "每天 08:00"  → 每天定点
  · "every 30m" / "every 2h" / "每30分钟"    → 固定间隔
任务持久化到 data/schedules.json, 重启保留。

无人值守安全: 定时任务用 ScheduledChannel —— 只读/写入放行, 危险操作(删除/命令/
鼠标键盘)一律拒绝 (没有人可确认)。结果写入 logs/scheduled.log。
"""

import json
import re
import threading
import time
import uuid
from pathlib import Path

from core.safety import ConfirmChannel

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "schedules.json"
LOG_PATH = Path(__file__).resolve().parent.parent / "logs" / "scheduled.log"


# ---------- 日程解析 ----------

def parse_schedule(s: str) -> tuple:
    s = s.strip().lower()
    m = re.match(r"(?:every|每)\s*(\d+)\s*(m|min|分钟|h|hour|小时)", s)
    if m:
        n = int(m.group(1))
        unit = m.group(2)
        secs = n * 3600 if unit in ("h", "hour", "小时") else n * 60
        if secs < 60:
            raise ValueError("间隔至少 1 分钟")
        return ("interval", secs)
    m = re.search(r"(\d{1,2}):(\d{2})", s)
    if m:
        hh, mm = int(m.group(1)), int(m.group(2))
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            raise ValueError("时间格式应为 HH:MM (00:00~23:59)")
        return ("daily", hh * 3600 + mm * 60)
    raise ValueError("无法解析日程, 例: 'daily 08:00' 或 'every 30m'")


def next_run(schedule: tuple, now: float) -> float:
    kind, val = schedule
    if kind == "interval":
        return now + val
    lt = time.localtime(now)
    today0 = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))
    target = today0 + val
    if target <= now:
        target += 86400
    return target


def fmt_time(ts: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)) if ts else "-"


# ---------- 无人值守安全通道 ----------

class ScheduledChannel(ConfirmChannel):
    """定时任务无人在场: 写入放行, 危险操作拒绝。"""

    def ask(self, tool_name: str, risk: str, args: dict) -> str:
        if risk == "danger":
            _log(f"拒绝危险操作 {tool_name} (定时任务无人确认)")
            return "n"
        return "y"


def _log(msg: str):
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except OSError:
        pass


# ---------- 调度器 ----------

class Scheduler:
    def __init__(self, path: Path = DATA_PATH):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.tasks: list[dict] = []
        if self.path.exists():
            try:
                self.tasks = json.loads(self.path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                self.tasks = []
        self._stop = threading.Event()
        self._thread = None
        self._runner = None
        self._lock = threading.Lock()

    def _save(self):
        self.path.write_text(json.dumps(self.tasks, ensure_ascii=False, indent=2), encoding="utf-8")

    def add(self, prompt: str, schedule_str: str) -> dict:
        schedule = parse_schedule(schedule_str)
        task = {
            "id": uuid.uuid4().hex[:8],
            "prompt": prompt,
            "schedule_str": schedule_str,
            "schedule": list(schedule),
            "enabled": True,
            "next_run": next_run(schedule, time.time()),
            "last_run": 0,
            "created": time.strftime("%Y-%m-%d %H:%M"),
        }
        with self._lock:
            self.tasks.append(task)
            self._save()
        return task

    def remove(self, task_id: str) -> bool:
        with self._lock:
            before = len(self.tasks)
            self.tasks = [t for t in self.tasks if t["id"] != task_id]
            if len(self.tasks) < before:
                self._save()
                return True
        return False

    def set_enabled(self, task_id: str, enabled: bool) -> bool:
        with self._lock:
            for t in self.tasks:
                if t["id"] == task_id:
                    t["enabled"] = enabled
                    if enabled:
                        t["next_run"] = next_run(tuple(t["schedule"]), time.time())
                    self._save()
                    return True
        return False

    def set_runner(self, fn):
        self._runner = fn

    def start(self):
        if self._thread is not None:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="jarvis-scheduler")
        self._thread.start()

    def stop(self):
        self._stop.set()

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _loop(self):
        while not self._stop.is_set():
            now = time.time()
            due = []
            with self._lock:
                for t in self.tasks:
                    if t["enabled"] and t["next_run"] <= now:
                        due.append(t)
            for t in due:
                self._run_task(t, now)
            self._stop.wait(15)

    def _run_task(self, task: dict, now: float):
        _log(f"执行任务 [{task['id']}] {task['prompt']}")
        result = "(调度器未初始化执行器)"
        if self._runner:
            try:
                result = self._runner(task["prompt"]) or "(无输出)"
            except Exception as e:
                result = f"执行出错: {type(e).__name__}: {e}"
        _log(f"任务 [{task['id']}] 结果: {str(result)[:500]}")
        with self._lock:
            task["last_run"] = now
            task["next_run"] = next_run(tuple(task["schedule"]), now)
            self._save()


SCHEDULER = Scheduler()


# ---------- 初始化 (CLI/语音模式启动时调用) ----------

def init_scheduler(llm, console, max_turns: int = 20):
    """设置执行器 (每次新建独立 Agent, 不干扰交互会话) 并启动后台线程。"""
    from core.agent import Agent
    from core.safety import SafetyGate

    class _Quiet:
        def on_text(self, d): pass
        def on_tool_call(self, n, a): pass
        def on_tool_result(self, n, r, ok): pass

    def runner(prompt: str) -> str:
        agent = Agent(llm, SafetyGate(ScheduledChannel()), _Quiet(), max_turns=max_turns)
        answer = agent.run(prompt)
        console.print(f"\n[bold magenta]⏰ 定时任务完成[/] [dim]{prompt[:40]}[/]\n{answer}\n")
        return answer

    SCHEDULER.set_runner(runner)
    SCHEDULER.start()
    return SCHEDULER