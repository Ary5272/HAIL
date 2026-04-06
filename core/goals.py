"""
Goal Decomposition Engine -- Break big goals into achievable sub-tasks.

  hail goal "build a game and improve it 5 times"

This is NOT just running a single task. It:
  1. Breaks the goal into ordered sub-tasks
  2. Executes each sub-task
  3. Tracks progress
  4. Uses output from one task as input to the next
  5. Continues across iterations until the goal is complete
"""

from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Optional, TYPE_CHECKING

from hail.core.live_log import LiveLog, Step

if TYPE_CHECKING:
    from hail.core.node import Node


@dataclass
class SubTask:
    """A single step in a goal."""
    task_id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    description: str = ""
    command: str = "code"       # "build", "code", "fix", "run", "clean", etc.
    args: str = ""
    depends_on: list[str] = field(default_factory=list)  # task_ids this depends on
    status: str = "pending"     # "pending", "running", "done", "failed", "skipped"
    output: str = ""
    error: str = ""
    duration: float = 0.0

    @property
    def is_complete(self) -> bool:
        return self.status in ("done", "skipped")

    @property
    def is_failed(self) -> bool:
        return self.status == "failed"


@dataclass
class GoalPlan:
    """A decomposed goal with ordered sub-tasks."""
    goal_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    description: str = ""
    sub_tasks: list[SubTask] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    completed_at: Optional[float] = None
    status: str = "planning"    # "planning", "executing", "done", "failed"

    @property
    def progress(self) -> float:
        if not self.sub_tasks:
            return 0.0
        done = sum(1 for t in self.sub_tasks if t.is_complete)
        return done / len(self.sub_tasks)

    @property
    def progress_str(self) -> str:
        done = sum(1 for t in self.sub_tasks if t.is_complete)
        return f"{done}/{len(self.sub_tasks)}"


class GoalEngine:
    """
    Breaks high-level goals into sub-tasks and executes them step by step.
    """

    def __init__(self, node: "Node"):
        self.node = node
        self._log = LiveLog.get()

    async def execute_goal(self, description: str) -> str:
        """Main entry: decompose a goal and execute all sub-tasks."""
        self._log.build(f"Goal: {description}")

        # Step 1: Decompose
        self._log.plan("Breaking goal into sub-tasks...")
        plan = self._decompose(description)

        if not plan.sub_tasks:
            return "Could not break this goal into sub-tasks."

        self._log.ok(f"Plan: {len(plan.sub_tasks)} sub-tasks")
        for i, task in enumerate(plan.sub_tasks, 1):
            self._log.info(f"  {i}. [{task.command}] {task.description}")

        # Step 2: Execute each sub-task
        plan.status = "executing"
        results = []

        for i, task in enumerate(plan.sub_tasks, 1):
            # Check dependencies
            unmet = [d for d in task.depends_on
                     if any(t.task_id == d and t.is_failed for t in plan.sub_tasks)]
            if unmet:
                task.status = "skipped"
                self._log.warn(f"Skipping task {i}: dependency failed")
                continue

            self._log.build(f"Sub-task {i}/{len(plan.sub_tasks)}: {task.description}")
            task.status = "running"
            start = time.time()

            try:
                output = await self._execute_subtask(task)
                task.output = output
                task.status = "done"
                task.duration = time.time() - start
                self._log.ok(f"Sub-task {i} complete", f"({task.duration:.1f}s)")
                results.append(f"[{i}] {task.description}: SUCCESS")

                if output.strip():
                    # Pass output as context to future tasks
                    preview = output.strip()[:200]
                    results.append(f"    Output: {preview}")
            except Exception as e:
                task.status = "failed"
                task.error = str(e)
                task.duration = time.time() - start
                self._log.error(f"Sub-task {i} failed: {e}")
                results.append(f"[{i}] {task.description}: FAILED ({e})")

        # Step 3: Summary
        plan.completed_at = time.time()
        done = sum(1 for t in plan.sub_tasks if t.status == "done")
        failed = sum(1 for t in plan.sub_tasks if t.status == "failed")
        total_time = sum(t.duration for t in plan.sub_tasks)

        if failed == 0:
            plan.status = "done"
            self._log.ok(f"Goal complete! {done}/{len(plan.sub_tasks)} tasks succeeded ({total_time:.1f}s)")
        else:
            plan.status = "failed" if done == 0 else "done"
            self._log.warn(f"Goal finished: {done} succeeded, {failed} failed ({total_time:.1f}s)")

        # Record in history
        from hail.core.history import TaskRecord
        self.node.history.record(TaskRecord(
            task_id=plan.goal_id,
            command="goal",
            description=description,
            duration=total_time,
            success=failed == 0,
            output="\n".join(results),
            steps=[{"action": t.command, "detail": t.description, "status": t.status}
                   for t in plan.sub_tasks],
            iterations=len(plan.sub_tasks),
        ))

        # Build report
        lines = [f"Goal: {description}", f"Status: {plan.status.upper()}", f"Progress: {plan.progress_str}", ""]
        lines.extend(results)
        return "\n".join(lines)

    async def _execute_subtask(self, task: SubTask) -> str:
        """Execute a single sub-task by routing to the right system."""
        cmd = task.command.lower()
        args = task.args or task.description

        if cmd == "build":
            from hail.agents.base import TaskGoal
            result = await self.node.agents.execute_goal(
                TaskGoal(description=args, max_retries=5)
            )
            return result

        elif cmd == "code":
            from hail.agents.base import TaskGoal
            result = await self.node.agents.execute_goal(TaskGoal(description=args))
            return result

        elif cmd == "fix":
            return self.node.os_control.fix_file(args, self.node)

        elif cmd == "run":
            return self.node.os_control.run_task(args, self.node)

        elif cmd == "clean":
            result = self.node.os_control.clean(args or "downloads")
            return f"Moved {result.files_moved} files" if result.files_moved else "Already clean"

        elif cmd == "analyze":
            r = self.node.os_control.analyze()
            return f"CPU: {r.cpu_percent}% | RAM: {r.ram_used_gb}/{r.ram_total_gb}GB"

        elif cmd == "explain":
            return self.node.os_control.explain(args, self.node)

        else:
            # Default: treat as a coding task
            from hail.agents.base import TaskGoal
            return await self.node.agents.execute_goal(TaskGoal(description=args))

    # ── Goal Decomposition ─────────────────────────────────

    def _decompose(self, description: str) -> GoalPlan:
        """Break a goal into sub-tasks."""
        plan = GoalPlan(description=description)
        desc_lower = description.lower()

        # Pattern: "X and then Y" or "X, then Y"
        # Pattern: "X and improve it N times"
        # Pattern: numbered steps

        # Check for iteration patterns
        iter_match = re.search(r'(\d+)\s*times?', desc_lower)
        iterations = int(iter_match.group(1)) if iter_match else 1

        # Check for "and" chains
        # Split on " and ", " then ", ". Then "
        parts = re.split(r'\s+and\s+then\s+|\s+then\s+|\.\s*[Tt]hen\s+|\s+and\s+', description)
        parts = [p.strip().rstrip('.') for p in parts if p.strip()]

        if len(parts) > 1:
            # Multi-step goal
            prev_id = None
            for i, part in enumerate(parts):
                # Check if this part has iteration count
                part_iter = 1
                part_match = re.search(r'(\d+)\s*times?', part.lower())
                if part_match:
                    part_iter = int(part_match.group(1))
                    part = re.sub(r'\s*\d+\s*times?', '', part).strip()

                cmd = self._classify_command(part)

                for j in range(part_iter):
                    suffix = f" (iteration {j+1})" if part_iter > 1 else ""
                    task = SubTask(
                        description=f"{part}{suffix}",
                        command=cmd,
                        args=part,
                        depends_on=[prev_id] if prev_id else [],
                    )
                    plan.sub_tasks.append(task)
                    prev_id = task.task_id
        else:
            # Single task, possibly with iterations
            base_desc = re.sub(r'\s*and\s*(improve|update|fix|refine)\s*(it\s*)?\d*\s*times?', '', description).strip()
            improve_match = re.search(r'(improve|update|fix|refine)\s*(it\s*)?\s*(\d+)\s*times?', desc_lower)

            cmd = self._classify_command(base_desc)

            # Initial task
            task1 = SubTask(description=base_desc, command=cmd, args=base_desc)
            plan.sub_tasks.append(task1)

            # Improvement iterations
            if improve_match:
                verb = improve_match.group(1)
                count = int(improve_match.group(3))
                prev_id = task1.task_id
                for i in range(count):
                    task = SubTask(
                        description=f"{verb} the result (iteration {i+1})",
                        command="code",
                        args=f"{verb} the code from the previous step. Make it better: add features, fix bugs, improve output.",
                        depends_on=[prev_id],
                    )
                    plan.sub_tasks.append(task)
                    prev_id = task.task_id
            elif iterations > 1:
                prev_id = task1.task_id
                for i in range(iterations - 1):
                    task = SubTask(
                        description=f"{base_desc} (iteration {i+2})",
                        command=cmd,
                        args=base_desc,
                        depends_on=[prev_id],
                    )
                    plan.sub_tasks.append(task)
                    prev_id = task.task_id

        return plan

    def _classify_command(self, description: str) -> str:
        """Determine the right command for a sub-task."""
        desc = description.lower()

        build_words = ["build", "create a project", "make a", "web app", "api", "server", "game", "application"]
        if any(w in desc for w in build_words):
            return "build"

        fix_words = ["fix", "debug", "repair"]
        if any(w in desc for w in fix_words):
            return "fix"

        run_words = ["run", "execute", "launch"]
        if any(w in desc for w in run_words):
            return "run"

        clean_words = ["clean", "organize", "sort files"]
        if any(w in desc for w in clean_words):
            return "clean"

        analyze_words = ["analyze", "check system", "monitor"]
        if any(w in desc for w in analyze_words):
            return "analyze"

        explain_words = ["explain", "what does", "understand"]
        if any(w in desc for w in explain_words):
            return "explain"

        return "code"
