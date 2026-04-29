"""SmartHome Butler - 入口文件"""
import asyncio
import logging
import sys
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent))

from core.agent import SmartHomeAgent
from web.app import start_web_server


async def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler("data/smarthome.log", encoding="utf-8"),
        ],
    )
    logger = logging.getLogger("main")
    logger.info("=" * 50)
    logger.info("🏠 SmartHome Butler v1.0.0")
    logger.info("=" * 50)

    # 创建 Agent
    agent = SmartHomeAgent()
    await agent.initialize()

    # 启动 Web 服务器
    web_config = agent.config.get("web", {})
    web_server = start_web_server(
        agent,
        host=web_config.get("host", "0.0.0.0"),
        port=web_config.get("port", 8080),
    )

    # 启动调度器
    await agent.scheduler.start()
    workers = await agent.executor.start()

    logger.info(f"🌐 Web Dashboard: http://localhost:{web_config.get('port', 8080)}")
    logger.info("🏠 SmartHome Butler 已就绪，等待指令...")

    # 运行 Web 服务器（阻塞）
    try:
        await web_server.serve()
    except KeyboardInterrupt:
        pass
    finally:
        await agent.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
