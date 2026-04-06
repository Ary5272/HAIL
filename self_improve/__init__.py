"""
Self-Improvement System

HAIL can analyze its own code, identify bottlenecks, and propose
(or apply) improvements. This is the system that makes HAIL evolve.
"""

from __future__ import annotations

import ast
import json
import time
from pathlib import Path
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from hail.core.node import Node


class SelfImprover:
    """
    Analyzes HAIL's own source code and runtime behavior to:
      - Identify performance bottlenecks
      - Suggest code improvements
      - Optimize prompt templates
      - Track improvement history
    """

    def __init__(self, node: "Node"):
        self.node = node
        self._improvements: list[dict] = []
        self._hail_root = Path(__file__).parent.parent

    def analyze_codebase(self) -> dict:
        """Static analysis of the HAIL codebase."""
        stats = {
            "total_files": 0,
            "total_lines": 0,
            "total_functions": 0,
            "total_classes": 0,
            "files": [],
        }

        for py_file in self._hail_root.rglob("*.py"):
            try:
                source = py_file.read_text(errors="replace")
                lines = len(source.splitlines())
                tree = ast.parse(source)
                functions = sum(1 for n in ast.walk(tree) if isinstance(n, ast.FunctionDef))
                classes = sum(1 for n in ast.walk(tree) if isinstance(n, ast.ClassDef))

                stats["total_files"] += 1
                stats["total_lines"] += lines
                stats["total_functions"] += functions
                stats["total_classes"] += classes
                stats["files"].append({
                    "path": str(py_file.relative_to(self._hail_root)),
                    "lines": lines,
                    "functions": functions,
                    "classes": classes,
                })
            except Exception:
                pass

        return stats

    def analyze_performance(self) -> dict:
        """Analyze runtime performance metrics."""
        profile = self.node.profile
        engine = self.node.intelligence

        perf = {
            "hardware_tier": profile.tier.name,
            "ram_usage_percent": round(
                (1 - profile.ram_available_mb / max(1, profile.ram_total_mb)) * 100, 1
            ),
            "model_loaded": engine.is_model_loaded if self.node._intelligence else False,
            "current_model": engine.current_model if self.node._intelligence else None,
            "memory_context_tokens": self.node.memory.context.token_count if self.node._memory else 0,
        }

        return perf

    def suggest_improvements(self) -> list[dict]:
        """Generate improvement suggestions based on analysis."""
        suggestions = []
        perf = self.analyze_performance()

        if perf["ram_usage_percent"] > 80:
            suggestions.append({
                "category": "performance",
                "priority": "high",
                "suggestion": "High RAM usage. Consider more aggressive context compression.",
                "affected": "memory/context.py",
            })

        if perf["memory_context_tokens"] > 3000:
            suggestions.append({
                "category": "memory",
                "priority": "medium",
                "suggestion": "Context memory growing large. Trigger compression.",
                "affected": "memory/__init__.py",
            })

        # Check skill reliability
        if self.node._memory:
            skills = self.node.memory.skills.list_all()
            unreliable = [s for s in skills if s.reliability < 0.5 and (s.success_count + s.fail_count) > 3]
            if unreliable:
                suggestions.append({
                    "category": "skills",
                    "priority": "medium",
                    "suggestion": f"{len(unreliable)} unreliable skills detected. Consider retraining.",
                    "affected": "memory/skills.py",
                })

        self._improvements.extend(suggestions)
        return suggestions

    def get_improvement_history(self) -> list[dict]:
        return self._improvements
