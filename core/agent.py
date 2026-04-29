"""SmartHome Butler - Agent 主入口"""
import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Optional

import yaml

from .context import ContextManager
from .event_bus import Event, EventBus, EventType, get_event_bus
from .executor import Executor
from .memory import Memory
from .planner import Planner, TaskPriority
from .scheduler import Scheduler

logger = logging.getLogger(__name__)


class SmartHomeAgent:
    """智能家居管家 Agent 主类"""

    def __init__(self, config_path: str = "config/config.yaml"):
        self.config = self._load_config(config_path)
        self.event_bus = get_event_bus()
        self.memory = Memory(self.config["system"]["data_dir"])
        self.context = ContextManager()
        self.planner = Planner()
        self.scheduler = Scheduler()
        self.executor: Optional[Executor] = None
        self.modules: dict = {}
        self._llm_client = None
        self._running = False

    def _load_config(self, path: str) -> dict:
        config_path = Path(path)
        if not config_path.exists():
            raise FileNotFoundError(f"配置文件不存在: {path}")
        with open(config_path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)
        # 替换环境变量
        config_str = json.dumps(config)
        for key, value in os.environ.items():
            config_str = config_str.replace(f"${{{key}}}", value)
        return json.loads(config_str)

    async def initialize(self):
        """初始化所有模块"""
        logger.info("🏠 SmartHome Butler 正在初始化...")

        # 初始化 LLM
        await self._init_llm()

        # 加载功能模块
        await self._load_modules()

        # 初始化执行器
        self.executor = Executor(self.event_bus, self.modules)

        # 注册系统事件处理
        self._register_event_handlers()

        # 注册定时任务
        self._register_scheduled_jobs()

        # 发布启动事件
        await self.event_bus.emit(Event(
            type=EventType.SYSTEM_STARTUP,
            source="agent"
        ))

        logger.info("✅ SmartHome Butler 初始化完成")

    async def _init_llm(self):
        """初始化 LLM 客户端"""
        llm_config = self.config.get("llm", {})
        provider = llm_config.get("provider", "openai")

        if provider == "openai":
            try:
                from openai import AsyncOpenAI
                self._llm_client = AsyncOpenAI(
                    api_key=llm_config.get("api_key"),
                    base_url=llm_config.get("base_url"),
                )
                logger.info(f"LLM 初始化: OpenAI ({llm_config.get('model', 'gpt-4o')})")
            except ImportError:
                logger.warning("openai 库未安装，LLM 功能不可用")
        elif provider == "anthropic":
            try:
                from anthropic import AsyncAnthropic
                self._llm_client = AsyncAnthropic(
                    api_key=llm_config.get("api_key"),
                )
                logger.info(f"LLM 初始化: Anthropic")
            except ImportError:
                logger.warning("anthropic 库未安装，LLM 功能不可用")

    async def _load_modules(self):
        """动态加载功能模块"""
        from ..modules.devices import DeviceManager
        from ..modules.scenes import SceneManager
        from ..modules.automation import AutomationEngine
        from ..modules.energy import EnergyManager
        from ..modules.security import SecurityManager
        from ..modules.renovation import RenovationManager
        from ..modules.weather import WeatherService
        from ..modules.notification import NotificationService

        module_classes = {
            "devices": DeviceManager,
            "scenes": SceneManager,
            "automation": AutomationEngine,
            "energy": EnergyManager,
            "security": SecurityManager,
            "renovation": RenovationManager,
            "weather": WeatherService,
            "notification": NotificationService,
        }

        for name, cls in module_classes.items():
            try:
                module = cls(config=self.config.get(name, {}), event_bus=self.event_bus)
                if hasattr(module, "initialize"):
                    await module.initialize()
                self.modules[name] = module
                logger.info(f"模块加载成功: {name}")
            except Exception as e:
                logger.error(f"模块加载失败: {name} - {e}")

    def _register_event_handlers(self):
        """注册核心事件处理器"""
        self.event_bus.on(EventType.DEVICE_ERROR, self._handle_device_error)
        self.event_bus.on(EventType.ALARM_TRIGGERED, self._handle_alarm)
        self.event_bus.on(EventType.ENERGY_BUDGET_EXCEEDED, self._handle_energy_alert)

    def _register_scheduled_jobs(self):
        """注册定时任务"""
        self.scheduler.add_interval_job(
            "refresh_context", "刷新环境上下文", 60,
            self.context.refresh, {"modules": self.modules}
        )
        self.scheduler.add_interval_job(
            "energy_check", "能耗检查", 3600,
            self._check_energy
        )
        if self.config.get("weather", {}).get("city"):
            self.scheduler.add_interval_job(
                "weather_update", "天气更新", 1800,
                self._update_weather
            )

    async def _handle_device_error(self, event: Event):
        device_id = event.data.get("device_id", "未知")
        error = event.data.get("error", "未知错误")
        logger.warning(f"设备异常: {device_id} - {error}")
        if "notification" in self.modules:
            await self.modules["notification"].send(
                title="⚠️ 设备异常",
                message=f"设备 {device_id} 出现异常: {error}"
            )

    async def _handle_alarm(self, event: Event):
        alarm_type = event.data.get("type", "未知")
        logger.critical(f"🚨 安防警报: {alarm_type}")
        if "notification" in self.modules:
            await self.modules["notification"].send(
                title="🚨 安防警报",
                message=f"警报类型: {alarm_type}",
                priority="urgent"
            )

    async def _handle_energy_alert(self, event: Event):
        logger.warning("能耗超出月度预算!")

    async def _check_energy(self):
        if "energy" in self.modules:
            await self.modules["energy"].check_budget()

    async def _update_weather(self):
        if "weather" in self.modules:
            await self.modules["weather"].update()

    async def process_command(self, user_input: str) -> str:
        """处理用户自然语言指令"""
        logger.info(f"用户指令: {user_input}")

        # 1. 通过 LLM 解析意图
        intent = await self._parse_intent(user_input)

        # 2. 规划任务
        tasks = await self.planner.plan_from_intent(intent)

        # 3. 执行任务
        results = []
        for task in tasks:
            await self.executor.submit(task)
            # 等待完成
            while task.status.value in ("pending", "running"):
                await asyncio.sleep(0.1)
            if task.status.value == "success":
                results.append(task.result)
            else:
                results.append(f"任务失败: {task.error}")

        # 4. 生成回复
        response = await self._generate_response(user_input, intent, results)

        # 5. 记忆
        self.memory.add_interaction(user_input, response, [t.to_dict() for t in tasks])

        return response

    async def _parse_intent(self, user_input: str) -> dict:
        """用 LLM 解析用户意图"""
        if not self._llm_client:
            return {"type": "query", "query": user_input}

        context = self.context.get_prompt_context()
        memory_context = self.memory.get_context(limit=5)
        devices = self.modules.get("devices")
        device_list = ""
        if devices:
            device_list = devices.get_device_list_prompt()

        system_prompt = f"""你是一个智能家居管家的意图解析器。将用户的自然语言指令解析为JSON格式。

当前环境上下文:
{context}

可用设备:
{device_list}

最近对话:
{memory_context}

请返回以下JSON格式:
{{
  "type": "device_control|scene_activate|query|automation|multi_step",
  "device_id": "设备ID（如适用）",
  "device_name": "设备名称",
  "command": "on|off|set|toggle|dim|...",
  "value": "设定值（如适用）",
  "scene_id": "场景ID（如适用）",
  "scene_name": "场景名称",
  "query": "查询内容",
  "target_module": "目标模块",
  "params": {{}},
  "steps": [] // multi_step时使用
}}

只返回JSON，不要其他内容。"""

        try:
            response = await self._llm_client.chat.completions.create(
                model=self.config["llm"]["model"],
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_input},
                ],
                max_tokens=1024,
                temperature=0.1,
            )
            content = response.choices[0].message.content
            # 提取JSON
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                content = content.split("```")[1].split("```")[0]
            return json.loads(content.strip())
        except Exception as e:
            logger.error(f"意图解析失败: {e}")
            return {"type": "query", "query": user_input}

    async def _generate_response(self, user_input: str, intent: dict, results: list) -> str:
        """生成自然语言回复"""
        if not self._llm_client:
            if results:
                return f"已完成操作: {json.dumps(results, ensure_ascii=False)}"
            return "操作已执行。"

        context = self.context.get_prompt_context()
        prompt = f"""你是智能家居管家，根据以下信息生成简洁的中文回复。

用户指令: {user_input}
解析意图: {json.dumps(intent, ensure_ascii=False)}
执行结果: {json.dumps(results, ensure_ascii=False)}
当前环境: {context}

生成一条简洁、有温度的回复（不超过100字）。"""

        try:
            response = await self._llm_client.chat.completions.create(
                model=self.config["llm"]["model"],
                messages=[{"role": "user", "content": prompt}],
                max_tokens=256,
                temperature=0.5,
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.error(f"生成回复失败: {e}")
            return f"操作已完成。结果: {results}"

    async def run(self):
        """启动 Agent 主循环"""
        await self.initialize()
        self._running = True
        await self.scheduler.start()
        workers = await self.executor.start()

        logger.info("🏠 SmartHome Butler 已启动，等待指令...")

        try:
            while self._running:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            pass
        finally:
            await self.shutdown()

    async def shutdown(self):
        self._running = False
        await self.scheduler.stop()
        await self.executor.stop()
        await self.event_bus.emit(Event(type=EventType.SYSTEM_SHUTDOWN, source="agent"))
        logger.info("🏠 SmartHome Butler 已关闭")


async def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    agent = SmartHomeAgent()
    await agent.run()


if __name__ == "__main__":
    asyncio.run(main())
