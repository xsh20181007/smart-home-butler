"""SmartHome Butler - 系统健康监控模块"""
import asyncio
import logging
import platform
from datetime import datetime
from typing import Optional

import psutil

logger = logging.getLogger(__name__)


class HealthMonitor:
    """系统健康监控：CPU、内存、磁盘、网络、模块状态"""

    def __init__(self, config: dict = None, event_bus=None):
        self.config = config or {}
        self.event_bus = event_bus
        self._modules: dict = {}

    def set_modules(self, modules: dict):
        self._modules = modules

    async def initialize(self):
        logger.info("健康监控初始化")

    async def get_system_status(self) -> dict:
        cpu_percent = psutil.cpu_percent(interval=1)
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage("/")

        return {
            "timestamp": datetime.now().isoformat(),
            "system": {
                "platform": platform.system(),
                "hostname": platform.node(),
                "uptime_seconds": self._get_uptime(),
            },
            "cpu": {
                "percent": cpu_percent,
                "cores": psutil.cpu_count(),
            },
            "memory": {
                "total_gb": round(memory.total / (1024**3), 2),
                "used_gb": round(memory.used / (1024**3), 2),
                "percent": memory.percent,
            },
            "disk": {
                "total_gb": round(disk.total / (1024**3), 2),
                "used_gb": round(disk.used / (1024**3), 2),
                "percent": disk.percent,
            },
            "modules": {
                name: {"loaded": True, "type": type(mod).__name__}
                for name, mod in self._modules.items()
            },
        }

    def _get_uptime(self) -> float:
        try:
            return psutil.boot_time()
        except Exception:
            return 0

    async def check_alerts(self) -> list[str]:
        alerts = []
        cpu = psutil.cpu_percent(interval=0.5)
        mem = psutil.virtual_memory()
        disk = psutil.disk_usage("/")

        if cpu > 90:
            alerts.append(f"⚠️ CPU 使用率过高: {cpu}%")
        if mem.percent > 90:
            alerts.append(f"⚠️ 内存使用率过高: {mem.percent}%")
        if disk.percent > 90:
            alerts.append(f"⚠️ 磁盘空间不足: {disk.percent}%")

        return alerts

    async def query(self, **kwargs) -> dict:
        return await self.get_system_status()
