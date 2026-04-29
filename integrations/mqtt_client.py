"""SmartHome Butler - MQTT 集成适配器"""
import asyncio
import json
import logging
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)


class MQTTClient:
    """MQTT 客户端：连接 MQTT Broker，收发设备消息"""

    def __init__(self, config: dict = None, event_bus=None):
        self.config = config or {}
        self.event_bus = event_bus
        self.broker = self.config.get("broker", "localhost")
        self.port = self.config.get("port", 1883)
        self.username = self.config.get("username")
        self.password = self.config.get("password")
        self.client_id = self.config.get("client_id", "smarthome_butler")
        self.topics = self.config.get("topics", ["home/#"])
        self._client = None
        self._connected = False
        self._message_handlers: dict[str, list[Callable]] = {}

    async def connect(self):
        """连接 MQTT Broker"""
        try:
            import paho.mqtt.client as mqtt

            def on_connect(client, userdata, flags, rc, properties=None):
                if rc == 0:
                    logger.info(f"MQTT 已连接: {self.broker}:{self.port}")
                    self._connected = True
                    for topic in self.topics:
                        client.subscribe(topic)
                        logger.info(f"MQTT 订阅: {topic}")
                else:
                    logger.error(f"MQTT 连接失败: rc={rc}")

            def on_message(client, userdata, msg):
                try:
                    payload = json.loads(msg.payload.decode("utf-8"))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    payload = msg.payload.decode("utf-8", errors="replace")

                logger.debug(f"MQTT 收到: {msg.topic} = {payload}")

                # 触发注册的处理器
                for pattern, handlers in self._message_handlers.items():
                    if self._topic_matches(msg.topic, pattern):
                        for handler in handlers:
                            try:
                                handler(msg.topic, payload)
                            except Exception as e:
                                logger.error(f"MQTT 消息处理异常: {e}")

            self._client = mqtt.Client(
                client_id=self.client_id,
                callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            )
            if self.username:
                self._client.username_pw_set(self.username, self.password)
            self._client.on_connect = on_connect
            self._client.on_message = on_message
            self._client.connect_async(self.broker, self.port, 60)
            self._client.loop_start()
            logger.info(f"MQTT 客户端启动: {self.broker}:{self.port}")

        except ImportError:
            logger.warning("paho-mqtt 未安装，MQTT 功能不可用")
        except Exception as e:
            logger.error(f"MQTT 连接异常: {e}")

    async def disconnect(self):
        if self._client:
            self._client.loop_stop()
            self._client.disconnect()
            self._connected = False

    async def publish(self, topic: str, payload: dict, qos: int = 0):
        if not self._client or not self._connected:
            logger.warning("MQTT 未连接，无法发布消息")
            return False
        try:
            result = self._client.publish(topic, json.dumps(payload), qos=qos)
            return result.rc == 0
        except Exception as e:
            logger.error(f"MQTT 发布失败: {e}")
            return False

    def subscribe_handler(self, topic_pattern: str, handler: Callable):
        self._message_handlers.setdefault(topic_pattern, []).append(handler)

    def _topic_matches(self, topic: str, pattern: str) -> bool:
        if pattern.endswith("#"):
            return topic.startswith(pattern[:-1])
        if "+" in pattern:
            p_parts = pattern.split("/")
            t_parts = topic.split("/")
            if len(p_parts) != len(t_parts):
                return False
            return all(p == "+" or p == t for p, t in zip(p_parts, t_parts))
        return topic == pattern

    async def send_command(self, device, command: str, value: Any = None) -> dict:
        """通过 MQTT 发送设备命令"""
        topic = f"home/devices/{device.id}/set"
        payload = {"command": command}
        if value is not None:
            payload["value"] = value
        success = await self.publish(topic, payload)
        return {"success": success, "topic": topic}
