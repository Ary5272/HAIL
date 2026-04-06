"""
Base Agent — The fundamental unit of autonomous action.

Every agent follows the PEVR loop:
  Plan    → break goal into steps
  Execute → run each step
  Verify  → check if the result is correct
  Refine  → fix issues and retry
"""

from __future__ import annotations

import logging
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from hail.core.node import Node

logger = logging.getLogger(__name__)


class AgentState(Enum):
    IDLE = auto()
    PLANNING = auto()
    EXECUTING = auto()
    VERIFYING = auto()
    REFINING = auto()
    COMPLETE = auto()
    FAILED = auto()


@dataclass
class TaskGoal:
    description: str
    context: dict = field(default_factory=dict)
    constraints: list[str] = field(default_factory=list)
    max_retries: int = 3
    timeout_seconds: float = 300.0


@dataclass
class PlanStep:
    description: str
    action: str         # "generate", "shell", "write_file", "read_file", "think", "delegate"
    params: dict = field(default_factory=dict)
    completed: bool = False
    result: Any = None
    error: Optional[str] = None


@dataclass
class AgentResult:
    success: bool
    output: str
    artifacts: dict = field(default_factory=dict)  # files created, etc.
    steps_taken: int = 0
    time_elapsed: float = 0.0
    errors: list[str] = field(default_factory=list)


class Agent(ABC):
    """Base class for all HAIL agents."""

    agent_type: str = "base"

    def __init__(self, node: "Node"):
        self.node = node
        self.agent_id = uuid.uuid4().hex[:8]
        self.state = AgentState.IDLE
        self._plan: list[PlanStep] = []
        self._action_trace: list[dict] = []
        self._retries = 0

    @abstractmethod
    async def plan(self, goal: TaskGoal) -> list[PlanStep]:
        """Break a goal into executable steps."""
        ...

    @abstractmethod
    async def execute_step(self, step: PlanStep) -> Any:
        """Execute a single plan step."""
        ...

    async def verify(self, goal: TaskGoal, results: list) -> tuple[bool, str]:
        """Verify if the goal was achieved. Returns (success, explanation)."""
        # Default: check if all steps completed without error
        errors = [s.error for s in self._plan if s.error]
        if errors:
            return False, f"Steps failed: {'; '.join(errors)}"
        return True, "All steps completed successfully."

    async def refine(self, goal: TaskGoal, verification_msg: str) -> list[PlanStep]:
        """Generate fix steps based on verification failure."""
        # Default: generate a fix plan using the intelligence engine
        prompt = (
            f"The following task failed verification:\n"
            f"Goal: {goal.description}\n"
            f"Issue: {verification_msg}\n"
            f"Steps taken: {[s.description for s in self._plan]}\n"
            f"Generate a fix plan as a numbered list."
        )
        response = self.node.intelligence.generate(prompt, max_new_tokens=256)
        # Parse simple numbered list
        steps = []
        for line in response.split("\n"):
            line = line.strip()
            if line and line[0].isdigit():
                desc = line.lstrip("0123456789. )")
                if desc:
                    steps.append(PlanStep(description=desc, action="think", params={"text": desc}))
        return steps or [PlanStep(description="Retry the original plan", action="think")]

    async def run(self, goal: TaskGoal) -> AgentResult:
        """Full PEVR loop."""
        start = time.time()
        self._retries = 0

        try:
            # PLAN
            self.state = AgentState.PLANNING
            self._plan = await self.plan(goal)
            logger.info(f"[{self.agent_type}:{self.agent_id}] Plan: {len(self._plan)} steps")

            while self._retries <= goal.max_retries:
                # EXECUTE
                self.state = AgentState.EXECUTING
                results = []
                for step in self._plan:
                    if step.completed:
                        continue
                    try:
                        result = await self.execute_step(step)
                        step.result = result
                        step.completed = True
                        results.append(result)
                        self._action_trace.append({
                            "action": step.action,
                            "params": step.params,
                            "description": step.description,
                            "result": str(result)[:200],
                        })
                    except Exception as e:
                        step.error = str(e)
                        logger.warning(f"Step failed: {step.description} — {e}")

                # VERIFY
                self.state = AgentState.VERIFYING
                success, msg = await self.verify(goal, results)

                if success:
                    self.state = AgentState.COMPLETE
                    # Learn from success — record as skill
                    if self._action_trace:
                        skill_name = f"auto_{self.agent_type}_{self.agent_id}"
                        self.node.memory.skills.create_from_trace(
                            name=skill_name,
                            description=goal.description[:100],
                            action_trace=self._action_trace,
                        )
                    return AgentResult(
                        success=True,
                        output=self._compile_output(results),
                        artifacts=self._collect_artifacts(),
                        steps_taken=len([s for s in self._plan if s.completed]),
                        time_elapsed=time.time() - start,
                    )

                # REFINE
                self.state = AgentState.REFINING
                self._retries += 1
                logger.info(f"Verification failed, refining (attempt {self._retries}): {msg}")
                fix_steps = await self.refine(goal, msg)
                self._plan.extend(fix_steps)

            # Exhausted retries
            self.state = AgentState.FAILED
            return AgentResult(
                success=False,
                output=f"Failed after {self._retries} retries. Last issue: {msg}",
                steps_taken=len([s for s in self._plan if s.completed]),
                time_elapsed=time.time() - start,
                errors=[s.error for s in self._plan if s.error],
            )

        except Exception as e:
            self.state = AgentState.FAILED
            return AgentResult(
                success=False,
                output=f"Agent error: {e}",
                time_elapsed=time.time() - start,
                errors=[str(e)],
            )

    def _compile_output(self, results: list) -> str:
        parts = []
        for i, step in enumerate(self._plan):
            status = "OK" if step.completed else "SKIP"
            if step.error:
                status = "ERR"
            parts.append(f"  [{status}] {step.description}")
            if step.result:
                result_str = str(step.result)
                if len(result_str) > 200:
                    result_str = result_str[:200] + "..."
                parts.append(f"       → {result_str}")
        return "\n".join(parts)

    def _collect_artifacts(self) -> dict:
        artifacts = {}
        for step in self._plan:
            if step.action == "write_file" and step.completed:
                path = step.params.get("path", "")
                if path:
                    artifacts[path] = step.result
        return artifacts
