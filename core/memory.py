"""SmartHome Butler - 记忆系统"""
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class Memory:
    """Agent 记忆系统：短期上下文 + 长期持久化"""

    def __init__(self, data_dir: str = "./data"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.short_term: list[dict] = []  # 当前会话上下文
        self.long_term_file = self.data_dir / "memory.json"
        self._long_term = self._load_long_term()

    def _load_long_term(self) -> dict:
        if self.long_term_file.exists():
            return json.loads(self.long_term_file.read_text(encoding="utf-8"))
        return {"interactions": [], "preferences": {}, "learned_rules": [], "device_notes": {}}

    def save(self):
        self.long_term_file.write_text(
            json.dumps(self._long_term, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

    def add_interaction(self, user_input: str, agent_response: str, actions: list[dict] = None):
        entry = {
            "timestamp": datetime.now().isoformat(),
            "user": user_input,
            "agent": agent_response,
            "actions": actions or [],
        }
        self.short_term.append(entry)
        self._long_term["interactions"].append(entry)
        if len(self._long_term["interactions"]) > 500:
            self._long_term["interactions"] = self._long_term["interactions"][-500:]
        self.save()

    def get_context(self, limit: int = 20) -> str:
        recent = self.short_term[-limit:]
        lines = []
        for entry in recent:
            lines.append(f"用户: {entry['user']}")
            lines.append(f"管家: {entry['agent']}")
        return "\n".join(lines)

    def set_preference(self, key: str, value):
        self._long_term["preferences"][key] = value
        self.save()

    def get_preference(self, key: str, default=None):
        return self._long_term["preferences"].get(key, default)

    def learn_rule(self, description: str, condition: str, action: str):
        self._long_term["learned_rules"].append({
            "description": description,
            "condition": condition,
            "action": action,
            "learned_at": datetime.now().isoformat(),
        })
        self.save()

    def note_device(self, device_id: str, note: str):
        self._long_term["device_notes"][device_id] = {
            "note": note,
            "updated_at": datetime.now().isoformat(),
        }
        self.save()

    def get_learned_rules(self) -> list[dict]:
        return self._long_term.get("learned_rules", [])
