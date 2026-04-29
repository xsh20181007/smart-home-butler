"""SmartHome Butler - 任务执行器"""
import asyncio
import logging
from datetime import datetime
from typing import Any, Optional

from .event_bus import Event, EventBus, EventType
from .planner import Task, TaskStatus

logger = logging.getLogger(__name__)


class Executor:
    """任务执行器：按优先级执行任务队列中的任务"""

    def __init__(self, event_bus: EventBus, modules: dict):
        self.event_bus = event_bus
        self.modules = modules
        self._queue: asyncio.PriorityQueue = asyncio.PriorityQueue()
        self._running = False
        self._active_tasks: dict[str, Task] = {}
        self._completed: list[Task] = []
        self._max_concurrent = 5

    async def start(self):
        self._running = True
        logger.info("任务执行器启动")
        workers = [asyncio.create_task(self._worker(i)) for i in range(self._max_concurrent)]
        return workers

    async def stop(self):
        self._running = False
        logger.info("任务执行器停止")

    async def submit(self, task: Task):
        """提交任务到执行队列"""
        await self._queue.put((-task.priority.value, task.id, task))
        logger.info(f"任务已提交: [{task.id}] {task.name} (优先级={task.priority.name})")
        await self.event_bus.emit(Event(
            type=EventType.USER_COMMAND,
            data={"task": task.to_dict()},
            source="executor",
        ))

    async def _worker(self, worker_id: int):
        while self._running:
            try:
                priority, task_id, task = await asyncio.wait_for(
                    self._queue.get(), timeout=1.0
                )
            except asyncio.TimeoutError:
                continue

            task.status = TaskStatus.RUNNING
            task.started_at = datetime.now()
            self._active_tasks[task_id] = task

            try:
                result = await self._execute_task(task)
                task.status = TaskStatus.SUCCESS
                task.result = result
                logger.info(f"任务完成: [{task.id}] {task.name}")
            except Exception as e:
                task.status = TaskStatus.FAILED
                task.error = str(e)
                logger.error(f"任务失败: [{task.id}] {task.name} - {e}")
            finally:
                task.completed_at = datetime.now()
                self._active_tasks.pop(task_id, None)
                self._completed.append(task)
                if len(self._completed) > 200:
                    self._completed = self._completed[-200:]

    async def _execute_task(self, task: Task) -> Any:
        """执行单个任务"""
        module = self.modules.get(task.module)
        if not module:
            raise ValueError(f"模块不存在: {task.module}")

        handler = getattr(module, task.action, None)
        if not handler:
            raise ValueError(f"操作不存在: {task.module}.{task.action}")

        if asyncio.iscoroutinefunction(handler):
            return await handler(**task.params)
        return handler(**task.params)

    def get_status(self) -> dict:
        return {
            "queue_size": self._queue.qsize(),
            "active_tasks": [t.to_dict() for t in self._active_tasks.values()],
            "completed_count": len(self._completed),
            "recent_completed": [t.to_dict() for t in self._completed[-10:]],
        }
