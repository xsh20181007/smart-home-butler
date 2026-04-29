"""SmartHome Butler - 安防管理模块"""
import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)


class AlarmState(str, Enum):
    DISARMED = "disarmed"
    ARMED_HOME = "armed_home"
    ARMED_AWAY = "armed_away"


class AlertLevel(str, Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass
class SecurityEvent:
    id: str
    type: str           # motion / door / smoke / water_leak / intrusion
    device_id: str
    level: AlertLevel
    message: str
    timestamp: datetime = field(default_factory=datetime.now)
    acknowledged: bool = False
    snapshot_url: Optional[str] = None


class SecurityManager:
    """安防管理：布防/撤防、报警处理、事件记录"""

    def __init__(self, config: dict = None, event_bus=None):
        self.config = config or {}
        self.event_bus = event_bus
        self._alarm_state = AlarmState.DISARMED
        self._events: list[SecurityEvent] = []
        self._device_manager = None
        self._alert_contacts = self.config.get("alert_contacts", [])
        self._event_counter = 0

    def set_device_manager(self, dm):
        self._device_manager = dm

    async def initialize(self):
        logger.info("安防管理器初始化")
        logger.info(f"报警联系人: {len(self._alert_contacts)} 人")

    async def arm(self, mode: str = "away") -> dict:
        """布防"""
        if mode == "away":
            self._alarm_state = AlarmState.ARMED_AWAY
        else:
            self._alarm_state = AlarmState.ARMED_HOME
        logger.info(f"安防布防: {self._alarm_state.value}")
        return {"success": True, "state": self._alarm_state.value}

    async def disarm(self) -> dict:
        """撤防"""
        self._alarm_state = AlarmState.DISARMED
        logger.info("安防撤防")
        return {"success": True, "state": self._alarm_state.value}

    async def get_status(self) -> dict:
        return {
            "armed": self._alarm_state != AlarmState.DISARMED,
            "state": self._alarm_state.value,
            "all_locked": await self._check_doors_locked(),
            "recent_events": [
                {"type": e.type, "device": e.device_id, "level": e.level.value,
                 "message": e.message, "time": e.timestamp.isoformat()}
                for e in self._events[-20:]
            ],
        }

    async def _check_doors_locked(self) -> bool:
        if not self._device_manager:
            return True
        from .devices import DeviceType
        locks = self._device_manager.get_devices_by_type(DeviceType.LOCK)
        return all(lock.state.get("locked", False) for lock in locks) if locks else True

    async def handle_event(self, event_type: str, device_id: str, message: str = ""):
        """处理安防事件"""
        self._event_counter += 1
        level = AlertLevel.INFO

        if event_type == "smoke":
            level = AlertLevel.CRITICAL
        elif event_type == "water_leak":
            level = AlertLevel.CRITICAL
        elif event_type == "intrusion":
            level = AlertLevel.CRITICAL
        elif event_type == "motion" and self._alarm_state == AlarmState.ARMED_AWAY:
            level = AlertLevel.WARNING
        elif event_type == "door" and self._alarm_state != AlarmState.DISARMED:
            level = AlertLevel.WARNING

        sec_event = SecurityEvent(
            id=f"sec_{self._event_counter:04d}",
            type=event_type,
            device_id=device_id,
            level=level,
            message=message or f"{event_type} detected on {device_id}",
        )
        self._events.append(sec_event)
        if len(self._events) > 500:
            self._events = self._events[-500:]

        if level in (AlertLevel.WARNING, AlertLevel.CRITICAL):
            logger.warning(f"🚨 安防警报 [{level.value}]: {sec_event.message}")
            if self.event_bus:
                from .event_bus import Event, EventType
                await self.event_bus.emit(Event(
                    type=EventType.ALARM_TRIGGERED,
                    data={
                        "type": event_type,
                        "device_id": device_id,
                        "level": level.value,
                        "message": message,
                    },
                    source="security",
                ))

        return sec_event

    async def acknowledge_event(self, event_id: str) -> bool:
        for event in self._events:
            if event.id == event_id:
                event.acknowledged = True
                return True
        return False

    async def query(self, **kwargs) -> dict:
        return await self.get_status()
