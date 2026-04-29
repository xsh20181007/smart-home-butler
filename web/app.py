"""SmartHome Butler - Web Dashboard & REST API"""
import asyncio
import json
import logging
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from starlette.requests import Request

logger = logging.getLogger(__name__)

app = FastAPI(title="SmartHome Butler", version="1.0.0")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 静态文件和模板
web_dir = Path(__file__).parent
app.mount("/static", StaticFiles(directory=str(web_dir / "static")), name="static")
templates = Jinja2Templates(directory=str(web_dir / "templates"))

# Agent 引用（启动时注入）
_agent = None


def set_agent(agent):
    global _agent
    _agent = agent


# ============ Pydantic Models ============

class CommandRequest(BaseModel):
    command: str


class SceneRequest(BaseModel):
    scene_id: str


class DeviceControlRequest(BaseModel):
    device_id: str
    command: str
    value: Optional[dict] = None


class RuleRequest(BaseModel):
    name: str
    conditions: list[dict]
    actions: list[dict]
    cooldown_seconds: int = 60


# ============ Web 页面 ============

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse("dashboard.html", {"request": request})


# ============ REST API ============

@app.get("/api/status")
async def get_status():
    if not _agent:
        raise HTTPException(503, "Agent 未初始化")
    return {
        "name": _agent.config["system"]["name"],
        "version": _agent.config["system"]["version"],
        "modules": list(_agent.modules.keys()),
        "status": "running",
    }


@app.get("/api/devices")
async def get_devices():
    if not _agent or "devices" not in _agent.modules:
        raise HTTPException(503, "设备模块未就绪")
    devices = _agent.modules["devices"].get_all_devices()
    return {"devices": [d.to_dict() for d in devices]}


@app.post("/api/devices/control")
async def control_device(req: DeviceControlRequest):
    if not _agent or "devices" not in _agent.modules:
        raise HTTPException(503, "设备模块未就绪")
    result = await _agent.modules["devices"].control(req.device_id, req.command, req.value)
    if not result.get("success"):
        raise HTTPException(400, result.get("error", "操作失败"))
    return result


@app.get("/api/scenes")
async def get_scenes():
    if not _agent or "scenes" not in _agent.modules:
        raise HTTPException(503, "场景模块未就绪")
    scenes = _agent.modules["scenes"].get_all_scenes()
    return {"scenes": [s.to_dict() for s in scenes]}


@app.post("/api/scenes/activate")
async def activate_scene(req: SceneRequest):
    if not _agent or "scenes" not in _agent.modules:
        raise HTTPException(503, "场景模块未就绪")
    result = await _agent.modules["scenes"].activate(req.scene_id)
    if not result.get("success"):
        raise HTTPException(400, result.get("error", "场景激活失败"))
    return result


@app.get("/api/automation/rules")
async def get_rules():
    if not _agent or "automation" not in _agent.modules:
        raise HTTPException(503, "自动化模块未就绪")
    return await _agent.modules["automation"].query()


@app.get("/api/energy")
async def get_energy():
    if not _agent or "energy" not in _agent.modules:
        raise HTTPException(503, "能耗模块未就绪")
    return await _agent.modules["energy"].get_current_usage()


@app.get("/api/energy/report")
async def get_energy_report(days: int = 7):
    if not _agent or "energy" not in _agent.modules:
        raise HTTPException(503, "能耗模块未就绪")
    return await _agent.modules["energy"].get_report(days)


@app.get("/api/security")
async def get_security():
    if not _agent or "security" not in _agent.modules:
        raise HTTPException(503, "安防模块未就绪")
    return await _agent.modules["security"].get_status()


@app.post("/api/security/arm")
async def arm_security(mode: str = "away"):
    if not _agent or "security" not in _agent.modules:
        raise HTTPException(503, "安防模块未就绪")
    return await _agent.modules["security"].arm(mode)


@app.post("/api/security/disarm")
async def disarm_security():
    if not _agent or "security" not in _agent.modules:
        raise HTTPException(503, "安防模块未就绪")
    return await _agent.modules["security"].disarm()


@app.get("/api/weather")
async def get_weather():
    if not _agent or "weather" not in _agent.modules:
        raise HTTPException(503, "天气模块未就绪")
    return await _agent.modules["weather"].get_current()


@app.get("/api/renovation")
async def get_renovation():
    if not _agent or "renovation" not in _agent.modules:
        raise HTTPException(503, "装修模块未就绪")
    return await _agent.modules["renovation"].get_summary()


@app.get("/api/system/health")
async def get_system_health():
    if not _agent:
        raise HTTPException(503, "Agent 未初始化")
    if "health" in _agent.modules:
        return await _agent.modules["health"].get_system_status()
    return {"status": "ok"}


@app.post("/api/command")
async def natural_command(req: CommandRequest):
    """自然语言指令接口"""
    if not _agent:
        raise HTTPException(503, "Agent 未初始化")
    try:
        response = await _agent.process_command(req.command)
        return {"response": response}
    except Exception as e:
        raise HTTPException(500, str(e))


# ============ WebSocket ============

class ConnectionManager:
    def __init__(self):
        self.active: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws: WebSocket):
        self.active.remove(ws)

    async def broadcast(self, message: dict):
        for ws in self.active:
            try:
                await ws.send_json(message)
            except Exception:
                pass


ws_manager = ConnectionManager()


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws_manager.connect(ws)
    try:
        while True:
            data = await ws.receive_json()
            command = data.get("command", "")
            if command and _agent:
                response = await _agent.process_command(command)
                await ws.send_json({"type": "response", "data": response})
    except WebSocketDisconnect:
        ws_manager.disconnect(ws)


def start_web_server(agent, host: str = "0.0.0.0", port: int = 8080):
    """启动 Web 服务器"""
    import uvicorn
    set_agent(agent)
    config = uvicorn.Config(app, host=host, port=port, log_level="info")
    server = uvicorn.Server(config)
    return server
