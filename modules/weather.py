"""SmartHome Butler - 天气服务模块"""
import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

import httpx

logger = logging.getLogger(__name__)


@dataclass
class WeatherData:
    city: str
    condition: str           # sunny / cloudy / rainy / snowy / foggy / stormy
    temperature: float       # °C
    feels_like: float
    humidity: int            # %
    wind_speed: float        # km/h
    wind_direction: str
    uv_index: int
    pm25: Optional[float] = None
    aqi: Optional[int] = None
    sunrise: str = ""
    sunset: str = ""
    forecast: list[dict] = field(default_factory=list)
    updated_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> dict:
        return {
            "city": self.city,
            "condition": self.condition,
            "temperature": self.temperature,
            "feels_like": self.feels_like,
            "humidity": self.humidity,
            "wind_speed": self.wind_speed,
            "uv_index": self.uv_index,
            "pm25": self.pm25,
            "aqi": self.aqi,
            "forecast": self.forecast[:3],
        }

    def to_prompt(self) -> str:
        return (
            f"当前{self.city}天气: {self.condition}, "
            f"温度{self.temperature}°C (体感{self.feels_like}°C), "
            f"湿度{self.humidity}%, 风速{self.wind_speed}km/h"
        )


class WeatherService:
    """天气服务：获取天气数据，提供环境建议"""

    def __init__(self, config: dict = None, event_bus=None):
        self.config = config or {}
        self.event_bus = event_bus
        self.city = self.config.get("city", "Shanghai")
        self.provider = self.config.get("provider", "wttr")
        self._current: Optional[WeatherData] = None

    async def initialize(self):
        logger.info(f"天气服务初始化 (城市: {self.city}, 提供者: {self.provider})")
        await self.update()

    async def update(self):
        """更新天气数据"""
        try:
            if self.provider == "wttr":
                await self._fetch_wttr()
            else:
                await self._fetch_open_meteo()
            logger.info(f"天气更新: {self._current.condition}, {self._current.temperature}°C")
        except Exception as e:
            logger.error(f"天气更新失败: {e}")

    async def _fetch_wttr(self):
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                f"https://wttr.in/{self.city}?format=j1",
                headers={"Accept-Language": "zh-CN"},
            )
            data = resp.json()
            current = data.get("current_condition", [{}])[0]

            condition_map = {
                "Sunny": "晴天", "Clear": "晴天", "Partly cloudy": "多云",
                "Cloudy": "阴天", "Overcast": "阴天", "Mist": "雾",
                "Light rain": "小雨", "Moderate rain": "中雨", "Heavy rain": "大雨",
                "Light snow": "小雪", "Moderate snow": "中雪", "Heavy snow": "大雪",
                "Thunderstorm": "雷暴", "Fog": "雾", "Haze": "霾",
            }
            desc = current.get("weatherDesc", [{}])[0].get("value", "")
            condition = condition_map.get(desc, desc)

            forecast = []
            for day in data.get("weather", [])[:3]:
                forecast.append({
                    "date": day.get("date"),
                    "max_temp": day.get("maxtempC"),
                    "min_temp": day.get("mintempC"),
                    "condition": condition_map.get(
                        day.get("hourly", [{}])[4].get("weatherDesc", [{}])[0].get("value", ""),
                        "未知"
                    ),
                })

            self._current = WeatherData(
                city=self.city,
                condition=condition,
                temperature=float(current.get("temp_C", 0)),
                feels_like=float(current.get("FeelsLikeC", 0)),
                humidity=int(current.get("humidity", 0)),
                wind_speed=float(current.get("windspeedKmph", 0)),
                wind_direction=current.get("winddir16Point", ""),
                uv_index=int(current.get("uvIndex", 0)),
                forecast=forecast,
            )

    async def _fetch_open_meteo(self):
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": 31.23, "longitude": 121.47,
                    "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,apparent_temperature",
                    "daily": "temperature_2m_max,temperature_2m_min",
                    "timezone": "Asia/Shanghai", "forecast_days": 3,
                },
            )
            data = resp.json()
            current = data.get("current", {})
            self._current = WeatherData(
                city=self.city,
                condition="未知",
                temperature=current.get("temperature_2m", 0),
                feels_like=current.get("apparent_temperature", 0),
                humidity=int(current.get("relative_humidity_2m", 0)),
                wind_speed=current.get("wind_speed_10m", 0),
                wind_direction="",
                uv_index=0,
            )

    async def get_current(self) -> dict:
        if not self._current:
            await self.update()
        if self._current:
            return self._current.to_dict()
        return {}

    def get_advice(self) -> list[str]:
        """根据天气给出建议"""
        if not self._current:
            return []
        advice = []
        w = self._current
        if w.temperature > 35:
            advice.append("🌡️ 高温天气，建议开启空调，注意防暑")
        elif w.temperature < 5:
            advice.append("🥶 严寒天气，注意保暖，检查水管防冻")
        if w.condition in ("大雨", "雷暴", "暴雨"):
            advice.append("🌧️ 恶劣天气，关闭门窗，检查排水")
        if w.uv_index > 7:
            advice.append("☀️ 紫外线强烈，外出注意防晒")
        if w.pm25 and w.pm25 > 150:
            advice.append("😷 空气质量差，建议开启空气净化器，减少外出")
        return advice

    async def query(self, **kwargs) -> dict:
        return await self.get_current()
