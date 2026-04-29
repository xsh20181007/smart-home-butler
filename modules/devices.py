"""SmartHome Butler - 设备管理模块"""
import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional

logger = logging.getLogger(__name__)


class DeviceType(str, Enum):
    LIGHT = "light"
    SWITCH = "switch"
    SENSOR = "sensor"
    THERMOSTAT = "thermostat"
    AIR_CONDITIONER = "air_conditioner"
    CURTAIN = "curtain"
    FAN = "fan"
    TV = "tv"
    SPEAKER = "speaker"
    LOCK = "lock"
    CAMERA = "camera"
    PLUG = "plug"
    HUMIDIFIER = "humidifier"
    AIR_PURIFIER = "air_purifier"
    VACUUM = "vacuum"
    WATER_HEATER = "water_heater"
    OTHER = "other"


class DeviceStatus(str, Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    ERROR = "error"
    UNKNOWN = "unknown"


@dataclass
class Device:
    id: str
    name: str
    type: DeviceType
    room: str = ""
    status: DeviceStatus = DeviceStatus.OFFLINE
    state: dict = field(default_factory=dict)
    capabilities: list[str] = field(default_factory=list)
    manufacturer: str = ""
    model: str = ""
    firmware: str = ""
    last_seen: Optional[datetime] = None
    integration: str = ""  # mqtt / homeassistant / xiaomi / tuya
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "type": self.type.value,
            "room": self.room,
            "status": self.status.value,
            "state": self.state,
            "capabilities": self.capabilities,
            "manufacturer": self.manufacturer,
            "model": self.model,
            "integration": self.integration,
        }


class DeviceManager:
    """设备管理器：设备发现、状态管理、指令下发"""

    def __init__(self, config: dict = None, event_bus=None):
        self.config = config or {}
        self.event_bus = event_bus
        self._devices: dict[str, Device] = {}
        self._integrations: dict[str, Any] = {}

    async def initialize(self):
        logger.info("设备管理器初始化")
        # 从配置加载已注册设备
        await self._load_devices_from_config()

    async def _load_devices_from_config(self):
        from pathlib import Path
        import yaml
        devices_file = Path("config/devices.yaml")
        if devices_file.exists():
            with open(devices_file, "r", encoding="utf-8") as f:
                devices_config = yaml.safe_load(f) or {}
            for dev_cfg in devices_config.get("devices", []):
                device = Device(
                    id=dev_cfg["id"],
                    name=dev_cfg["name"],
                    type=DeviceType(dev_cfg.get("type", "other")),
                    room=dev_cfg.get("room", ""),
                    capabilities=dev_cfg.get("capabilities", []),
                    integration=dev_cfg.get("integration", "mqtt"),
                )
                self._devices[device.id] = device
            logger.info(f"从配置加载了 {len(self._devices)} 个设备")

    def register_device(self, device: Device):
        self._devices[device.id] = device
        logger.info(f"注册设备: {device.name} ({device.id})")

    def get_device(self, device_id: str) -> Optional[Device]:
        return self._devices.get(device_id)

    def get_devices_by_room(self, room: str) -> list[Device]:
        return [d for d in self._devices.values() if d.room == room]

    def get_devices_by_type(self, device_type: DeviceType) -> list[Device]:
        return [d for d in self._devices.values() if d.type == device_type]

    def get_all_devices(self) -> list[Device]:
        return list(self._devices.values())

    async def control(self, device_id: str, command: str, value: Any = None) -> dict:
        """控制设备"""
        device = self._devices.get(device_id)
        if not device:
            return {"success": False, "error": f"设备不存在: {device_id}"}

        try:
            result = await self._send_command(device, command, value)
            # 更新设备状态
            if command == "on":
                device.state["power"] = True
            elif command == "off":
                device.state["power"] = False
            elif command in ("set", "dim"):
                device.state.update(value if isinstance(value, dict) else {"value": value})

            device.last_seen = datetime.now()
            device.status = DeviceStatus.ONLINE

            if self.event_bus:
                from .event_bus import Event, EventType
                await self.event_bus.emit(Event(
                    type=EventType.DEVICE_STATE_CHANGED,
                    data={"device_id": device_id, "command": command, "value": value},
                    source="device_manager",
                ))

            return {"success": True, "device": device.to_dict(), "result": result}
        except Exception as e:
            device.status = DeviceStatus.ERROR
            logger.error(f"设备控制失败: {device_id} - {e}")
            return {"success": False, "error": str(e)}

    async def _send_command(self, device: Device, command: str, value: Any) -> Any:
        """发送命令到设备（通过对应的集成协议）"""
        integration = self._integrations.get(device.integration)
        if integration:
            return await integration.send_command(device, command, value)

        # 模拟模式
        logger.info(f"[模拟] 发送命令到 {device.name}: {command}={value}")
        await asyncio.sleep(0.1)
        return {"simulated": True}

    async def get_environment_summary(self) -> dict:
        """获取环境传感器汇总"""
        sensors = self.get_devices_by_type(DeviceType.SENSOR)
        summary = {}
        for sensor in sensors:
            if "temperature" in sensor.state:
                summary["temperature"] = sensor.state["temperature"]
            if "humidity" in sensor.state:
                summary["humidity"] = sensor.state["humidity"]
            if "pm25" in sensor.state:
                summary["pm25"] = sensor.state["pm25"]
        return summary

    def get_device_list_prompt(self) -> str:
        """生成设备列表供 LLM 使用"""
        lines = []
        rooms: dict[str, list[Device]] = {}
        for device in self._devices.values():
            rooms.setdefault(device.room or "未分组", []).append(device)

        for room, devices in rooms.items():
            lines.append(f"\n【{room}】")
            for d in devices:
                status_icon = "🟢" if d.status == DeviceStatus.ONLINE else "🔴"
                state_str = ", ".join(f"{k}={v}" for k, v in d.state.items()) if d.state else ""
                lines.append(f"  {status_icon} {d.name} (ID: {d.id}, 类型: {d.type.value}) {state_str}")
        return "\n".join(lines)

    async def query(self, **kwargs) -> dict:
        """查询设备状态"""
        device_id = kwargs.get("device_id")
        if device_id:
            device = self._devices.get(device_id)
            return device.to_dict() if device else {"error": "设备不存在"}
        return {"devices": [d.to_dict() for d in self._devices.values()]}
