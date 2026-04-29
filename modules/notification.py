"""SmartHome Butler - 通知推送模块"""
import asyncio
import logging
from datetime import datetime
from typing import Optional

import httpx

logger = logging.getLogger(__name__)


class NotificationService:
    """通知推送：支持 Telegram、企业微信、Bark、Webhook"""

    def __init__(self, config: dict = None, event_bus=None):
        self.config = config or {}
        self.event_bus = event_bus
        self._history: list[dict] = []

    async def initialize(self):
        enabled = []
        if self.config.get("telegram", {}).get("enabled"):
            enabled.append("Telegram")
        if self.config.get("wechat", {}).get("enabled"):
            enabled.append("企业微信")
        if self.config.get("bark", {}).get("enabled"):
            enabled.append("Bark")
        logger.info(f"通知服务初始化，已启用: {', '.join(enabled) or '无'}")

    async def send(self, title: str, message: str, priority: str = "normal") -> dict:
        """发送通知到所有已启用的渠道"""
        results = {}
        timestamp = datetime.now().isoformat()

        # Telegram
        tg_config = self.config.get("telegram", {})
        if tg_config.get("enabled"):
            results["telegram"] = await self._send_telegram(
                tg_config, f"{'🚨' if priority == 'urgent' else '📢'} {title}\n\n{message}"
            )

        # 企业微信
        wx_config = self.config.get("wechat", {})
        if wx_config.get("enabled"):
            results["wechat"] = await self._send_wechat(wx_config, title, message)

        # Bark
        bark_config = self.config.get("bark", {})
        if bark_config.get("enabled"):
            results["bark"] = await self._send_bark(bark_config, title, message)

        self._history.append({
            "title": title, "message": message,
            "priority": priority, "timestamp": timestamp,
            "results": results,
        })
        if len(self._history) > 200:
            self._history = self._history[-200:]

        return results

    async def _send_telegram(self, config: dict, text: str) -> bool:
        try:
            token = config.get("bot_token", "")
            chat_id = config.get("chat_id", "")
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(
                    f"https://api.telegram.org/bot{token}/sendMessage",
                    json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"},
                )
                return resp.status_code == 200
        except Exception as e:
            logger.error(f"Telegram 通知失败: {e}")
            return False

    async def _send_wechat(self, config: dict, title: str, message: str) -> bool:
        try:
            webhook_url = config.get("webhook_url", "")
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(webhook_url, json={
                    "msgtype": "markdown",
                    "markdown": {"content": f"### {title}\n{message}"},
                })
                return resp.status_code == 200
        except Exception as e:
            logger.error(f"企业微信通知失败: {e}")
            return False

    async def _send_bark(self, config: dict, title: str, message: str) -> bool:
        try:
            server = config.get("server_url", "https://api.day.app")
            key = config.get("device_key", "")
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(f"{server}/{key}", json={
                    "title": title, "body": message,
                })
                return resp.status_code == 200
        except Exception as e:
            logger.error(f"Bark 通知失败: {e}")
            return False

    async def query(self, **kwargs) -> dict:
        return {"history": self._history[-20:]}
