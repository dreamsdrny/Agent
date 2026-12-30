"""任务规划器状态 (P2)。

复杂多步任务先拆成 TODO 计划, 逐步执行并更新状态。
模块级单例保存当前计划 (与 ui_tree 的元素缓存同模式; 单用户桌面场景足够)。
"""

from dataclasses import dataclass, field

STATUSES = ("pending", "doing", "done", "failed")
_ICON = {"pending": "⬜", "doing": "🔄", "done": "✅", "failed": "❌"}


@dataclass
class Plan:
    goal: str
    steps: list = field(default_factory=list)  # [{task, status, note}]

    def render(self) -> str:
        done = sum(1 for s in self.steps if s["status"] == "done")
        lines = [f"🎯 目标: {self.goal}   进度 {done}/{len(self.steps)}"]
        for i, s in enumerate(self.steps, 1):
            note = f"  ({s['note']})" if s.get("note") else ""
            lines.append(f"  {_ICON[s['status']]} {i}. [{s['status']}] {s['task']}{note}")
        return "\n".join(lines)


CURRENT_PLAN: Plan | None = None


def create(goal: str, tasks: list[str]) -> Plan:
    global CURRENT_PLAN
    CURRENT_PLAN = Plan(goal=goal, steps=[{"task": t, "status": "pending", "note": ""} for t in tasks])
    return CURRENT_PLAN


def update(index: int, status: str, note: str = "") -> Plan:
    if CURRENT_PLAN is None:
        raise RuntimeError("当前没有计划, 请先 create_plan")
    if not 1 <= index <= len(CURRENT_PLAN.steps):
        raise RuntimeError(f"步骤编号越界: {index} (共 {len(CURRENT_PLAN.steps)} 步)")
    if status not in STATUSES:
        raise RuntimeError(f"非法状态: {status} (可选 {STATUSES})")
    step = CURRENT_PLAN.steps[index - 1]
    step["status"] = status
    if note:
        step["note"] = note
    return CURRENT_PLAN