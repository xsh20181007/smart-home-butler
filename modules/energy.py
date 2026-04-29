"""SmartHome Butler - 能耗管理模块"""
import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class EnergyReading:
    device_id: str
    watts: float
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class DailyReport:
    date: str
    total_kwh: float
    cost: float
    peak_watts: float
    device_breakdown: dict = field(default_factory=dict)
    tips: list[str] = field(default_factory=list)


class EnergyManager:
    """能耗管理：实时监控、统计分析、预算告警、节能建议"""

    def __init__(self, config: dict = None, event_bus=None):
        self.config = config or {}
        self.event_bus = event_bus
        self._readings: list[EnergyReading] = []
        self._daily_kwh: dict[str, float] = {}  # date -> kwh
        self._monthly_cost: float = 0
        self._device_manager = None
        self.peak_rate = self.config.get("peak_rate", 0.85)
        self.off_peak_rate = self.config.get("off_peak_rate", 0.45)
        self.monthly_budget = self.config.get("budget_monthly", 500.0)
        self.peak_hours = self.config.get("peak_hours", [8, 22])

    def set_device_manager(self, dm):
        self._device_manager = dm

    async def initialize(self):
        logger.info("能耗管理器初始化")

    async def record_reading(self, device_id: str, watts: float):
        reading = EnergyReading(device_id=device_id, watts=watts)
        self._readings.append(reading)
        if len(self._readings) > 10000:
            self._readings = self._readings[-5000:]

    async def get_current_usage(self) -> dict:
        """获取当前实时功耗"""
        if self._device_manager:
            total_watts = 0
            device_watts = {}
            for device in self._device_manager.get_all_devices():
                w = device.state.get("watts", 0)
                if isinstance(w, (int, float)) and w > 0:
                    total_watts += w
                    device_watts[device.id] = {"name": device.name, "watts": w}
            today = datetime.now().strftime("%Y-%m-%d")
            return {
                "watts": total_watts,
                "kwh_today": self._daily_kwh.get(today, 0),
                "devices": device_watts,
                "estimated_cost_today": self._calculate_cost(self._daily_kwh.get(today, 0)),
            }
        return {"watts": 0, "kwh_today": 0, "devices": {}}

    async def get_report(self, days: int = 7) -> dict:
        """生成能耗报告"""
        reports = []
        for i in range(days):
            date = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
            kwh = self._daily_kwh.get(date, 0)
            cost = self._calculate_cost(kwh)
            reports.append({
                "date": date,
                "kwh": round(kwh, 2),
                "cost": round(cost, 2),
            })

        total_kwh = sum(r["kwh"] for r in reports)
        total_cost = sum(r["cost"] for r in reports)

        return {
            "period_days": days,
            "total_kwh": round(total_kwh, 2),
            "total_cost": round(total_cost, 2),
            "daily_average_kwh": round(total_kwh / max(days, 1), 2),
            "daily_reports": reports,
            "budget_remaining": round(self.monthly_budget - self._monthly_cost, 2),
            "tips": self._generate_tips(),
        }

    def _calculate_cost(self, kwh: float) -> float:
        hour = datetime.now().hour
        rate = self.peak_rate if self.peak_hours[0] <= hour < self.peak_hours[1] else self.off_peak_rate
        return kwh * rate

    async def check_budget(self):
        """检查月度预算"""
        if self._monthly_cost > self.monthly_budget:
            logger.warning(f"能耗超出预算: {self._monthly_cost:.2f}/{self.monthly_budget:.2f}")
            if self.event_bus:
                from .event_bus import Event, EventType
                await self.event_bus.emit(Event(
                    type=EventType.ENERGY_BUDGET_EXCEEDED,
                    data={"cost": self._monthly_cost, "budget": self.monthly_budget},
                    source="energy",
                ))

    def _generate_tips(self) -> list[str]:
        tips = []
        tips.append("💡 离家时关闭不必要的灯光和电器")
        tips.append("🌡️ 空调设置26°C最节能，每降低1°C增加约8%能耗")
        tips.append("🔌 待机电器也会耗电，建议使用智能插座定时断电")
        if self._monthly_cost > self.monthly_budget * 0.8:
            tips.append("⚠️ 本月能耗已接近预算上限，建议减少高功率设备使用")
        return tips

    async def query(self, **kwargs) -> dict:
        return await self.get_report(kwargs.get("days", 7))
