"""SmartHome Butler - 数据库初始化脚本"""
import asyncio
import logging
from pathlib import Path

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def init_database():
    """初始化 SQLite 数据库"""
    import aiosqlite

    db_path = Path("data/smarthome.db")
    db_path.parent.mkdir(parents=True, exist_ok=True)

    async with aiosqlite.connect(str(db_path)) as db:
        # 设备表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS devices (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                type TEXT NOT NULL,
                room TEXT DEFAULT '',
                status TEXT DEFAULT 'offline',
                state TEXT DEFAULT '{}',
                capabilities TEXT DEFAULT '[]',
                integration TEXT DEFAULT 'mqtt',
                metadata TEXT DEFAULT '{}',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 场景表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS scenes (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                icon TEXT DEFAULT '🎬',
                actions TEXT DEFAULT '[]',
                triggers TEXT DEFAULT '[]',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_activated TIMESTAMP,
                activation_count INTEGER DEFAULT 0
            )
        """)

        # 自动化规则表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS rules (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                conditions TEXT DEFAULT '[]',
                actions TEXT DEFAULT '[]',
                status TEXT DEFAULT 'active',
                cooldown_seconds INTEGER DEFAULT 60,
                last_triggered TIMESTAMP,
                trigger_count INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 事件日志表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS event_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                source TEXT DEFAULT '',
                data TEXT DEFAULT '{}',
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 能耗记录表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS energy_readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT,
                watts REAL,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 装修项目表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS renovation_projects (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                address TEXT DEFAULT '',
                area_sqm REAL DEFAULT 0,
                status TEXT DEFAULT 'planning',
                start_date DATE,
                target_end_date DATE,
                stages TEXT DEFAULT '[]',
                budget TEXT DEFAULT '[]',
                contractors TEXT DEFAULT '[]',
                notes TEXT DEFAULT '[]',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 安防事件表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS security_events (
                id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                device_id TEXT DEFAULT '',
                level TEXT DEFAULT 'info',
                message TEXT DEFAULT '',
                acknowledged INTEGER DEFAULT 0,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 通知历史表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                message TEXT DEFAULT '',
                channel TEXT DEFAULT '',
                priority TEXT DEFAULT 'normal',
                sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        await db.commit()
        logger.info("✅ 数据库初始化完成")

        # 创建索引
        await db.execute("CREATE INDEX IF NOT EXISTS idx_events_type ON event_log(event_type)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_events_time ON event_log(timestamp)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_energy_time ON energy_readings(timestamp)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_security_time ON security_events(timestamp)")
        await db.commit()
        logger.info("✅ 索引创建完成")


if __name__ == "__main__":
    asyncio.run(init_database())
