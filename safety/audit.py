"""
Audit Logger — Transparent reasoning and action logs.

Records every significant action for inspection and debugging.
Writes to both in-memory buffer and optional log file.
"""

from __future__ import annotations

import json
import logging
import time
from collections import deque
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Optional


@dataclass
class AuditEntry:
    timestamp: float = field(default_factory=time.time)
    category: str = "action"    # action, decision, error, permission
    agent: str = ""
    action: str = ""
    details: dict = field(default_factory=dict)
    result: str = ""
    success: bool = True


class AuditLogger:
    """Records and persists audit trail."""

    def __init__(self, log_dir: Optional[Path] = None, max_memory_entries: int = 1000):
        self._buffer: deque[AuditEntry] = deque(maxlen=max_memory_entries)
        self._log_dir = log_dir
        self._file_logger = None

        if log_dir:
            log_dir.mkdir(parents=True, exist_ok=True)
            self._file_logger = logging.getLogger("hail.audit")
            handler = logging.FileHandler(log_dir / "audit.jsonl")
            handler.setFormatter(logging.Formatter("%(message)s"))
            self._file_logger.addHandler(handler)
            self._file_logger.setLevel(logging.INFO)

    def log(
        self,
        action: str,
        category: str = "action",
        agent: str = "",
        details: dict = None,
        result: str = "",
        success: bool = True,
    ):
        entry = AuditEntry(
            category=category,
            agent=agent,
            action=action,
            details=details or {},
            result=result,
            success=success,
        )
        self._buffer.append(entry)

        if self._file_logger:
            self._file_logger.info(json.dumps(asdict(entry)))

    def recent(self, n: int = 20, category: str = None) -> list[dict]:
        entries = list(self._buffer)
        if category:
            entries = [e for e in entries if e.category == category]
        return [asdict(e) for e in entries[-n:]]

    def search(self, query: str, limit: int = 20) -> list[dict]:
        query_lower = query.lower()
        results = []
        for entry in reversed(self._buffer):
            text = f"{entry.action} {entry.agent} {entry.result} {json.dumps(entry.details)}"
            if query_lower in text.lower():
                results.append(asdict(entry))
                if len(results) >= limit:
                    break
        return results
