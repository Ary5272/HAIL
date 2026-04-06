"""
Agent Pool -- Manages and coordinates multiple agents.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from hail.agents.base import Agent, TaskGoal, AgentResult
from hail.agents.coder import CoderAgent
from hail.agents.optimizer import OptimizerAgent
from hail.agents.learner import LearnerAgent
from hail.agents.project_builder import ProjectBuilder
from hail.agents.debate import DebateSystem

if TYPE_CHECKING:
    from hail.core.node import Node

logger = logging.getLogger(__name__)

AGENT_REGISTRY: dict[str, type[Agent]] = {
    "coder": CoderAgent,
    "optimizer": OptimizerAgent,
    "learner": LearnerAgent,
    "builder": ProjectBuilder,
}


class AgentPool:
    """
    Creates and coordinates agents.
    Routes goals to the appropriate agent type.
    """

    def __init__(self, node: "Node"):
        self.node = node
        self.debate = DebateSystem(node)
        self._active_agents: dict[str, Agent] = {}

    def create(self, agent_type: str) -> Agent:
        cls = AGENT_REGISTRY.get(agent_type)
        if cls is None:
            raise ValueError(f"Unknown agent type: {agent_type}. Available: {list(AGENT_REGISTRY.keys())}")
        agent = cls(self.node)
        self._active_agents[agent.agent_id] = agent
        return agent

    async def execute_goal(self, goal: TaskGoal) -> str:
        """Route a goal to the best agent and execute it."""
        import time as _time
        start = _time.time()

        # Check for reusable skills first (ultra low-end: skills > AI)
        reusable = self.node.memory.skills.find_reusable(goal.description)
        if reusable:
            logger.info(f"Found reusable skill: {reusable.name} (reliability: {reusable.reliability:.0%})")

        agent_type = self._classify_goal(goal)
        logger.info(f"Routing goal to {agent_type} agent: {goal.description[:80]}")

        # Apply learned strategies to the goal context
        if self.node._evolution:
            strategy_text = self.node.evolution.get_prompt_additions("code_generation")
            if strategy_text:
                goal.context["strategies"] = strategy_text

        agent = self.create(agent_type)
        result = await agent.run(goal)
        duration = _time.time() - start

        # Store in memory
        self.node.memory.store(
            f"Task: {goal.description}\nResult: {result.output[:500]}",
            category="task_result",
            metadata={"agent": agent_type, "success": result.success},
        )

        # Record in task history
        from hail.core.history import TaskRecord
        import uuid
        self.node.history.record(TaskRecord(
            task_id=uuid.uuid4().hex[:12],
            command=agent_type,
            description=goal.description,
            duration=round(duration, 2),
            success=result.success,
            output=result.output[:1000],
            model_calls=getattr(result, 'steps_taken', 0),
            iterations=result.steps_taken,
            errors=result.errors,
            files_created=list(result.artifacts.keys()) if result.artifacts else [],
        ))

        # Record performance for self-monitoring
        if self.node._evolution:
            self.node.evolution.log_performance(
                task_type=agent_type,
                duration=duration,
                success=result.success,
                iterations=result.steps_taken,
            )

        # Clean up
        self._active_agents.pop(agent.agent_id, None)

        if result.success:
            return result.output
        return f"Task failed: {result.output}"

    def _classify_goal(self, goal: TaskGoal) -> str:
        """Determine which agent should handle this goal."""
        desc = goal.description.lower()

        # Builder keywords -- multi-file projects, apps, tools
        build_keywords = [
            "build a", "create a project", "make a", "build me",
            "web app", "api", "server", "cli tool", "application",
            "scraper", "crawler", "dashboard", "game",
            "full project", "scaffold", "starter",
        ]
        code_keywords = [
            "code", "write", "program", "script", "function", "class",
            "debug", "fix bug", "implement", "refactor", "compile",
            "python", "javascript", "rust", "create a",
        ]
        opt_keywords = [
            "optimize", "performance", "speed", "memory", "resource",
            "slow", "fast", "efficient", "tune", "benchmark",
        ]
        learn_keywords = [
            "learn", "improve", "pattern", "analyze usage", "skill",
            "self-improve", "optimize prompts",
        ]

        build_score = sum(1 for k in build_keywords if k in desc)
        code_score = sum(1 for k in code_keywords if k in desc)
        opt_score = sum(1 for k in opt_keywords if k in desc)
        learn_score = sum(1 for k in learn_keywords if k in desc)

        # Builder wins for project-level tasks
        if build_score > 0 and build_score >= code_score:
            return "builder"
        if code_score >= opt_score and code_score >= learn_score:
            return "coder"
        if opt_score >= learn_score:
            return "optimizer"
        return "learner"

    def list_agents(self) -> list[dict]:
        return [
            {"id": a.agent_id, "type": a.agent_type, "state": a.state.name}
            for a in self._active_agents.values()
        ]
