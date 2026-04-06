"""
Autonomous Coding Agent — Production-Grade Iterative Execution

This is not a single-pass code generator. It is a true execution loop:

  1. Generate code from task description
  2. Write to file in sandbox
  3. Execute in subprocess
  4. Capture stdout/stderr/exit code
  5. If error: attempt rule-based auto-fix (zero model cost)
  6. If auto-fix fails: feed error + code + context to model for targeted fix
  7. Repeat until success or max iterations

Key design decisions:
  - File-based: code lives in files, not memory. Edits are surgical.
  - Version history: every file modification is tracked. Can rollback.
  - Auto-fix first: ~40% of errors are mechanical. Don't waste model calls.
  - Error context: the model sees the exact error, the exact line, the exact code.
  - Persistent state: iteration count, error history, and fix attempts are tracked.
  - Success criteria: configurable (exit code, output match, test pass).
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, TYPE_CHECKING

from hail.agents.base import Agent, TaskGoal, PlanStep, AgentResult, AgentState
from hail.agents.sandbox import Sandbox, ExecResult, FileVersion
from hail.agents.autofix import AutoFixer

if TYPE_CHECKING:
    from hail.core.node import Node

logger = logging.getLogger(__name__)


# ── Execution State ─────────────────────────────────────────

@dataclass
class Iteration:
    """Record of a single generate→execute→fix cycle."""
    number: int
    code_version: int
    exec_result: Optional[ExecResult] = None
    fix_method: Optional[str] = None     # "autofix:name" or "model" or None
    fix_description: str = ""
    model_calls: int = 0
    timestamp: float = field(default_factory=time.time)


@dataclass
class CodingSession:
    """
    Persistent state for an entire coding task.
    Survives across iterations and tracks everything.
    """
    task: str
    filename: str = "main.py"
    language: str = "python"
    max_iterations: int = 8
    expected_output: Optional[str] = None    # if set, output must contain this
    test_file: Optional[str] = None          # if set, this file must also pass

    # State
    iterations: list[Iteration] = field(default_factory=list)
    current_code: str = ""
    total_model_calls: int = 0
    succeeded: bool = False
    final_output: str = ""

    # Error tracking
    error_history: list[str] = field(default_factory=list)
    unique_errors: set = field(default_factory=set)
    consecutive_same_error: int = 0
    last_error_type: str = ""

    @property
    def iteration_count(self) -> int:
        return len(self.iterations)

    @property
    def is_stuck(self) -> bool:
        """Detect if we're looping on the same error."""
        return self.consecutive_same_error >= 3

    def record_error(self, error_type: str):
        self.error_history.append(error_type)
        if error_type == self.last_error_type:
            self.consecutive_same_error += 1
        else:
            self.consecutive_same_error = 1
            self.last_error_type = error_type
        self.unique_errors.add(error_type)


# ── Prompt Templates ────────────────────────────────────────

GENERATE_PROMPT = """Write a complete, working Python script for this task.

TASK: {task}

REQUIREMENTS:
- The script must be self-contained (all imports at the top)
- It must produce visible output (print results)
- Handle edge cases
- No placeholders or TODOs — every function must be fully implemented
{context}

Return ONLY the Python code. No explanations, no markdown fences."""


TARGETED_FIX_PROMPT = """Fix this Python code. There is a specific error on a specific line.

ORIGINAL CODE:
```python
{code}
```

ERROR:
  Type: {error_type}
  Message: {error_msg}
  Line: {error_line}

FULL TRACEBACK:
{stderr}

PREVIOUS FIXES ATTEMPTED: {previous_fixes}

INSTRUCTIONS:
- Fix ONLY the error. Do not rewrite unrelated code.
- If the error is on line {error_line}, focus your fix there.
- If the fix requires adding an import, add it at the top.
- Return the COMPLETE fixed code (not just the changed part).
- Return ONLY the Python code. No explanations."""


REWRITE_PROMPT = """The previous code for this task has failed repeatedly with different errors.
A fresh approach is needed.

TASK: {task}

ERRORS ENCOUNTERED IN PREVIOUS ATTEMPTS:
{error_summary}

WHAT WENT WRONG:
{diagnosis}

Write a completely new, simpler implementation.
- Avoid the patterns that caused errors above
- Keep it simple and robust
- All imports at the top
- Produce visible output

Return ONLY the Python code. No explanations."""


PATCH_PROMPT = """Modify this Python code to fix the issue. Return the COMPLETE modified file.

CODE:
```python
{code}
```

ISSUE: The code runs without errors but the output is wrong.
ACTUAL OUTPUT: {actual_output}
EXPECTED: {expected}

Fix the logic so the output matches what's expected.
Return ONLY the corrected Python code."""


# ── The Agent ───────────────────────────────────────────────

class CoderAgent(Agent):
    """
    Autonomous coding agent with iterative execution loop.

    This overrides the base PEVR loop with a specialized
    generate→execute→fix cycle that is tighter and more
    efficient for coding tasks.
    """

    agent_type = "coder"

    def __init__(self, node: "Node"):
        super().__init__(node)
        self._sandbox: Optional[Sandbox] = None
        self._autofixer = AutoFixer()
        self._session: Optional[CodingSession] = None

    # ── Override the base PEVR loop entirely ────────────────

    async def plan(self, goal: TaskGoal) -> list[PlanStep]:
        # Not used — we override run() directly
        return []

    async def execute_step(self, step: PlanStep) -> Any:
        # Not used — we override run() directly
        return None

    async def run(self, goal: TaskGoal) -> AgentResult:
        """
        Main entry point. Runs the full iterative coding loop.
        """
        start_time = time.time()

        # Parse goal into session config
        session = self._parse_goal(goal)
        self._session = session

        # Create sandbox
        sandbox_dir = str(self.node.config.home_path / "sandbox" / self.agent_id)
        self._sandbox = Sandbox(
            base_dir=sandbox_dir,
            timeout_seconds=self.node.config.safety.max_exec_time_seconds,
        )

        logger.info(
            f"[coder:{self.agent_id}] Starting: \"{session.task[:60]}\" "
            f"(max {session.max_iterations} iterations)"
        )

        try:
            result = await self._execute_loop(session)
        finally:
            # Don't cleanup sandbox — keep files for inspection
            pass

        elapsed = time.time() - start_time

        # Record as skill if successful
        if result.success:
            self._record_skill(session)

        # Store in memory
        self.node.memory.store(
            f"Coding task: {session.task}\n"
            f"Result: {'SUCCESS' if result.success else 'FAILED'}\n"
            f"Iterations: {session.iteration_count}\n"
            f"Model calls: {session.total_model_calls}",
            category="coding_task",
            metadata={"success": result.success, "iterations": session.iteration_count},
        )

        result.time_elapsed = round(elapsed, 2)
        return result

    async def _execute_loop(self, session: CodingSession) -> AgentResult:
        """
        The core loop. This is where the magic happens.

        Phase 1: Generate initial code
        Phase 2: Execute → Fix loop
        Phase 3: Output validation (if expected output specified)
        """
        self.state = AgentState.EXECUTING

        # ── Phase 1: Initial generation ─────────────────────

        code = await self._generate_initial(session)
        if not code or not code.strip():
            return AgentResult(
                success=False,
                output="Failed to generate initial code.",
                errors=["Empty code generation"],
            )

        version = self._sandbox.write_file(session.filename, code)
        session.current_code = code
        logger.info(f"[coder:{self.agent_id}] Generated v{version.version} ({len(code)} chars)")

        # ── Phase 2: Execute → Fix loop ─────────────────────

        for i in range(session.max_iterations):
            iteration = Iteration(number=i + 1, code_version=version.version)

            # Execute
            exec_result = self._sandbox.execute(session.filename)
            iteration.exec_result = exec_result

            logger.info(
                f"[coder:{self.agent_id}] Iteration {i+1}: "
                f"exit={exec_result.exit_code} "
                f"{'OK' if exec_result.success else exec_result.exception_type or 'FAIL'}"
            )

            if exec_result.success:
                # ── Phase 3: Output validation ──────────────
                if session.expected_output:
                    if session.expected_output in exec_result.stdout:
                        session.succeeded = True
                        session.final_output = exec_result.stdout
                    else:
                        # Output doesn't match — fix logic
                        logger.info(f"[coder:{self.agent_id}] Output mismatch, fixing logic")
                        code = await self._fix_output_mismatch(
                            session, exec_result.stdout, session.expected_output
                        )
                        if code:
                            version = self._sandbox.write_file(session.filename, code)
                            session.current_code = code
                            iteration.fix_method = "model:output_fix"
                            session.iterations.append(iteration)
                            continue
                        else:
                            session.iterations.append(iteration)
                            break
                else:
                    session.succeeded = True
                    session.final_output = exec_result.stdout

                session.iterations.append(iteration)

                # Run test file if specified
                if session.succeeded and session.test_file:
                    test_result = self._sandbox.execute(session.test_file)
                    if not test_result.success:
                        session.succeeded = False
                        logger.info(f"[coder:{self.agent_id}] Tests failed, continuing fixes")
                        session.record_error(f"test:{test_result.exception_type}")
                        # Feed test errors back
                        code = await self._fix_from_error(session, test_result)
                        if code:
                            version = self._sandbox.write_file(session.filename, code)
                            session.current_code = code
                            continue

                if session.succeeded:
                    break

            else:
                # ── Execution failed — enter fix cycle ──────
                error_key = f"{exec_result.exception_type}:{exec_result.exception_msg or ''}"[:80]
                session.record_error(error_key)

                # Check if we're stuck
                if session.is_stuck:
                    logger.warning(f"[coder:{self.agent_id}] Stuck on same error 3x, attempting rewrite")
                    code = await self._full_rewrite(session)
                    if code:
                        version = self._sandbox.write_file(session.filename, code)
                        session.current_code = code
                        session.consecutive_same_error = 0
                        iteration.fix_method = "model:rewrite"
                        session.iterations.append(iteration)
                        continue
                    else:
                        session.iterations.append(iteration)
                        break

                # Try auto-fix first (zero model cost)
                fixed_code, fix_desc = self._autofixer.try_fix(session.current_code, exec_result)
                if fixed_code:
                    logger.info(f"[coder:{self.agent_id}] Auto-fixed: {fix_desc}")
                    version = self._sandbox.write_file(session.filename, fixed_code)
                    session.current_code = fixed_code
                    iteration.fix_method = fix_desc
                    iteration.model_calls = 0
                    session.iterations.append(iteration)
                    continue

                # Auto-fix didn't work — use model for targeted fix
                code = await self._fix_from_error(session, exec_result)
                if code and code != session.current_code:
                    version = self._sandbox.write_file(session.filename, code)
                    session.current_code = code
                    iteration.fix_method = "model:targeted"
                    iteration.model_calls = 1
                    session.total_model_calls += 1
                else:
                    # Model couldn't fix it either — try rewrite on next iteration
                    iteration.fix_method = "none"

                session.iterations.append(iteration)

        # ── Build result ────────────────────────────────────

        return self._build_result(session)

    # ── Code Generation ─────────────────────────────────────

    async def _generate_initial(self, session: CodingSession) -> str:
        """Generate the first version of the code."""
        # Check skill memory for similar past tasks
        context_parts = []
        skills = self.node.memory.skills.search(session.task, limit=2)
        if skills and skills[0].reliability > 0.7:
            context_parts.append(f"Similar successful task: {skills[0].description}")

        # Check long-term memory
        memories = self.node.memory.recall(session.task, limit=2)
        for mem in memories:
            if mem.get("category") == "coding_task" and "SUCCESS" in mem.get("text", ""):
                context_parts.append(f"Previously solved: {mem['text'][:100]}")

        context = "\n".join(f"- {c}" for c in context_parts) if context_parts else ""
        if context:
            context = f"\nCONTEXT FROM PREVIOUS WORK:\n{context}"

        prompt = GENERATE_PROMPT.format(task=session.task, context=context)
        session.total_model_calls += 1

        response = self.node.intelligence.generate(prompt, max_new_tokens=1500)
        return self._extract_code(response)

    async def _fix_from_error(self, session: CodingSession, exec_result: ExecResult) -> Optional[str]:
        """Use the model to fix a specific error."""
        code = session.current_code

        # Build the line context
        error_line_str = str(exec_result.exception_line) if exec_result.exception_line else "unknown"

        # Build previous fixes list so model doesn't repeat them
        prev_fixes = []
        for it in session.iterations[-3:]:  # last 3 iterations
            if it.fix_method:
                prev_fixes.append(it.fix_method)
        prev_fixes_str = ", ".join(prev_fixes) if prev_fixes else "none"

        prompt = TARGETED_FIX_PROMPT.format(
            code=code,
            error_type=exec_result.exception_type or "Unknown",
            error_msg=exec_result.exception_msg or exec_result.stderr[:200],
            error_line=error_line_str,
            stderr=exec_result.stderr[:500],
            previous_fixes=prev_fixes_str,
        )

        session.total_model_calls += 1
        response = self.node.intelligence.generate(prompt, max_new_tokens=1500)
        fixed = self._extract_code(response)

        if not fixed or not fixed.strip():
            return None

        # Sanity check: the fix shouldn't be drastically shorter (model might have truncated)
        if len(fixed) < len(code) * 0.3 and len(code) > 100:
            logger.warning(f"[coder:{self.agent_id}] Fix is suspiciously shorter, keeping original")
            return None

        return fixed

    async def _fix_output_mismatch(
        self, session: CodingSession, actual: str, expected: str
    ) -> Optional[str]:
        """Fix code that runs but produces wrong output."""
        prompt = PATCH_PROMPT.format(
            code=session.current_code,
            actual_output=actual[:300],
            expected=expected[:300],
        )
        session.total_model_calls += 1
        response = self.node.intelligence.generate(prompt, max_new_tokens=1500)
        return self._extract_code(response) or None

    async def _full_rewrite(self, session: CodingSession) -> Optional[str]:
        """When stuck, generate completely new code from scratch."""
        # Summarize what went wrong
        error_summary = "\n".join(
            f"  - {e}" for e in list(session.unique_errors)[:5]
        )
        diagnosis = ""
        if session.last_error_type:
            diagnosis = f"The code keeps failing with: {session.last_error_type}"

        prompt = REWRITE_PROMPT.format(
            task=session.task,
            error_summary=error_summary,
            diagnosis=diagnosis,
        )
        session.total_model_calls += 1
        response = self.node.intelligence.generate(prompt, max_new_tokens=1500)
        return self._extract_code(response) or None

    # ── Helpers ──────────────────────────────────────────────

    def _extract_code(self, text: str) -> str:
        """Extract Python code from model output, handling various formats."""
        if not text:
            return ""

        text = text.strip()

        # Try to find fenced code block
        # Match ```python ... ``` or ``` ... ```
        patterns = [
            r'```python\s*\n(.*?)```',
            r'```py\s*\n(.*?)```',
            r'```\s*\n(.*?)```',
        ]
        for pat in patterns:
            m = re.search(pat, text, re.DOTALL)
            if m:
                return m.group(1).strip()

        # If no code block but starts with code-like content, use as-is
        first_line = text.split("\n")[0].strip()
        code_indicators = [
            "import ", "from ", "def ", "class ", "#!", "# ", "print(",
            "if ", "for ", "while ", "try:", "with ",
        ]
        if any(first_line.startswith(ind) for ind in code_indicators):
            # Strip any trailing non-code (explanations after the code)
            lines = text.split("\n")
            code_lines = []
            for line in lines:
                # Stop if we hit what looks like prose after code
                if (code_lines
                    and not line.strip().startswith("#")
                    and line.strip()
                    and not any(c in line for c in "=(){}[].:+-*/")
                    and len(line.split()) > 6
                    and line[0].isalpha()
                    and line[0].isupper()):
                    break
                code_lines.append(line)
            return "\n".join(code_lines).strip()

        return text

    def _parse_goal(self, goal: TaskGoal) -> CodingSession:
        """Parse a TaskGoal into a CodingSession with config."""
        session = CodingSession(
            task=goal.description,
            max_iterations=min(goal.max_retries * 2 + 2, 12),
        )

        # Extract hints from goal context
        ctx = goal.context
        if isinstance(ctx, dict):
            session.filename = ctx.get("filename", "main.py")
            session.language = ctx.get("language", "python")
            session.expected_output = ctx.get("expected_output")
            session.test_file = ctx.get("test_file")

        # Extract expected output from description
        desc_lower = goal.description.lower()
        if "should output" in desc_lower or "should print" in desc_lower:
            m = re.search(
                r'should (?:output|print)\s+["\'](.+?)["\']',
                goal.description, re.IGNORECASE
            )
            if m:
                session.expected_output = m.group(1)

        return session

    def _build_result(self, session: CodingSession) -> AgentResult:
        """Build the final AgentResult from the session."""
        # Compile detailed report
        report_lines = []
        report_lines.append(f"Task: {session.task}")
        report_lines.append(f"Result: {'SUCCESS' if session.succeeded else 'FAILED'}")
        report_lines.append(f"Iterations: {session.iteration_count}")
        report_lines.append(f"Model calls: {session.total_model_calls}")
        report_lines.append(f"Unique errors encountered: {len(session.unique_errors)}")
        report_lines.append("")

        # Iteration log
        report_lines.append("── Iteration Log ──")
        for it in session.iterations:
            status = "OK" if (it.exec_result and it.exec_result.success) else "FAIL"
            error = ""
            if it.exec_result and it.exec_result.has_exception:
                error = f" ({it.exec_result.exception_type}: {it.exec_result.exception_msg})"
            fix = f" → fixed by {it.fix_method}" if it.fix_method else ""
            report_lines.append(
                f"  [{status}] v{it.code_version} iter={it.number}{error}{fix}"
            )

        report_lines.append("")

        if session.succeeded and session.final_output:
            report_lines.append("── Output ──")
            output = session.final_output.strip()
            if len(output) > 1000:
                output = output[:1000] + f"\n... ({len(session.final_output)} chars total)"
            report_lines.append(output)
        elif not session.succeeded:
            report_lines.append("── Last Error ──")
            last_exec = None
            for it in reversed(session.iterations):
                if it.exec_result:
                    last_exec = it.exec_result
                    break
            if last_exec:
                report_lines.append(last_exec.summary())

        report_lines.append("")
        report_lines.append(f"── Code ({session.filename}) ──")
        code_display = session.current_code
        if len(code_display) > 2000:
            code_display = code_display[:2000] + f"\n... ({len(session.current_code)} chars total)"
        report_lines.append(code_display)

        report_lines.append("")
        report_lines.append(f"Sandbox: {self._sandbox.directory}")

        # Version history
        history = self._sandbox.get_history(session.filename)
        if len(history) > 1:
            report_lines.append(f"Versions: {len(history)} (v1 through v{len(history)})")

        output_text = "\n".join(report_lines)

        return AgentResult(
            success=session.succeeded,
            output=output_text,
            artifacts={
                "file": str(self._sandbox.directory / session.filename),
                "sandbox": str(self._sandbox.directory),
                "versions": len(self._sandbox.get_history(session.filename)),
            },
            steps_taken=session.iteration_count,
            errors=list(session.unique_errors) if not session.succeeded else [],
        )

    def _record_skill(self, session: CodingSession):
        """Record a successful coding task as a skill."""
        # Build action trace from iterations
        trace = []
        trace.append({
            "action": "generate_code",
            "params": {"task": session.task, "language": session.language},
            "description": f"Generate {session.language} code for: {session.task[:80]}",
        })
        for it in session.iterations:
            if it.fix_method:
                trace.append({
                    "action": "fix_code",
                    "params": {"method": it.fix_method},
                    "description": f"Fix via {it.fix_method}",
                })
        trace.append({
            "action": "execute",
            "params": {"filename": session.filename},
            "description": "Execute and verify",
        })

        skill_name = f"code_{self.agent_id}_{int(time.time())}"
        self.node.memory.skills.create_from_trace(
            name=skill_name,
            description=session.task[:100],
            action_trace=trace,
        )

    # ── API for external callers ────────────────────────────

    def get_sandbox(self) -> Optional[Sandbox]:
        """Access the sandbox for inspection."""
        return self._sandbox

    def get_session(self) -> Optional[CodingSession]:
        """Access the session state."""
        return self._session
