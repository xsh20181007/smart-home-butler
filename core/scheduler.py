"""SmartHome Butler - 定时调度器"""
import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, time
from typing import Any, Callable, Coroutine, Optional

logger = logging.getLogger(__name__)


@dataclass
class ScheduleJob:
    id: str
    name: str
    cron_expr: Optional[str] = None
    interval_seconds: Optional[int] = None
    at_time: Optional[time] = None
    callback: Optional[Callable] = None
    params: dict = field(default_factory=dict)
    enabled: bool = True
    last_run: Optional[datetime] = None
    next_run: Optional[datetime] = None
    run_count: int = 0


class Scheduler:
    """轻量级定时任务调度器"""

    def __init__(self):
        self._jobs: dict[str, ScheduleJob] = {}
        self._running = False
        self._task: Optional[asyncio.Task] = None

    def add_interval_job(self, job_id: str, name: str, interval_seconds: int,
                         callback: Callable, params: dict = None) -> ScheduleJob:
        job = ScheduleJob(
            id=job_id, name=name,
            interval_seconds=interval_seconds,
            callback=callback, params=params or {},
        )
        self._jobs[job_id] = job
        logger.info(f"添加定时任务: {name} (间隔={interval_seconds}s)")
        return job

    def add_daily_job(self, job_id: str, name: str, hour: int, minute: int,
                      callback: Callable, params: dict = None) -> ScheduleJob:
        job = ScheduleJob(
            id=job_id, name=name,
            at_time=time(hour, minute),
            callback=callback, params=params or {},
        )
        self._jobs[job_id] = job
        logger.info(f"添加每日任务: {name} ({hour:02d}:{minute:02d})")
        return job

    def remove_job(self, job_id: str):
        self._jobs.pop(job_id, None)

    async def start(self):
        self._running = True
        self._task = asyncio.create_task(self._run_loop())
        logger.info("调度器启动")

    async def stop(self):
        self._running = False
        if self._task:
            self._task.cancel()
        logger.info("调度器停止")

    async def _run_loop(self):
        while self._running:
            now = datetime.now()
            for job in list(self._jobs.values()):
                if not job.enabled or not job.callback:
                    continue
                try:
                    if job.interval_seconds and self._should_run_interval(job, now):
                        await self._run_job(job, now)
                    elif job.at_time and self._should_run_daily(job, now):
                        await self._run_job(job, now)
                except Exception as e:
                    logger.error(f"调度任务异常: {job.name} - {e}")
            await asyncio.sleep(10)

    def _should_run_interval(self, job: ScheduleJob, now: datetime) -> bool:
        if job.last_run is None:
            return True
        elapsed = (now - job.last_run).total_seconds()
        return elapsed >= job.interval_seconds

    def _should_run_daily(self, job: ScheduleJob, now: datetime) -> bool:
        if job.at_time is None:
            return False
        if job.last_run and job.last_run.date() == now.date():
            return False
        current_time = now.time()
        return (current_time.hour == job.at_time.hour and
                current_time.minute == job.at_time.minute)

    async def _run_job(self, job: ScheduleJob, now: datetime):
        job.last_run = now
        job.run_count += 1
        try:
            if asyncio.iscoroutinefunction(job.callback):
                await job.callback(**job.params)
            else:
                job.callback(**job.params)
        except Exception as e:
            logger.error(f"任务执行失败: {job.name} - {e}")

    def get_jobs(self) -> list[dict]:
        return [{
            "id": j.id, "name": j.name, "enabled": j.enabled,
            "last_run": j.last_run.isoformat() if j.last_run else None,
            "run_count": j.run_count,
        } for j in self._jobs.values()]
