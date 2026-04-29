"""
SmartHome Butler - 事件总线
所有模块间的通信通过事件驱动
"""
import asyncio
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Coroutine, Optional

logger = logging.getLogger(__name__)


class EventType(str, Enum):
    # 设备事件
    DEVICE_ADDED = "device.added"
    DEVICE_REMOVED = "device.removed"
    DEVICE_STATE_CHANGED = "device.state_changed"
    DEVICE_ONLINE = "device.online"
    DEVICE_OFFLINE = "device.offline"
    DEVICE_ERROR = "device.error"

    # 场景事件
    SCENE_TRIGGERED = "scene.triggered"
    SCENE_COMPLETED = "scene.completed"

    # 自动化事件
    RULE_MATCHED = "automation.rule_matched"
    RULE_EXECUTED = "automation.rule_executed"
    RULE_FAILED = "automation.rule_failed"

    # 安防事件
    ALARM_TRIGGERED = "security.alarm_triggered"
    ALARM_DISARMED = "security.alarm_disarmed"
    MOTION_DETECTED = "security.motion_detected"
    DOOR_OPENED = "security.door_opened"
    DOOR_CLOSED = "security.door_closed"
    SMOKE_DETECTED = "security.smoke_detected"
    WATER_LEAK = "security.water_leak"

    # 能耗事件
    ENERGY_REPORT = "energy.report"
    ENERGY_BUDGET_EXCEEDED = "energy.budget_exceeded"
    ENERGY_ANOMALY = "energy.anomaly"

    # 系统事件
    SYSTEM_STARTUP = "system.startup"
    SYSTEM_SHUTDOWN = "system.shutdown"
    SYSTEM_ERROR = "system.error"
    SYSTEM_HEALTH = "system.health"

    # 用户交互
    USER_COMMAND = "user.command"
    USER_QUERY = "user.query"

    # 装修事件
    RENOVATION_MILESTONE = "renovation.milestone"
    RENOVATION_DELAY = "renovation.delay"
    RENOVATION_PAYMENT = "renovation.payment"

    # 天气事件
    WEATHER_UPDATE = "weather.update"
    WEATHER_ALERT = "weather.alert"


@dataclass
class Event:
    type: EventType
    data: dict = field(default_factory=dict)
    source: str = ""
    timestamp: datetime = field(default_factory=datetime.now)
    id: str = ""

    def __post_init__(self):
        if not self.id:
            import uuid
            self.id = str(uuid.uuid4())[:8]


EventHandler = Callable[[Event], Coroutine[Any, Any, None]]


class EventBus:
    """异步事件总线，支持发布/订阅模式"""

    def __init__(self, max_history: int = 1000):
        self._handlers: dict[EventType, list[EventHandler]] = defaultdict(list)
        self._global_handlers: list[EventHandler] = []
        self._history: list[Event] = []
        self._max_history = max_history
        self._lock = asyncio.Lock()

    def on(self, event_type: EventType, handler: EventHandler):
        """注册事件处理器"""
        self._handlers[event_type].append(handler)
        logger.debug(f"注册事件处理器: {event_type.value} -> {handler.__name__}")

    def on_all(self, handler: EventHandler):
        """注册全局事件处理器（接收所有事件）"""
        self._global_handlers.append(handler)

    def off(self, event_type: EventType, handler: EventHandler):
        """移除事件处理器"""
        if handler in self._handlers[event_type]:
            self._handlers[event_type].remove(handler)

    async def emit(self, event: Event):
        """发布事件"""
        async with self._lock:
            self._history.append(event)
            if len(self._history) > self._max_history:
                self._history = self._history[-self._max_history:]

        handlers = self._handlers.get(event.type, []) + self._global_handlers

        if not handlers:
            logger.debug(f"事件无处理器: {event.type.value}")
            return

        tasks = []
        for handler in handlers:
            tasks.append(self._safe_call(handler, event))

        await asyncio.gather(*tasks, return_exceptions=True)
        logger.info(f"事件已发布: {event.type.value} (source={event.source}, handlers={len(handlers)})")

    async def _safe_call(self, handler: EventHandler, event: Event):
        """安全调用处理器，捕获异常"""
        try:
            await handler(event)
        except Exception as e:
            logger.error(f"事件处理器异常: {handler.__name__} - {e}", exc_info=True)

    def get_history(self, event_type: Optional[EventType] = None, limit: int = 50) -> list[Event]:
        """获取事件历史"""
        events = self._history
        if event_type:
            events = [e for e in events if e.type == event_type]
        return events[-limit:]

    @property
    def stats(self) -> dict:
        return {
            "handlers": {et.value: len(hs) for et, hs in self._handlers.items()},
            "global_handlers": len(self._global_handlers),
            "history_size": len(self._history),
        }


# 全局事件总线实例
_bus: Optional[EventBus] = None


def get_event_bus() -> EventBus:
    global _bus
    if _bus is None:
        _bus = EventBus()
    return _bus
