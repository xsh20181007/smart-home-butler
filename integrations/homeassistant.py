"""SmartHome Butler - Home Assistant 集成适配器"""
import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class HomeAssistantClient:
    """Home Assistant REST API 集成"""

    def __init__(self, config: dict = None, event_bus=None):
        self.config = config or {}
        self.event_bus = event_bus
        self.url = self.config.get("url", "http://homeassistant.local:8123")
        self.token = self.config.get("token", "")
        self._headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }

    async def initialize(self):
        try:
            status = await self.get_status()
            logger.info(f"Home Assistant 连接成功: {status.get('location_name', 'Unknown')}")
        except Exception as e:
            logger.error(f"Home Assistant 连接失败: {e}")

    async def get_status(self) -> dict:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(f"{self.url}/api/", headers=self._headers)
            resp.raise_for_status()
            return resp.json()

    async def get_states(self) -> list[dict]:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(f"{self.url}/api/states", headers=self._headers)
            resp.raise_for_status()
            return resp.json()

    async def get_entity_state(self, entity_id: str) -> dict:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                f"{self.url}/api/states/{entity_id}",
                headers=self._headers,
            )
            resp.raise_for_status()
            return resp.json()

    async def call_service(self, domain: str, service: str,
                           entity_id: str, data: dict = None) -> dict:
        payload = {"entity_id": entity_id}
        if data:
            payload.update(data)
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                f"{self.url}/api/services/{domain}/{service}",
                headers=self._headers,
                json=payload,
            )
            resp.raise_for_status()
            return resp.json()

    async def send_command(self, device, command: str, value: Any = None) -> dict:
        entity_id = device.metadata.get("ha_entity_id", device.id)
        domain = entity_id.split(".")[0]

        command_map = {
            "on": ("turn_on", {}),
            "off": ("turn_off", {}),
            "toggle": ("toggle", {}),
            "set": ("set", value if isinstance(value, dict) else {"value": value}),
            "dim": ("turn_on", {"brightness": int(value * 2.55) if value else 255}),
        }

        service, data = command_map.get(command, (command, value or {}))
        result = await self.call_service(domain, service, entity_id, data)
        return {"success": True, "entity_id": entity_id, "result": result}
