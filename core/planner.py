"""SmartHome Butler - 任务规划器"""
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional

logger = logging.getLogger(__name__)


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskPriority(int, Enum):
    LOW = 0
    NORMAL = 1
    HIGH = 2
    URGENT = 3
    CRITICAL = 4


@dataclass
class Task:
    id: str
    name: str
    module: str
    action: str
    params: dict = field(default_factory=dict)
    status: TaskStatus = TaskStatus.PENDING
    priority: TaskPriority = TaskPriority.NORMAL
    created_at: datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    result: Any = None
    error: Optional[str] = None
    parent_id: Optional[str] = None
    sub_tasks: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "module": self.module,
            "action": self.action,
            "params": self.params,
            "status": self.status.value,
            "priority": self.priority.value,
            "created_at": self.created_at.isoformat(),
            "result": self.result,
            "error": self.error,
        }


class Planner:
    """任务规划器：将用户意图拆解为可执行的任务序列"""

    def __init__(self, llm_client=None):
        self.llm = llm_client
        self._task_counter = 0

    def _gen_task_id(self) -> str:
        self._task_counter += 1
        return f"task_{self._task_counter:04d}"

    async def plan_from_intent(self, intent: dict) -> list[Task]:
        """从解析后的意图生成任务列表"""
        tasks = []
        action_type = intent.get("type", "")

        if action_type == "device_control":
            tasks.append(Task(
                id=self._gen_task_id(),
                name=f"控制设备: {intent.get('device_name', '')}",
                module="devices",
                action="control",
                params={
                    "device_id": intent.get("device_id"),
                    "command": intent.get("command"),
                    "value": intent.get("value"),
                },
                priority=TaskPriority.HIGH,
            ))

        elif action_type == "scene_activate":
            tasks.append(Task(
                id=self._gen_task_id(),
                name=f"激活场景: {intent.get('scene_name', '')}",
                module="scenes",
                action="activate",
                params={"scene_id": intent.get("scene_id")},
                priority=TaskPriority.HIGH,
            ))

        elif action_type == "query":
            tasks.append(Task(
                id=self._gen_task_id(),
                name=f"查询: {intent.get('query', '')}",
                module=intent.get("target_module", "devices"),
                action="query",
                params=intent.get("params", {}),
                priority=TaskPriority.NORMAL,
            ))

        elif action_type == "automation":
            tasks.append(Task(
                id=self._gen_task_id(),
                name=f"自动化规则: {intent.get('rule_name', '')}",
                module="automation",
                action=intent.get("sub_action", "create_rule"),
                params=intent.get("params", {}),
                priority=TaskPriority.NORMAL,
            ))

        elif action_type == "multi_step":
            for i, step in enumerate(intent.get("steps", [])):
                sub_intent = await self.plan_from_intent(step)
                tasks.extend(sub_intent)

        return tasks

    def create_task(self, name: str, module: str, action: str,
                    params: dict = None, priority: TaskPriority = TaskPriority.NORMAL) -> Task:
        task = Task(
            id=self._gen_task_id(),
            name=name,
            module=module,
            action=action,
            params=params or {},
            priority=priority,
        )
        return task
