"""SmartHome Butler - 测试套件"""
import asyncio
import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.event_bus import EventBus, Event, EventType
from core.planner import Planner, TaskPriority
from core.memory import Memory
from modules.devices import DeviceManager, Device, DeviceType, DeviceStatus
from modules.scenes import SceneManager, Scene, SceneAction
from modules.automation import AutomationEngine, Rule, Condition, ConditionOp, Action
from modules.energy import EnergyManager
from modules.security import SecurityManager, AlarmState
from modules.renovation import RenovationManager, RenovationProject, Stage, BudgetItem
from modules.notification import NotificationService


# ============ Event Bus Tests ============

class TestEventBus:
    def setup_method(self):
        self.bus = EventBus()

    @pytest.mark.asyncio
    async def test_emit_subscribe(self):
        received = []
        async def handler(event: Event):
            received.append(event)

        self.bus.on(EventType.DEVICE_STATE_CHANGED, handler)
        await self.bus.emit(Event(type=EventType.DEVICE_STATE_CHANGED, data={"test": True}))

        assert len(received) == 1
        assert received[0].data["test"] is True

    @pytest.mark.asyncio
    async def test_global_handler(self):
        received = []
        async def handler(event: Event):
            received.append(event)

        self.bus.on_all(handler)
        await self.bus.emit(Event(type=EventType.DEVICE_ONLINE, source="test"))
        await self.bus.emit(Event(type=EventType.ALARM_TRIGGERED, source="test"))

        assert len(received) == 2

    @pytest.mark.asyncio
    async def test_history(self):
        for i in range(5):
            await self.bus.emit(Event(type=EventType.USER_COMMAND, data={"i": i}))

        history = self.bus.get_history(EventType.USER_COMMAND)
        assert len(history) == 5

    def test_stats(self):
        stats = self.bus.stats
        assert "handlers" in stats
        assert "history_size" in stats


# ============ Planner Tests ============

class TestPlanner:
    def setup_method(self):
        self.planner = Planner()

    @pytest.mark.asyncio
    async def test_device_control_intent(self):
        intent = {
            "type": "device_control",
            "device_id": "light_living",
            "device_name": "客厅灯",
            "command": "on",
        }
        tasks = await self.planner.plan_from_intent(intent)
        assert len(tasks) == 1
        assert tasks[0].module == "devices"
        assert tasks[0].action == "control"

    @pytest.mark.asyncio
    async def test_scene_intent(self):
        intent = {"type": "scene_activate", "scene_id": "scene_sleep"}
        tasks = await self.planner.plan_from_intent(intent)
        assert len(tasks) == 1
        assert tasks[0].module == "scenes"

    @pytest.mark.asyncio
    async def test_multi_step_intent(self):
        intent = {
            "type": "multi_step",
            "steps": [
                {"type": "device_control", "device_id": "light_living", "command": "on"},
                {"type": "scene_activate", "scene_id": "scene_home"},
            ],
        }
        tasks = await self.planner.plan_from_intent(intent)
        assert len(tasks) == 2

    def test_create_task(self):
        task = self.planner.create_task("测试任务", "devices", "control", {"device_id": "x"})
        assert task.name == "测试任务"
        assert task.module == "devices"


# ============ Memory Tests ============

class TestMemory:
    def setup_method(self, tmp_path=None):
        self.memory = Memory("/tmp/test_smarthome")

    def test_add_interaction(self):
        self.memory.add_interaction("打开灯", "已打开客厅灯", [{"action": "on"}])
        assert len(self.memory.short_term) == 1

    def test_get_context(self):
        self.memory.add_interaction("你好", "你好！有什么可以帮你的？")
        context = self.memory.get_context()
        assert "你好" in context

    def test_preferences(self):
        self.memory.set_preference("default_temp", 26)
        assert self.memory.get_preference("default_temp") == 26

    def test_learn_rule(self):
        self.memory.learn_rule("晚上关灯", "time > 23:00", "turn_off_lights")
        rules = self.memory.get_learned_rules()
        assert len(rules) >= 1


# ============ Device Manager Tests ============

class TestDeviceManager:
    def setup_method(self):
        self.dm = DeviceManager()

    @pytest.mark.asyncio
    async def test_register_device(self):
        device = Device(id="test_light", name="测试灯", type=DeviceType.LIGHT, room="客厅")
        self.dm.register_device(device)
        assert self.dm.get_device("test_light") is not None

    @pytest.mark.asyncio
    async def test_control_device(self):
        device = Device(id="test_light", name="测试灯", type=DeviceType.LIGHT, room="客厅")
        self.dm.register_device(device)
        result = await self.dm.control("test_light", "on")
        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_control_nonexistent(self):
        result = await self.dm.control("nonexistent", "on")
        assert result["success"] is False

    def test_get_by_room(self):
        self.dm.register_device(Device(id="l1", name="灯1", type=DeviceType.LIGHT, room="客厅"))
        self.dm.register_device(Device(id="l2", name="灯2", type=DeviceType.LIGHT, room="卧室"))
        assert len(self.dm.get_devices_by_room("客厅")) == 1

    def test_get_by_type(self):
        self.dm.register_device(Device(id="l1", name="灯1", type=DeviceType.LIGHT))
        self.dm.register_device(Device(id="s1", name="传感器1", type=DeviceType.SENSOR))
        assert len(self.dm.get_devices_by_type(DeviceType.LIGHT)) == 1


# ============ Scene Manager Tests ============

class TestSceneManager:
    def setup_method(self):
        self.sm = SceneManager()

    def test_default_scenes(self):
        scenes = self.sm.get_all_scenes()
        assert len(scenes) >= 5

    def test_get_scene(self):
        scene = self.sm.get_scene("scene_home")
        assert scene is not None
        assert scene.name == "回家模式"

    @pytest.mark.asyncio
    async def test_activate_scene(self):
        result = await self.sm.activate("scene_home")
        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_activate_nonexistent(self):
        result = await self.sm.activate("nonexistent")
        assert result["success"] is False

    def test_create_delete_scene(self):
        scene = Scene(id="test_scene", name="测试场景")
        self.sm.create_scene(scene)
        assert self.sm.get_scene("test_scene") is not None
        assert self.sm.delete_scene("test_scene") is True


# ============ Automation Engine Tests ============

class TestAutomationEngine:
    def setup_method(self):
        self.engine = AutomationEngine()

    def test_default_rules(self):
        assert len(self._rules()) >= 4

    def _rules(self):
        return self.engine._rules

    def test_create_rule(self):
        rule = Rule(id="test_rule", name="测试规则")
        self.engine.create_rule(rule)
        assert "test_rule" in self.engine._rules

    def test_delete_rule(self):
        rule = Rule(id="test_rule", name="测试规则")
        self.engine.create_rule(rule)
        assert self.engine.delete_rule("test_rule") is True

    def test_toggle_rule(self):
        rule = Rule(id="test_rule", name="测试规则")
        self.engine.create_rule(rule)
        self.engine.toggle_rule("test_rule")
        from modules.automation import RuleStatus
        assert self.engine._rules["test_rule"].status == RuleStatus.DISABLED

    def test_compare_operators(self):
        assert self.engine._compare(25, ConditionOp.GT, 20) is True
        assert self.engine._compare(25, ConditionOp.LT, 20) is False
        assert self.engine._compare(25, ConditionOp.EQ, 25) is True
        assert self.engine._compare(25, ConditionOp.GTE, 25) is True
        assert self.engine._compare(10, ConditionOp.IN, [5, 10, 15]) is True


# ============ Energy Manager Tests ============

class TestEnergyManager:
    def setup_method(self):
        self.em = EnergyManager()

    @pytest.mark.asyncio
    async def test_get_current_usage(self):
        usage = await self.em.get_current_usage()
        assert "watts" in usage
        assert "kwh_today" in usage

    @pytest.mark.asyncio
    async def test_get_report(self):
        report = await self.em.get_report(7)
        assert report["period_days"] == 7
        assert "total_kwh" in report
        assert "tips" in report

    def test_generate_tips(self):
        tips = self.em._generate_tips()
        assert len(tips) >= 3


# ============ Security Manager Tests ============

class TestSecurityManager:
    def setup_method(self):
        self.sm = SecurityManager()

    @pytest.mark.asyncio
    async def test_arm_disarm(self):
        await self.sm.arm("away")
        assert self.sm._alarm_state == AlarmState.ARMED_AWAY
        await self.sm.disarm()
        assert self.sm._alarm_state == AlarmState.DISARMED

    @pytest.mark.asyncio
    async def test_handle_event(self):
        event = await self.sm.handle_event("motion", "camera_door", "检测到移动")
        assert event.type == "motion"
        assert len(self.sm._events) == 1

    @pytest.mark.asyncio
    async def test_get_status(self):
        status = await self.sm.get_status()
        assert "armed" in status
        assert "recent_events" in status


# ============ Renovation Manager Tests ============

class TestRenovationManager:
    def setup_method(self):
        self.rm = RenovationManager()

    def test_create_project(self):
        project = RenovationProject(
            id="reno_001", name="新房装修", address="XX小区", area_sqm=120,
        )
        pid = self.rm.create_project(project)
        assert pid == "reno_001"
        assert self.rm.get_project("reno_001") is not None

    def test_default_stages(self):
        project = RenovationProject(id="reno_001", name="装修")
        self.rm.create_project(project)
        assert len(project.stages) == 9  # 默认9个阶段

    def test_update_stage(self):
        project = RenovationProject(id="reno_001", name="装修")
        self.rm.create_project(project)
        result = self.rm.update_stage("reno_001", "设计", {"status": "completed"})
        assert result is True

    def test_record_expense(self):
        project = RenovationProject(id="reno_001", name="装修")
        project.budget.append(BudgetItem(category="水电", estimated=15000))
        self.rm.create_project(project)
        result = self.rm.record_expense("reno_001", "水电", 3000, "材料费")
        assert result["success"] is True

    def test_add_note(self):
        project = RenovationProject(id="reno_001", name="装修")
        self.rm.create_project(project)
        self.rm.add_note("reno_001", "今天开工了")
        assert len(project.notes) == 1


# ============ Notification Service Tests ============

class TestNotificationService:
    def setup_method(self):
        self.ns = NotificationService()

    @pytest.mark.asyncio
    async def test_send_no_channels(self):
        # 没有启用渠道时应该不报错
        result = await self.ns.send("测试", "测试消息")
        assert isinstance(result, dict)
