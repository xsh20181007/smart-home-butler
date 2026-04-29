"""SmartHome Butler - 自动化规则引擎"""
import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Coroutine, Optional

logger = logging.getLogger(__name__)


class RuleStatus(str, Enum):
    ACTIVE = "active"
    DISABLED = "disabled"
    COOLDOWN = "cooldown"


class ConditionOp(str, Enum):
    EQ = "eq"
    NEQ = "neq"
    GT = "gt"
    GTE = "gte"
    LT = "lt"
    LTE = "lte"
    IN = "in"
    CONTAINS = "contains"
    TIME_BETWEEN = "time_between"


@dataclass
class Condition:
    source: str          # "device:device_id.state_key" / "time" / "weather" / "energy"
    op: ConditionOp
    value: Any
    description: str = ""


@dataclass
class Action:
    target: str          # "device:device_id" / "scene:scene_id" / "notification"
    command: str
    params: dict = field(default_factory=dict)
    delay_seconds: float = 0


@dataclass
class Rule:
    id: str
    name: str
    description: str = ""
    conditions: list[Condition] = field(default_factory=list)
    actions: list[Action] = field(default_factory=list)
    status: RuleStatus = RuleStatus.ACTIVE
    cooldown_seconds: int = 60
    last_triggered: Optional[datetime] = None
    trigger_count: int = 0
    priority: int = 0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "status": self.status.value,
            "conditions": len(self.conditions),
            "actions": len(self.actions),
            "last_triggered": self.last_triggered.isoformat() if self.last_triggered else None,
            "trigger_count": self.trigger_count,
        }


class AutomationEngine:
    """自动化规则引擎：条件-动作 规则匹配与执行"""

    def __init__(self, config: dict = None, event_bus=None):
        self.config = config or {}
        self.event_bus = event_bus
        self._rules: dict[str, Rule] = {}
        self._device_manager = None
        self._scene_manager = None
        self._evaluation_task: Optional[asyncio.Task] = None
        self._init_default_rules()

    def _init_default_rules(self):
        """预设自动化规则"""
        defaults = [
            Rule(
                id="rule_temp_cool", name="高温自动开空调",
                description="室内温度超过30°C时自动开空调",
                conditions=[
                    Condition(source="device:sensor_living.temperature", op=ConditionOp.GT, value=30),
                ],
                actions=[
                    Action(target="device:ac_living", command="on", params={"temperature": 26, "mode": "cool"}),
                ],
                cooldown_seconds=1800,
            ),
            Rule(
                id="rule_temp_heat", name="低温自动开暖气",
                description="室内温度低于16°C时自动开暖气",
                conditions=[
                    Condition(source="device:sensor_living.temperature", op=ConditionOp.LT, value=16),
                ],
                actions=[
                    Action(target="device:ac_living", command="on", params={"temperature": 22, "mode": "heat"}),
                ],
                cooldown_seconds=1800,
            ),
            Rule(
                id="rule_humidity", name="高湿度自动开除湿",
                description="湿度超过75%时自动开除湿机",
                conditions=[
                    Condition(source="device:sensor_living.humidity", op=ConditionOp.GT, value=75),
                ],
                actions=[
                    Action(target="device:dehumidifier", command="on"),
                ],
                cooldown_seconds=3600,
            ),
            Rule(
                id="rule_pm25", name="PM2.5超标开净化器",
                description="PM2.5超过75时自动开空气净化器",
                conditions=[
                    Condition(source="device:sensor_living.pm25", op=ConditionOp.GT, value=75),
                ],
                actions=[
                    Action(target="device:air_purifier", command="on", params={"mode": "auto"}),
                ],
                cooldown_seconds=1800,
            ),
            Rule(
                id="rule_night_light", name="夜间自动关灯",
                description="深夜23:00-06:00自动关闭所有灯光",
                conditions=[
                    Condition(source="time", op=ConditionOp.TIME_BETWEEN, value=["23:00", "06:00"]),
                ],
                actions=[
                    Action(target="scene:scene_sleep", command="activate"),
                ],
                cooldown_seconds=7200,
            ),
        ]
        for rule in defaults:
            self._rules[rule.id] = rule

    def set_device_manager(self, dm):
        self._device_manager = dm

    def set_scene_manager(self, sm):
        self._scene_manager = sm

    async def initialize(self):
        logger.info(f"自动化引擎初始化，已加载 {len(self._rules)} 条规则")
        if self.config.get("enabled", True):
            interval = self.config.get("evaluation_interval", 30)
            self._evaluation_task = asyncio.create_task(self._evaluation_loop(interval))

    async def _evaluation_loop(self, interval: int):
        while True:
            try:
                await self.evaluate_all()
            except Exception as e:
                logger.error(f"规则评估异常: {e}")
            await asyncio.sleep(interval)

    async def evaluate_all(self):
        """评估所有活跃规则"""
        for rule in sorted(self._rules.values(), key=lambda r: -r.priority):
            if rule.status != RuleStatus.ACTIVE:
                continue
            # 检查冷却
            if rule.last_triggered:
                elapsed = (datetime.now() - rule.last_triggered).total_seconds()
                if elapsed < rule.cooldown_seconds:
                    continue
            try:
                if await self._evaluate_conditions(rule.conditions):
                    await self._execute_rule(rule)
            except Exception as e:
                logger.error(f"规则评估失败 [{rule.name}]: {e}")

    async def _evaluate_conditions(self, conditions: list[Condition]) -> bool:
        """评估条件列表（AND逻辑）"""
        for cond in conditions:
            actual = await self._get_condition_value(cond.source)
            if not self._compare(actual, cond.op, cond.value):
                return False
        return True

    async def _get_condition_value(self, source: str) -> Any:
        """获取条件数据源的当前值"""
        if source.startswith("device:"):
            parts = source[7:].split(".", 1)
            device_id = parts[0]
            state_key = parts[1] if len(parts) > 1 else "value"
            if self._device_manager:
                device = self._device_manager.get_device(device_id)
                if device:
                    return device.state.get(state_key)
        elif source == "time":
            return datetime.now().time()
        return None

    def _compare(self, actual: Any, op: ConditionOp, expected: Any) -> bool:
        if actual is None:
            return False
        try:
            if op == ConditionOp.EQ:
                return actual == expected
            elif op == ConditionOp.NEQ:
                return actual != expected
            elif op == ConditionOp.GT:
                return float(actual) > float(expected)
            elif op == ConditionOp.GTE:
                return float(actual) >= float(expected)
            elif op == ConditionOp.LT:
                return float(actual) < float(expected)
            elif op == ConditionOp.LTE:
                return float(actual) <= float(expected)
            elif op == ConditionOp.IN:
                return actual in expected
            elif op == ConditionOp.CONTAINS:
                return expected in str(actual)
            elif op == ConditionOp.TIME_BETWEEN:
                from datetime import time as dt_time
                start_str, end_str = expected
                h1, m1 = map(int, start_str.split(":"))
                h2, m2 = map(int, end_str.split(":"))
                now = actual if isinstance(actual, dt_time) else datetime.now().time()
                start = dt_time(h1, m1)
                end = dt_time(h2, m2)
                if start <= end:
                    return start <= now <= end
                return now >= start or now <= end
        except Exception:
            return False
        return False

    async def _execute_rule(self, rule: Rule):
        """执行规则动作"""
        rule.last_triggered = datetime.now()
        rule.trigger_count += 1
        logger.info(f"🔥 规则触发: {rule.name}")

        for action in rule.actions:
            if action.delay_seconds > 0:
                await asyncio.sleep(action.delay_seconds)

            if action.target.startswith("device:"):
                device_id = action.target[7:]
                if self._device_manager:
                    await self._device_manager.control(device_id, action.command, action.params)
            elif action.target.startswith("scene:"):
                scene_id = action.target[6:]
                if self._scene_manager:
                    await self._scene_manager.activate(scene_id)
            elif action.target == "notification":
                logger.info(f"通知: {action.params.get('message', '')}")

        if self.event_bus:
            from .event_bus import Event, EventType
            await self.event_bus.emit(Event(
                type=EventType.RULE_EXECUTED,
                data={"rule_id": rule.id, "rule_name": rule.name},
                source="automation",
            ))

    def create_rule(self, rule: Rule):
        self._rules[rule.id] = rule

    def delete_rule(self, rule_id: str) -> bool:
        return self._rules.pop(rule_id, None) is not None

    def toggle_rule(self, rule_id: str) -> bool:
        rule = self._rules.get(rule_id)
        if rule:
            rule.status = RuleStatus.DISABLED if rule.status == RuleStatus.ACTIVE else RuleStatus.ACTIVE
            return True
        return False

    async def query(self, **kwargs) -> dict:
        return {"rules": [r.to_dict() for r in self._rules.values()]}
