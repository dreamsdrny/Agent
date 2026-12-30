"""任务规划工具: 把复杂任务拆成 TODO, 逐步执行并更新进度。"""

from core import planner
from tools.base import Tool, register


@register
class CreatePlan(Tool):
    name = "create_plan"
    description = (
        "为复杂多步任务创建执行计划 (TODO 列表)。简单任务无需规划。"
        "创建后逐步执行, 每完成一步用 update_plan 更新状态, 让用户看到进度。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "goal": {"type": "string", "description": "任务总目标"},
            "steps": {"type": "array", "items": {"type": "string"}, "description": "按顺序的步骤列表"},
        },
        "required": ["goal", "steps"],
    }
    risk = "read"

    def execute(self, goal: str, steps: list[str]) -> str:
        plan = planner.create(goal, steps)
        return plan.render()


@register
class UpdatePlan(Tool):
    name = "update_plan"
    description = "更新计划中某步的状态。index 从 1 开始; status: pending/doing/done/failed; note 可选备注。"
    parameters = {
        "type": "object",
        "properties": {
            "index": {"type": "integer", "description": "步骤编号 (从 1 起)"},
            "status": {"type": "string", "enum": ["pending", "doing", "done", "failed"]},
            "note": {"type": "string", "description": "备注, 如结果或失败原因"},
        },
        "required": ["index", "status"],
    }
    risk = "read"

    def execute(self, index: int, status: str, note: str = "") -> str:
        return planner.update(index, status, note).render()


@register
class ShowPlan(Tool):
    name = "show_plan"
    description = "查看当前任务计划与进度。"
    parameters = {"type": "object", "properties": {}}
    risk = "read"

    def execute(self) -> str:
        if planner.CURRENT_PLAN is None:
            return "当前没有进行中的计划"
        return planner.CURRENT_PLAN.render()