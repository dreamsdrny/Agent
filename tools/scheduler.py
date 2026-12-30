"""定时任务工具: 添加 / 查看 / 删除 / 启停 计划任务。"""

from core.scheduler import SCHEDULER, fmt_time
from tools.base import Tool, register


def _render_task(t: dict) -> str:
    state = "启用" if t["enabled"] else "停用"
    return (f"[{t['id']}] ({state}) 「{t['prompt']}」\n"
            f"    日程: {t['schedule_str']}   下次: {fmt_time(t['next_run'])}   上次: {fmt_time(t['last_run'])}")


@register
class AddTask(Tool):
    name = "add_task"
    description = (
        "添加定时任务, 到点自动执行一句指令。schedule 例: 'daily 08:00'(每天8点)、"
        "'every 30m'(每30分钟)、'every 2h'。prompt 是到点要执行的指令, 如 '汇总茅台行情'。"
        "定时任务无人值守, 不会执行删除/命令/鼠标键盘等危险操作。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "prompt": {"type": "string", "description": "到点执行的指令"},
            "schedule": {"type": "string", "description": "日程, 如 daily 08:00 / every 30m"},
        },
        "required": ["prompt", "schedule"],
    }
    risk = "write"

    def execute(self, prompt: str, schedule: str) -> str:
        try:
            task = SCHEDULER.add(prompt, schedule)
        except ValueError as e:
            return f"错误: {e}"
        running = "调度器运行中" if SCHEDULER.running else "已保存(调度器将在 CLI/语音模式启动后运行)"
        return f"已添加定时任务 [{task['id']}]\n{_render_task(task)}\n{running}"


@register
class ListTasks(Tool):
    name = "list_tasks"
    description = "列出所有定时任务及下次执行时间。"
    parameters = {"type": "object", "properties": {}}
    risk = "read"

    def execute(self) -> str:
        if not SCHEDULER.tasks:
            return "暂无定时任务"
        return "\n".join(_render_task(t) for t in SCHEDULER.tasks)


@register
class RemoveTask(Tool):
    name = "remove_task"
    description = "按 id 删除定时任务 (id 见 list_tasks)。"
    parameters = {
        "type": "object",
        "properties": {"task_id": {"type": "string", "description": "任务 id"}},
        "required": ["task_id"],
    }
    risk = "write"

    def execute(self, task_id: str) -> str:
        return "已删除定时任务" if SCHEDULER.remove(task_id) else f"未找到 id={task_id}"


@register
class ToggleTask(Tool):
    name = "toggle_task"
    description = "启用或停用定时任务 (不删除)。enabled=true 启用, false 停用。"
    parameters = {
        "type": "object",
        "properties": {
            "task_id": {"type": "string"},
            "enabled": {"type": "boolean"},
        },
        "required": ["task_id", "enabled"],
    }
    risk = "write"

    def execute(self, task_id: str, enabled: bool) -> str:
        if SCHEDULER.set_enabled(task_id, enabled):
            return f"已{'启用' if enabled else '停用'}任务 {task_id}"
        return f"未找到 id={task_id}"