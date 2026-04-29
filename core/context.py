"""SmartHome Butler - 上下文管理器"""
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class HomeContext:
    """家庭环境上下文快照"""
    timestamp: datetime = field(default_factory=datetime.now)

    # 环境数据
    temperature: Optional[float] = None
    humidity: Optional[float] = None
    pm25: Optional[float] = None
    co2: Optional[float] = None
    light_level: Optional[float] = None

    # 天气
    weather_condition: Optional[str] = None
    outdoor_temp: Optional[float] = None

    # 时间信息
    hour: int = 0
    is_weekend: bool = False
    season: str = ""

    # 人员
    people_home: list[str] = field(default_factory=list)
    people_count: int = 0

    # 安防
    alarm_armed: bool = False
    doors_locked: bool = True

    # 能耗
    power_usage_watts: float = 0
    today_energy_kwh: float = 0

    def to_prompt_context(self) -> str:
        lines = [f"当前时间: {self.timestamp.strftime('%Y-%m-%d %H:%M')}"]
        if self.temperature is not None:
            lines.append(f"室内温度: {self.temperature}°C, 湿度: {self.humidity}%")
        if self.weather_condition:
            lines.append(f"天气: {self.weather_condition}, 室外温度: {self.outdoor_temp}°C")
        if self.people_home:
            lines.append(f"在家人员: {', '.join(self.people_home)} ({self.people_count}人)")
        else:
            lines.append("家中无人")
        lines.append(f"安防状态: {'已布防' if self.alarm_armed else '未布防'}")
        lines.append(f"当前功耗: {self.power_usage_watts:.0f}W, 今日用电: {self.today_energy_kwh:.1f}kWh")
        return "\n".join(lines)


class ContextManager:
    """管理 Agent 可用的全局上下文"""

    def __init__(self):
        self._context = HomeContext()

    async def refresh(self, modules: dict):
        """从各模块刷新上下文"""
        try:
            if "devices" in modules:
                env = await modules["devices"].get_environment_summary()
                self._context.temperature = env.get("temperature")
                self._context.humidity = env.get("humidity")

            if "weather" in modules:
                weather = await modules["weather"].get_current()
                self._context.weather_condition = weather.get("condition")
                self._context.outdoor_temp = weather.get("temperature")

            if "security" in modules:
                sec = await modules["security"].get_status()
                self._context.alarm_armed = sec.get("armed", False)
                self._context.doors_locked = sec.get("all_locked", True)

            if "energy" in modules:
                eng = await modules["energy"].get_current_usage()
                self._context.power_usage_watts = eng.get("watts", 0)
                self._context.today_energy_kwh = eng.get("kwh_today", 0)

            now = datetime.now()
            self._context.hour = now.hour
            self._context.is_weekend = now.weekday() >= 5
            self._context.timestamp = now

        except Exception as e:
            logger.error(f"刷新上下文失败: {e}")

    @property
    def current(self) -> HomeContext:
        return self._context

    def get_prompt_context(self) -> str:
        return self._context.to_prompt_context()
