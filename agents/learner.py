"""
Learning Agent — Continuous Self-Improvement

Tracks patterns in user interactions and system behavior to:
  - Improve prompt templates
  - Discover new skills from successful task completions
  - Optimize execution strategies
  - Build user preference models
"""

from __future__ import annotations

import json
import time
from typing import Any, TYPE_CHECKING

from hail.agents.base import Agent, TaskGoal, PlanStep

if TYPE_CHECKING:
    from hail.core.node import Node


class LearnerAgent(Agent):
    agent_type = "learner"

    async def plan(self, goal: TaskGoal) -> list[PlanStep]:
        steps = [
            PlanStep(
                description="Review recent interaction history",
                action="review_history",
            ),
            PlanStep(
                description="Identify patterns and insights",
                action="find_patterns",
            ),
            PlanStep(
                description="Update skill library",
                action="update_skills",
            ),
            PlanStep(
                description="Optimize strategies",
                action="optimize",
            ),
        ]
        return steps

    async def execute_step(self, step: PlanStep) -> Any:
        if step.action == "review_history":
            return self._review_history()
        elif step.action == "find_patterns":
            return self._find_patterns()
        elif step.action == "update_skills":
            return self._update_skills()
        elif step.action == "optimize":
            return self._optimize_strategies()
        return None

    def _review_history(self) -> dict:
        """Review recent context and long-term memory for patterns."""
        recent = self.node.memory.context.recent(20)
        lt_stats = self.node.memory.longterm.stats()
        skills = self.node.memory.skills.list_all()

        return {
            "recent_entries": len(recent),
            "longterm_stats": lt_stats,
            "total_skills": len(skills),
            "top_skills": [
                {"name": s.name, "reliability": s.reliability, "uses": s.success_count + s.fail_count}
                for s in skills[:5]
            ],
        }

    def _find_patterns(self) -> list[dict]:
        """Identify common patterns in task execution."""
        patterns = []
        skills = self.node.memory.skills.list_all()

        # Find frequently used skills
        frequent = [s for s in skills if (s.success_count + s.fail_count) >= 3]
        for s in frequent:
            if s.reliability < 0.5:
                patterns.append({
                    "type": "unreliable_skill",
                    "skill": s.name,
                    "reliability": s.reliability,
                    "suggestion": "Refine or retrain this skill",
                })
            elif s.reliability > 0.9:
                patterns.append({
                    "type": "reliable_skill",
                    "skill": s.name,
                    "reliability": s.reliability,
                    "suggestion": "Promote this skill for similar tasks",
                })

        # Find common categories in memory
        lt_stats = self.node.memory.longterm.stats()
        for cat, count in lt_stats.get("categories", {}).items():
            if count > 50:
                patterns.append({
                    "type": "frequent_category",
                    "category": cat,
                    "count": count,
                    "suggestion": f"Consider creating specialized handling for '{cat}' tasks",
                })

        return patterns

    def _update_skills(self) -> str:
        """Prune unreliable skills and refine promising ones."""
        skills = self.node.memory.skills.list_all()
        pruned = 0
        refined = 0

        for skill in skills:
            total = skill.success_count + skill.fail_count
            if total >= 5 and skill.reliability < 0.3:
                self.node.memory.skills.delete(skill.name)
                pruned += 1
            elif total >= 3 and skill.reliability > 0.8:
                # Mark as mature
                skill.tags = list(set(skill.tags + ["mature", "reliable"]))
                skill.version += 1
                self.node.memory.skills.save(skill)
                refined += 1

        return f"Skills updated: {pruned} pruned, {refined} promoted to reliable."

    def _optimize_strategies(self) -> dict:
        """Analyze and optimize execution strategies."""
        profile = self.node.profile
        optimizations = {}

        # Check if we should adjust generation parameters
        skills = self.node.memory.skills.list_all()
        if skills:
            avg_reliability = sum(s.reliability for s in skills) / len(skills)
            if avg_reliability < 0.6:
                optimizations["suggestion"] = "Consider using larger model or more retries"
            elif avg_reliability > 0.9:
                optimizations["suggestion"] = "System performing well, consider reducing retries to save time"

        # Memory optimization
        context_tokens = self.node.memory.context.token_count
        if context_tokens > 3000:
            optimizations["memory"] = "Context getting large, will compress"
            self.node.memory.compress_context()

        return optimizations

    async def verify(self, goal, results):
        return True, "Learning cycle complete."
