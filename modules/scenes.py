"""SmartHome Butler - 场景管理模块"""
import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

logger = logging.getLogger(__name__)


@dataclass
class SceneAction:
    device_id: str
    command: str
    value: Any = None
    delay_seconds: float = 0  # 延迟执行


@dataclass
class Scene:
    id: str
    name: str
    description: str = ""
    icon: str = "🎬"
    actions: list[SceneAction] = field(default_factory=list)
    triggers: list[dict] = field(default_factory=list)  # 条件触发器
    created_at: datetime = field(default_factory=datetime.now)
    last_activated: Optional[datetime] = None
    activation_count: int = 0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "icon": self.icon,
            "actions": [
                {"device_id": a.device_id, "command": a.command, "value": a.value, "delay": a.delay_seconds}
                for a in self.actions
            ],
            "last_activated": self.last_activated.isoformat() if self.last_activated else None,
            "activation_count": self.activation_count,
        }


class SceneManager:
    """场景管理器：创建、管理、执行场景"""

    def __init__(self, config: dict = None, event_bus=None):
        self.config = config or {}
        self.event_bus = event_bus
        self._scenes: dict[str, Scene] = {}
        self._device_manager = None
        self._init_default_scenes()

    def _init_default_scenes(self):
        """初始化预设场景"""
        defaults = [
            Scene(
                id="scene_home", name="回家模式", icon="🏠",
                description="打开客厅灯、空调，关闭安防",
                actions=[
                    SceneAction(device_id="light_living", command="on"),
                    SceneAction(device_id="ac_living", command="on", value={"temperature": 26, "mode": "cool"}),
                    SceneAction(device_id="curtain_living", command="open"),
                ],
            ),
            Scene(
                id="scene_leave", name="离家模式", icon="🚪",
                description="关闭所有灯光电器，开启安防",
                actions=[
                    SceneAction(device_id="all_lights", command="off"),
                    SceneAction(device_id="all_ac", command="off"),
                    SceneAction(device_id="all_curtains", command="close"),
                ],
            ),
            Scene(
                id="scene_sleep", name="睡眠模式", icon="🌙",
                description="关闭灯光，空调调至睡眠，锁门",
                actions=[
                    SceneAction(device_id="all_lights", command="off"),
                    SceneAction(device_id="light_bedroom", command="dim", value=0),
                    SceneAction(device_id="ac_bedroom", command="set", value={"temperature": 26, "mode": "sleep"}),
                    SceneAction(device_id="door_lock", command="lock"),
                ],
            ),
            Scene(
                id="scene_wake", name="起床模式", icon="☀️",
                description="缓慢开灯，打开窗帘，播报天气",
                actions=[
                    SceneAction(device_id="light_bedroom", command="dim", value=30, delay_seconds=0),
                    SceneAction(device_id="curtain_bedroom", command="open", delay_seconds=5),
                    SceneAction(device_id="light_living", command="on", delay_seconds=10),
                ],
            ),
            Scene(
                id="scene_movie", name="观影模式", icon="🎬",
                description="关闭主灯，打开氛围灯，关窗帘",
                actions=[
                    SceneAction(device_id="light_living", command="off"),
                    SceneAction(device_id="light_ambient", command="on", value={"brightness": 20, "color": "#FF6B35"}),
                    SceneAction(device_id="curtain_living", command="close"),
                ],
            ),
            Scene(
                id="scene_party", name="派对模式", icon="🎉",
                description="彩色灯光，音乐播放",
                actions=[
                    SceneAction(device_id="light_rgb", command="set", value={"mode": "colorful", "brightness": 100}),
                    SceneAction(device_id="speaker", command="play", value={"playlist": "party"}),
                ],
            ),
        ]
        for scene in defaults:
            self._scenes[scene.id] = scene

    def set_device_manager(self, dm):
        self._device_manager = dm

    async def initialize(self):
        logger.info(f"场景管理器初始化，已加载 {len(self._scenes)} 个场景")

    def get_scene(self, scene_id: str) -> Optional[Scene]:
        return self._scenes.get(scene_id)

    def get_all_scenes(self) -> list[Scene]:
        return list(self._scenes.values())

    def create_scene(self, scene: Scene):
        self._scenes[scene.id] = scene
        logger.info(f"创建场景: {scene.name}")

    def delete_scene(self, scene_id: str) -> bool:
        if scene_id in self._scenes:
            del self._scenes[scene_id]
            return True
        return False

    async def activate(self, scene_id: str) -> dict:
        """激活场景"""
        scene = self._scenes.get(scene_id)
        if not scene:
            return {"success": False, "error": f"场景不存在: {scene_id}"}

        logger.info(f"🎬 激活场景: {scene.name}")
        scene.last_activated = datetime.now()
        scene.activation_count += 1

        results = []
        if self._device_manager:
            for action in scene.actions:
                if action.delay_seconds > 0:
                    await asyncio.sleep(action.delay_seconds)
                result = await self._device_manager.control(
                    action.device_id, action.command, action.value
                )
                results.append(result)

        if self.event_bus:
            from .event_bus import Event, EventType
            await self.event_bus.emit(Event(
                type=EventType.SCENE_TRIGGERED,
                data={"scene_id": scene_id, "scene_name": scene.name},
                source="scene_manager",
            ))

        return {"success": True, "scene": scene.name, "actions_executed": len(results)}

    async def query(self, **kwargs) -> dict:
        scene_id = kwargs.get("scene_id")
        if scene_id:
            scene = self._scenes.get(scene_id)
            return scene.to_dict() if scene else {"error": "场景不存在"}
        return {"scenes": [s.to_dict() for s in self._scenes.values()]}
