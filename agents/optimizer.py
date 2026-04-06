"""
System Optimization Agent

Monitors system performance and automatically:
  - Adjusts model quantization
  - Manages memory pressure
  - Optimizes scheduling parameters
  - Suggests hardware upgrades
"""

from __future__ import annotations

import logging
from typing import Any, TYPE_CHECKING

from hail.agents.base import Agent, TaskGoal, PlanStep
from hail.core.hardware import ComputeTier

if TYPE_CHECKING:
    from hail.core.node import Node

logger = logging.getLogger(__name__)


class OptimizerAgent(Agent):
    agent_type = "optimizer"

    async def plan(self, goal: TaskGoal) -> list[PlanStep]:
        steps = [
            PlanStep(
                description="Analyze current resource usage",
                action="analyze_resources",
            ),
            PlanStep(
                description="Check memory pressure",
                action="check_memory",
            ),
            PlanStep(
                description="Evaluate model efficiency",
                action="check_model",
            ),
            PlanStep(
                description="Generate optimization recommendations",
                action="recommend",
            ),
        ]
        if "apply" in goal.description.lower() or "auto" in goal.description.lower():
            steps.append(PlanStep(
                description="Apply optimizations",
                action="apply",
            ))
        return steps

    async def execute_step(self, step: PlanStep) -> Any:
        if step.action == "analyze_resources":
            return self._analyze_resources()
        elif step.action == "check_memory":
            return self._check_memory()
        elif step.action == "check_model":
            return self._check_model()
        elif step.action == "recommend":
            return self._generate_recommendations()
        elif step.action == "apply":
            return await self._apply_optimizations()
        return None

    def _analyze_resources(self) -> dict:
        profile = self.node.profile
        return {
            "tier": profile.tier.name,
            "cpu_percent": profile.cpu_percent,
            "ram_used_percent": round(
                (1 - profile.ram_available_mb / max(1, profile.ram_total_mb)) * 100, 1
            ),
            "ram_available_mb": profile.ram_available_mb,
            "gpu_available": profile.gpu_available,
            "total_vram_mb": profile.total_vram_mb,
        }

    def _check_memory(self) -> dict:
        profile = self.node.profile
        ram_pressure = profile.ram_available_mb < (profile.ram_total_mb * 0.2)
        context_tokens = self.node.memory.context.token_count
        lt_stats = self.node.memory.longterm.stats()

        return {
            "ram_pressure": ram_pressure,
            "context_tokens": context_tokens,
            "longterm_entries": lt_stats["total_entries"],
            "recommendation": (
                "Compress context memory" if context_tokens > 2048
                else "Memory usage normal"
            ),
        }

    def _check_model(self) -> dict:
        engine = self.node.intelligence
        profile = self.node.profile

        if not engine.is_model_loaded:
            return {"status": "no_model", "recommendation": "Load a model with `hail model load`"}

        current = engine._current_model_spec
        best = None
        from hail.intelligence.models import select_best_model
        best = select_best_model(profile)

        better_available = (
            best and current and best.quality_score > current.quality_score
        )
        return {
            "current_model": current.name if current else None,
            "best_available": best.name if best else None,
            "better_available": better_available,
            "recommendation": (
                f"Upgrade to {best.name}" if better_available
                else "Current model is optimal for this hardware"
            ),
        }

    def _generate_recommendations(self) -> list[str]:
        recs = []
        profile = self.node.profile

        # RAM recommendations
        ram_percent_used = (1 - profile.ram_available_mb / max(1, profile.ram_total_mb)) * 100
        if ram_percent_used > 85:
            recs.append("CRITICAL: RAM usage above 85%. Reduce model size or close other applications.")
        elif ram_percent_used > 70:
            recs.append("WARNING: RAM usage above 70%. Consider using 4-bit quantization.")

        # CPU recommendations
        if profile.cpu_percent > 90:
            recs.append("CPU fully loaded. Reduce concurrent tasks or switch to rule-based mode.")

        # GPU recommendations
        if not profile.gpu_available and profile.ram_total_mb > 16384:
            recs.append("No GPU detected but sufficient RAM. A GPU would significantly speed up inference.")

        # Context memory
        if self.node.memory.context.token_count > 3000:
            recs.append("Context memory large. Auto-compressing to free working memory.")

        # Tier-specific
        if profile.tier == ComputeTier.MINIMAL:
            recs.append("Running in minimal mode. Use rule-based commands for best performance.")
        elif profile.tier == ComputeTier.LOW:
            recs.append("Low-end mode. TinyLlama/Phi-2 recommended. Use 4-bit quantization.")

        if not recs:
            recs.append("System running optimally. No changes needed.")

        return recs

    async def _apply_optimizations(self) -> str:
        applied = []
        profile = self.node.profile

        # Compress context if needed
        if self.node.memory.context.token_count > 2048:
            self.node.memory.compress_context()
            applied.append("Compressed context memory")

        # Downgrade model if RAM pressure
        ram_percent = (1 - profile.ram_available_mb / max(1, profile.ram_total_mb)) * 100
        if ram_percent > 85 and self.node.intelligence.is_model_loaded:
            smaller = self.node.intelligence._find_smaller(
                self.node.intelligence._current_model_spec, profile
            )
            if smaller:
                self.node.intelligence.load_model(smaller, force=True)
                applied.append(f"Downgraded model to {smaller.name} to reduce memory pressure")

        return "Applied: " + "; ".join(applied) if applied else "No optimizations needed."

    async def verify(self, goal, results):
        # Optimizer always succeeds — it's advisory
        return True, "Optimization analysis complete."
