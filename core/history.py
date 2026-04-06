"""
Task History -- Full execution log + replay.

  hail history          Show past tasks
  hail replay <id>      Re-run a successful task

Every task HAIL executes is recorded with:
  - Input (what was asked)
  - Steps taken
  - Output produced
  - Whether it succeeded
  - Duration and resource usage

This creates a replayable log of everything HAIL has done.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional, TYPE_CHECKING

from hail.core.live_log import LiveLog, Step

if TYPE_CHECKING:
    from hail.core.node import Node


@dataclass
class TaskRecord:
    """Complete record of a task execution."""
    task_id: str
    command: str              # "build", "code", "run", "fix", "goal", etc.
    description: str
    timestamp: float = field(default_factory=time.time)
    duration: float = 0.0
    success: bool = False
    output: str = ""
    steps: list[dict] = field(default_factory=list)    # [{action, detail, timestamp}]
    errors: list[str] = field(default_factory=list)
    files_created: list[str] = field(default_factory=list)
    model_calls: int = 0
    iterations: int = 0
    strategy_used: str = ""    # Which evolution strategy was applied
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "TaskRecord":
        return cls(**d)

    @property
    def age_str(self) -> str:
        age = time.time() - self.timestamp
        if age < 60: return f"{age:.0f}s ago"
        if age < 3600: return f"{age/60:.0f}m ago"
        if age < 86400: return f"{age/3600:.1f}h ago"
        return f"{age/86400:.0f}d ago"

    @property
    def short_id(self) -> str:
        return self.task_id[:8]


class TaskHistory:
    """
    Persistent task execution history.
    Stored as a JSONL file (one record per line) for append efficiency.
    """

    def __init__(self, history_dir: str):
        self._dir = Path(history_dir)
        self._dir.mkdir(parents=True, exist_ok=True)
        self._file = self._dir / "history.jsonl"
        self._cache: list[TaskRecord] = []
        self._load()

    def _load(self):
        if self._file.exists():
            try:
                for line in self._file.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if line:
                        try:
                            self._cache.append(TaskRecord.from_dict(json.loads(line)))
                        except (json.JSONDecodeError, TypeError):
                            pass
            except Exception:
                pass

    def record(self, task: TaskRecord):
        """Append a task record to history."""
        self._cache.append(task)
        with open(self._file, "a", encoding="utf-8") as f:
            f.write(json.dumps(task.to_dict()) + "\n")

    def get_all(self, limit: int = 50) -> list[TaskRecord]:
        """Get recent task records, newest first."""
        return list(reversed(self._cache[-limit:]))

    def get_by_id(self, task_id: str) -> Optional[TaskRecord]:
        """Find a task by ID (or short ID prefix)."""
        for t in self._cache:
            if t.task_id == task_id or t.task_id.startswith(task_id):
                return t
        return None

    def get_successes(self, limit: int = 20) -> list[TaskRecord]:
        """Get successful tasks."""
        return [t for t in reversed(self._cache) if t.success][:limit]

    def get_failures(self, limit: int = 20) -> list[TaskRecord]:
        """Get failed tasks."""
        return [t for t in reversed(self._cache) if not t.success][:limit]

    def search(self, query: str, limit: int = 20) -> list[TaskRecord]:
        """Search history by description."""
        query_lower = query.lower()
        results = []
        for t in reversed(self._cache):
            if query_lower in t.description.lower() or query_lower in t.command:
                results.append(t)
                if len(results) >= limit:
                    break
        return results

    def get_stats(self) -> dict:
        """Overall history statistics."""
        if not self._cache:
            return {"total": 0, "successes": 0, "failures": 0, "success_rate": 0}

        total = len(self._cache)
        successes = sum(1 for t in self._cache if t.success)
        commands = {}
        for t in self._cache:
            commands[t.command] = commands.get(t.command, 0) + 1

        return {
            "total": total,
            "successes": successes,
            "failures": total - successes,
            "success_rate": round(successes / total, 2),
            "commands": commands,
            "avg_duration": round(sum(t.duration for t in self._cache) / total, 1),
        }

    def clear(self):
        """Clear all history."""
        self._cache.clear()
        if self._file.exists():
            self._file.unlink()
