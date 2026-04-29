# 🏠 SmartHome Butler — 全自动智能家居管家 Agent

一个基于 LLM 的智能家居管家系统，支持设备控制、场景联动、自动化规则、能耗管理、安防监控，以及完整的装修项目管理。

## 架构概览

```
┌─────────────────────────────────────────────────────┐
│                   用户交互层                          │
│  Web Dashboard │ Voice CLI │ Telegram Bot │ API      │
├─────────────────────────────────────────────────────┤
│                 Agent 核心引擎                        │
│  Planner │ Executor │ Memory │ Context │ Scheduler   │
├─────────────────────────────────────────────────────┤
│                   功能模块层                          │
│  Devices │ Scenes │ Automation │ Energy │ Security   │
│  Renovation │ Weather │ Calendar │ Notification      │
├─────────────────────────────────────────────────────┤
│                  集成适配层                           │
│  MQTT │ HomeAssistant │ Zigbee │ WiFi │ BLE │ HTTP   │
├─────────────────────────────────────────────────────┤
│                  数据持久层                           │
│  SQLite │ Redis Cache │ Event Log │ State Store      │
└─────────────────────────────────────────────────────┘
```

## 核心特性

- 🤖 **LLM 驱动决策** — 自然语言理解 → 任务规划 → 自动执行
- 🏡 **全屋设备管理** — 灯光、空调、窗帘、传感器等统一管控
- 🎬 **场景联动** — 一键/定时/条件触发场景模式
- ⚡ **能耗优化** — 实时监控 + AI 节能策略
- 🔒 **安防系统** — 门锁、摄像头、烟雾/漏水报警
- 🔧 **装修管家** — 项目进度、预算、供应商、验收管理
- 📊 **可视化面板** — Web Dashboard 实时状态一览
- 🔄 **自愈能力** — 异常检测 + 自动故障恢复

## 快速开始

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置
cp config/config.example.yaml config/config.yaml
# 编辑 config.yaml 填入你的 API Key 和设备信息

# 3. 初始化数据库
python -m scripts.init_db

# 4. 启动
python -m core.agent
```

## 目录结构

```
smart-home-butler/
├── core/                    # 核心引擎
│   ├── agent.py             # Agent 主入口
│   ├── planner.py           # 任务规划器
│   ├── executor.py          # 任务执行器
│   ├── memory.py            # 记忆系统
│   ├── context.py           # 上下文管理
│   ├── scheduler.py         # 定时调度器
│   └── event_bus.py         # 事件总线
├── modules/                 # 功能模块
│   ├── devices.py           # 设备管理
│   ├── scenes.py            # 场景管理
│   ├── automation.py        # 自动化规则
│   ├── energy.py            # 能耗管理
│   ├── security.py          # 安防模块
│   ├── renovation.py        # 装修项目管理
│   ├── weather.py           # 天气服务
│   ├── notification.py      # 通知推送
│   └── health.py            # 系统健康监控
├── integrations/            # 外部集成
│   ├── mqtt_client.py       # MQTT 协议
│   ├── homeassistant.py     # Home Assistant
│   ├── xiaomi.py            # 小米米家
│   └── tuya.py              # 涂鸦智能
├── web/                     # Web Dashboard
│   ├── app.py               # Flask/FastAPI 应用
│   ├── api.py               # REST API
│   ├── static/              # 前端资源
│   └── templates/           # HTML 模板
├── config/                  # 配置文件
│   ├── config.yaml          # 主配置
│   └── devices.yaml         # 设备注册表
├── scripts/                 # 工具脚本
│   ├── init_db.py           # 数据库初始化
│   └── discovery.py         # 设备发现
├── tests/                   # 测试
├── data/                    # 数据存储
├── requirements.txt
└── README.md
```
