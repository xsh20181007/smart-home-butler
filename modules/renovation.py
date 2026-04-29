"""SmartHome Butler - 装修项目管理模块"""
import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, date
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)


class ProjectStatus(str, Enum):
    PLANNING = "planning"
    IN_PROGRESS = "in_progress"
    ON_HOLD = "on_hold"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class StageStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    DELAYED = "delayed"


@dataclass
class BudgetItem:
    category: str
    estimated: float
    actual: float = 0
    notes: str = ""


@dataclass
class Stage:
    name: str
    status: StageStatus = StageStatus.PENDING
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    planned_days: int = 0
    contractor: str = ""
    notes: str = ""
    photos: list[str] = field(default_factory=list)
    checklist: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "status": self.status.value,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "end_date": self.end_date.isoformat() if self.end_date else None,
            "planned_days": self.planned_days,
            "contractor": self.contractor,
            "notes": self.notes,
            "checklist": self.checklist,
        }


@dataclass
class RenovationProject:
    id: str
    name: str
    address: str = ""
    area_sqm: float = 0
    status: ProjectStatus = ProjectStatus.PLANNING
    start_date: Optional[date] = None
    target_end_date: Optional[date] = None
    stages: list[Stage] = field(default_factory=list)
    budget: list[BudgetItem] = field(default_factory=list)
    contractors: list[dict] = field(default_factory=list)
    notes: list[dict] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> dict:
        total_estimated = sum(b.estimated for b in self.budget)
        total_actual = sum(b.actual for b in self.budget)
        return {
            "id": self.id,
            "name": self.name,
            "address": self.address,
            "area_sqm": self.area_sqm,
            "status": self.status.value,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "target_end_date": self.target_end_date.isoformat() if self.target_end_date else None,
            "stages": [s.to_dict() for s in self.stages],
            "budget": {
                "estimated_total": total_estimated,
                "actual_total": total_actual,
                "remaining": total_estimated - total_actual,
                "items": [{"category": b.category, "estimated": b.estimated,
                           "actual": b.actual} for b in self.budget],
            },
            "progress": self._calc_progress(),
        }

    def _calc_progress(self) -> float:
        if not self.stages:
            return 0
        completed = sum(1 for s in self.stages if s.status == StageStatus.COMPLETED)
        return round(completed / len(self.stages) * 100, 1)


class RenovationManager:
    """装修项目管理：进度跟踪、预算控制、供应商管理、验收清单"""

    def __init__(self, config: dict = None, event_bus=None):
        self.config = config or {}
        self.event_bus = event_bus
        self._projects: dict[str, RenovationProject] = {}
        self._default_stages = self.config.get("default_stages", [
            "设计", "拆改", "水电", "泥瓦", "木工", "油漆", "安装", "软装", "验收"
        ])

    async def initialize(self):
        logger.info("装修管理器初始化")

    def create_project(self, project: RenovationProject) -> str:
        """创建装修项目"""
        # 自动生成阶段
        if not project.stages:
            project.stages = [
                Stage(name=stage_name, planned_days=7)
                for stage_name in self._default_stages
            ]
        self._projects[project.id] = project
        logger.info(f"创建装修项目: {project.name}")
        return project.id

    def get_project(self, project_id: str) -> Optional[RenovationProject]:
        return self._projects.get(project_id)

    def update_stage(self, project_id: str, stage_name: str, updates: dict) -> bool:
        """更新阶段状态"""
        project = self._projects.get(project_id)
        if not project:
            return False
        for stage in project.stages:
            if stage.name == stage_name:
                if "status" in updates:
                    stage.status = StageStatus(updates["status"])
                if "start_date" in updates:
                    stage.start_date = date.fromisoformat(updates["start_date"])
                if "end_date" in updates:
                    stage.end_date = date.fromisoformat(updates["end_date"])
                if "contractor" in updates:
                    stage.contractor = updates["contractor"]
                if "notes" in updates:
                    stage.notes = updates["notes"]
                if "checklist" in updates:
                    stage.checklist = updates["checklist"]
                logger.info(f"更新阶段: {stage_name} -> {stage.status.value}")
                return True
        return False

    def add_budget_item(self, project_id: str, item: BudgetItem) -> bool:
        project = self._projects.get(project_id)
        if not project:
            return False
        project.budget.append(item)
        return True

    def record_expense(self, project_id: str, category: str, amount: float, notes: str = "") -> dict:
        """记录支出"""
        project = self._projects.get(project_id)
        if not project:
            return {"success": False, "error": "项目不存在"}
        for item in project.budget:
            if item.category == category:
                item.actual += amount
                return {
                    "success": True,
                    "category": category,
                    "total_actual": item.actual,
                    "estimated": item.estimated,
                    "over_budget": item.actual > item.estimated,
                }
        return {"success": False, "error": f"预算类别不存在: {category}"}

    def add_note(self, project_id: str, content: str, author: str = "管家"):
        project = self._projects.get(project_id)
        if project:
            project.notes.append({
                "content": content,
                "author": author,
                "timestamp": datetime.now().isoformat(),
            })

    def add_contractor(self, project_id: str, contractor: dict) -> bool:
        project = self._projects.get(project_id)
        if project:
            project.contractors.append(contractor)
            return True
        return False

    async def get_summary(self) -> dict:
        projects = []
        for p in self._projects.values():
            projects.append(p.to_dict())
        return {"projects": projects}

    async def query(self, **kwargs) -> dict:
        project_id = kwargs.get("project_id")
        if project_id:
            project = self._projects.get(project_id)
            return project.to_dict() if project else {"error": "项目不存在"}
        return await self.get_summary()
