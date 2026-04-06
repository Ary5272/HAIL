"""
Multi-Agent Pipeline -- Real agent collaboration that impacts results.

Instead of one agent doing everything, tasks flow through a pipeline:

  Planner  --> breaks task into steps, picks strategy
  Coder    --> writes the code
  Debugger --> runs code, captures errors, applies fixes
  Critic   --> validates output quality, rejects bad results

Each agent passes structured data to the next.
The Critic can REJECT output and send it back to the Coder.
The Debugger works on REAL execution results, not guesses.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Optional, TYPE_CHECKING

from hail.agents.sandbox import Sandbox, ExecResult
from hail.agents.autofix import AutoFixer
from hail.core.live_log import LiveLog, Step

if TYPE_CHECKING:
    from hail.core.node import Node


@dataclass
class PipelineMessage:
    """Structured output passed between pipeline agents."""
    sender: str              # "planner", "coder", "debugger", "critic"
    status: str              # "ok", "needs_fix", "rejected", "approved"
    code: str = ""
    plan: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    feedback: str = ""
    metadata: dict = field(default_factory=dict)


@dataclass
class PipelineResult:
    """Final result of the pipeline."""
    success: bool = False
    code: str = ""
    output: str = ""
    iterations: int = 0
    model_calls: int = 0
    rejections: int = 0
    duration: float = 0.0
    pipeline_log: list[str] = field(default_factory=list)


class AgentPipeline:
    """
    Multi-agent pipeline: Planner -> Coder -> Debugger -> Critic

    Each agent has a specific role. Messages flow between them.
    The Critic can reject and loop back to the Coder.
    """

    def __init__(self, node: "Node"):
        self.node = node
        self._log = LiveLog.get()
        self._autofixer = AutoFixer()
        self._sandbox: Optional[Sandbox] = None

    async def execute(self, task: str, max_rounds: int = 5) -> PipelineResult:
        """Run the full pipeline for a task."""
        start = time.time()
        result = PipelineResult()
        self._sandbox = Sandbox(timeout_seconds=30)

        self._log.build(f"Pipeline: {task[:60]}")

        for round_num in range(1, max_rounds + 1):
            result.iterations = round_num
            self._log.info(f"Round {round_num}/{max_rounds}")

            # 1. PLANNER
            plan_msg = await self._planner(task, result)
            result.pipeline_log.append(f"[Planner] {plan_msg.status}: {len(plan_msg.plan)} steps")

            # 2. CODER
            code_msg = await self._coder(task, plan_msg, result)
            result.pipeline_log.append(f"[Coder] Generated {len(code_msg.code.splitlines())} lines")

            if not code_msg.code.strip():
                result.pipeline_log.append("[Coder] Failed to generate code")
                continue

            # 3. DEBUGGER
            debug_msg = await self._debugger(code_msg, result)
            result.pipeline_log.append(f"[Debugger] {debug_msg.status}: {debug_msg.feedback[:60]}")

            if debug_msg.status == "ok":
                # 4. CRITIC
                critic_msg = await self._critic(task, debug_msg, result)
                result.pipeline_log.append(f"[Critic] {critic_msg.status}: {critic_msg.feedback[:60]}")

                if critic_msg.status == "approved":
                    result.success = True
                    result.code = debug_msg.code
                    result.output = debug_msg.metadata.get("stdout", "")
                    break
                else:
                    result.rejections += 1
                    self._log.warn(f"Critic rejected: {critic_msg.feedback[:80]}")
                    # Feed critic feedback back to coder on next round
                    task = f"{task}\n\nCRITIC FEEDBACK: {critic_msg.feedback}"
            else:
                # Debugger couldn't fix it -- try again
                self._log.warn(f"Debug failed: {debug_msg.feedback[:80]}")

        result.duration = time.time() - start
        self._sandbox.cleanup()

        if result.success:
            self._log.ok(f"Pipeline success! ({result.iterations} rounds, {result.duration:.1f}s)")
        else:
            self._log.error(f"Pipeline failed after {result.iterations} rounds")

        return result

    # ── Pipeline Agents ────────────────────────────────────

    async def _planner(self, task: str, result: PipelineResult) -> PipelineMessage:
        """Planner: Break task into steps and pick a strategy."""
        self._log.plan("Planner thinking...")

        # Check for learned strategies
        strategies = ""
        if hasattr(self.node, '_evolution') and self.node._evolution:
            strategies = self.node.evolution.get_prompt_additions("task_planning")

        # Try skill reuse first
        skills = self.node.memory.skills.search(task, limit=3)
        skill_context = ""
        if skills and skills[0].reliability > 0.6:
            skill = skills[0]
            steps = [s.description for s in skill.steps]
            skill_context = f"\nREUSABLE SKILL FOUND: '{skill.name}' (reliability: {skill.reliability:.0%})\nSteps: {', '.join(steps)}"

        prompt = (
            f"Plan the implementation of this task. Return a numbered list of steps.\n\n"
            f"TASK: {task}\n"
            f"{skill_context}\n"
            f"{strategies}\n\n"
            f"Steps:"
        )
        result.model_calls += 1
        response = self.node.intelligence.generate(prompt, max_new_tokens=400)

        # Parse steps
        steps = []
        for line in response.split("\n"):
            line = line.strip()
            if line and (line[0].isdigit() or line.startswith("-")):
                step = line.lstrip("0123456789.-) ").strip()
                if step:
                    steps.append(step)

        if not steps:
            steps = ["Write the complete code", "Test it", "Verify output"]

        self._log.ok(f"Plan: {len(steps)} steps")
        return PipelineMessage(sender="planner", status="ok", plan=steps)

    async def _coder(self, task: str, plan_msg: PipelineMessage, result: PipelineResult) -> PipelineMessage:
        """Coder: Write the actual code."""
        self._log.write("Coder writing...")

        steps_str = "\n".join(f"  {i+1}. {s}" for i, s in enumerate(plan_msg.plan))

        # Include feedback from previous rounds
        feedback_ctx = ""
        if plan_msg.feedback:
            feedback_ctx = f"\n\nFEEDBACK FROM PREVIOUS ROUND:\n{plan_msg.feedback}"

        prompt = (
            f"Write a complete, working Python script for this task.\n\n"
            f"TASK: {task}\n\n"
            f"PLAN:\n{steps_str}\n"
            f"{feedback_ctx}\n\n"
            f"REQUIREMENTS:\n"
            f"- Complete, self-contained script\n"
            f"- All imports at the top\n"
            f"- Must produce visible output (print results)\n"
            f"- Handle edge cases\n\n"
            f"Return ONLY Python code. No markdown, no explanations."
        )
        result.model_calls += 1
        response = self.node.intelligence.generate(prompt, max_new_tokens=1500)
        code = self._extract_code(response)

        return PipelineMessage(sender="coder", status="ok", code=code, plan=plan_msg.plan)

    async def _debugger(self, code_msg: PipelineMessage, result: PipelineResult) -> PipelineMessage:
        """Debugger: Run code, fix errors through real execution."""
        self._log.run("Debugger testing...")

        code = code_msg.code
        filename = "main.py"
        self._sandbox.write_file(filename, code)

        max_fixes = 4
        for attempt in range(max_fixes):
            exec_result = self._sandbox.execute(filename)

            if exec_result.success:
                self._log.ok(f"Code runs! (attempt {attempt + 1})")
                return PipelineMessage(
                    sender="debugger",
                    status="ok",
                    code=code,
                    feedback=f"Code runs successfully. Output: {exec_result.stdout[:200]}",
                    metadata={"stdout": exec_result.stdout, "exit_code": exec_result.exit_code},
                )

            self._log.error(
                f"{exec_result.exception_type}: {exec_result.exception_msg}",
                f"line {exec_result.exception_line}" if exec_result.exception_line else ""
            )

            # Try autofix first (free, no model call)
            fixed, desc = self._autofixer.try_fix(code, exec_result)
            if fixed:
                self._log.fix(f"Auto-fix: {desc}")
                code = fixed
                self._sandbox.write_file(filename, code)
                continue

            # Model-based fix
            self._log.fix("Debugger applying model fix...")
            prompt = (
                f"Fix this Python code. The error is:\n"
                f"  {exec_result.exception_type}: {exec_result.exception_msg}\n"
                f"  Line: {exec_result.exception_line}\n\n"
                f"Code:\n```python\n{code}\n```\n\n"
                f"Return ONLY the fixed Python code."
            )
            result.model_calls += 1
            response = self.node.intelligence.generate(prompt, max_new_tokens=1500)
            new_code = self._extract_code(response)

            if new_code and new_code != code:
                code = new_code
                self._sandbox.write_file(filename, code)
            else:
                break

        return PipelineMessage(
            sender="debugger",
            status="needs_fix",
            code=code,
            errors=[f"{exec_result.exception_type}: {exec_result.exception_msg}"],
            feedback=f"Could not fix: {exec_result.exception_type}: {exec_result.exception_msg}",
        )

    async def _critic(self, task: str, debug_msg: PipelineMessage, result: PipelineResult) -> PipelineMessage:
        """Critic: Validate output quality. Can reject bad results."""
        self._log.plan("Critic reviewing...")

        stdout = debug_msg.metadata.get("stdout", "")
        code = debug_msg.code

        # Rule-based checks (no model needed)
        issues = []

        # Check 1: Does the code produce any output?
        if not stdout.strip():
            issues.append("Code produces no visible output")

        # Check 2: Is the output suspiciously short?
        if stdout.strip() and len(stdout.strip()) < 5:
            issues.append(f"Output is very short: '{stdout.strip()}'")

        # Check 3: Does the output contain error indicators?
        error_words = ["error", "traceback", "exception", "failed"]
        if any(w in stdout.lower() for w in error_words):
            issues.append("Output contains error-like text")

        # Check 4: Is the code just boilerplate?
        if len(code.splitlines()) < 3:
            issues.append("Code is too short to be meaningful")

        # Check 5: Does it look like it addresses the task?
        task_keywords = set(task.lower().split())
        code_lower = code.lower()
        overlap = sum(1 for k in task_keywords if k in code_lower and len(k) > 3)
        if overlap < 1 and len(task_keywords) > 3:
            issues.append("Code doesn't seem related to the task")

        if issues:
            return PipelineMessage(
                sender="critic",
                status="rejected",
                feedback="; ".join(issues),
                code=debug_msg.code,
            )

        # If model is available, do a deeper quality check
        if self.node._intelligence and self.node.intelligence.is_model_loaded:
            prompt = (
                f"Rate this code on a scale of 1-10 for the task.\n\n"
                f"TASK: {task}\n"
                f"OUTPUT: {stdout[:300]}\n\n"
                f"Reply with just a number 1-10."
            )
            result.model_calls += 1
            response = self.node.intelligence.generate(prompt, max_new_tokens=20)
            try:
                score = int(re.search(r'\d+', response).group())
                if score < 4:
                    return PipelineMessage(
                        sender="critic",
                        status="rejected",
                        feedback=f"Quality score: {score}/10. Output doesn't adequately address the task.",
                    )
            except (ValueError, AttributeError):
                pass

        return PipelineMessage(
            sender="critic",
            status="approved",
            feedback="Code runs correctly and produces relevant output.",
            code=debug_msg.code,
        )

    # ── Helpers ─────────────────────────────────────────────

    def _extract_code(self, text: str) -> str:
        if not text:
            return ""
        text = text.strip()
        patterns = [
            r'```python\s*\n(.*?)```',
            r'```py\s*\n(.*?)```',
            r'```\s*\n(.*?)```',
        ]
        for pat in patterns:
            m = re.search(pat, text, re.DOTALL)
            if m:
                return m.group(1).strip()
        first_line = text.split("\n")[0].strip()
        if any(first_line.startswith(s) for s in ["import ", "from ", "def ", "class ", "#", "print("]):
            return text
        return text
