"""电脑控制安全守卫 (Computer Use 专用)。

五重保护:
  1. 紧急停止: 全局热键 Ctrl+Alt+Q (或 emergency_stop 工具) 立即冻结所有输入动作
  2. 速率限制: 动作间隔 >= COMPUTER_MIN_INTERVAL 秒, 给人反应时间
  3. 动作预算: 30 秒窗口内最多 COMPUTER_MAX_ACTIONS 次动作, 防死循环乱点
  4. 敏感窗口: 前台窗口标题含 密码/银行/支付 等关键词时拒绝操作
  5. 审计日志: 每次动作写入 logs/actions.jsonl (时间+动作+参数), 可回放追责

另外 pyautogui.FAILSAFE 保持开启: 鼠标猛甩到屏幕左上角也会中断。
"""

import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"

SENSITIVE_KEYWORDS = [
    "密码", "password", "银行", "bank", "支付", "payment",
    "转账", "credential", "安全码",
]


class GuardStopError(RuntimeError):
    """紧急停止已激活。"""


class GuardBlockedError(RuntimeError):
    """被安全策略拦截 (敏感窗口 / 超预算)。"""


def foreground_title() -> str:
    try:
        import pyautogui
        w = pyautogui.getActiveWindow()
        return w.title if w else ""
    except Exception:
        return ""


class ComputerGuard:
    def __init__(self):
        self._stop = threading.Event()
        self._last_action = 0.0
        self._count = 0
        self._window_start = 0.0
        self._hotkey_registered = False
        self.min_interval = float(os.getenv("COMPUTER_MIN_INTERVAL", "0.3"))
        self.max_actions = int(os.getenv("COMPUTER_MAX_ACTIONS", "50"))
        self.sensitive_check = os.getenv("COMPUTER_SENSITIVE_CHECK", "true").lower() == "true"

    # ---- 紧急停止 ----

    def register_hotkey(self):
        if self._hotkey_registered:
            return
        try:
            import keyboard
            keyboard.add_hotkey("ctrl+alt+q", self.stop)
            self._hotkey_registered = True
        except Exception:
            pass  # 热键注册失败不影响其他保护 (仍有 FAILSAFE + emergency_stop 工具)

    def stop(self):
        self._stop.set()

    def resume(self):
        self._stop.clear()
        self._count = 0

    @property
    def stopped(self) -> bool:
        return self._stop.is_set()

    # ---- 动作前检查 ----

    def before_action(self, name: str, detail: dict):
        self.register_hotkey()
        if self._stop.is_set():
            raise GuardStopError(
                "紧急停止已激活 (Ctrl+Alt+Q)。请告知用户, 经用户明确同意后调用 resume_control 恢复。"
            )

        if self.sensitive_check:
            title = foreground_title().lower()
            hit = next((k for k in SENSITIVE_KEYWORDS if k in title), None)
            if hit:
                raise GuardBlockedError(
                    f"检测到敏感窗口 (标题含 '{hit}'): 已暂停自动操作, 请用户手动处理。"
                )

        now = time.time()
        if now - self._window_start > 30:
            self._count = 0
            self._window_start = now
        self._count += 1
        if self._count > self.max_actions:
            raise GuardBlockedError(
                f"动作预算超限 (30秒内 {self.max_actions} 次)。任务可能陷入循环, 请重新观察屏幕或询问用户。"
            )

        wait = self.min_interval - (now - self._last_action)
        if wait > 0:
            time.sleep(wait)
        self._last_action = time.time()
        self._log(name, detail)

    def _log(self, name: str, detail: dict):
        try:
            LOG_DIR.mkdir(exist_ok=True)
            with open(LOG_DIR / "actions.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({
                    "ts": datetime.now().isoformat(timespec="seconds"),
                    "action": name, "detail": detail,
                }, ensure_ascii=False) + "\n")
        except OSError:
            pass  # 日志失败不阻断操作


GUARD = ComputerGuard()  # 模块级单例, 所有输入类工具共用