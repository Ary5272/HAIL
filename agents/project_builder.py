"""
Autonomous Project Builder -- The flagship agent of HAIL.

  hail build "create a web scraper that finds Python job listings"

This agent:
  1. Plans the project structure
  2. Creates directories and files
  3. Writes code for each file
  4. Installs dependencies (if needed)
  5. Executes the main entry point
  6. Captures errors, fixes them, re-runs
  7. Repeats until success or retry limit

It delegates actual code writing/fixing to the CoderAgent's sandbox
and autofix systems, but adds project-level orchestration on top:
  - Multi-file projects
  - Dependency management
  - README generation
  - Project-level verification
"""

from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, TYPE_CHECKING

from hail.agents.base import Agent, TaskGoal, PlanStep, AgentResult, AgentState
from hail.agents.sandbox import Sandbox, ExecResult
from hail.agents.autofix import AutoFixer
from hail.core.live_log import LiveLog, Step

if TYPE_CHECKING:
    from hail.core.node import Node


# ── Project templates ───────────────────────────────────────

TEMPLATES = {
    "script": {
        "files": ["main.py"],
        "description": "Single Python script",
    },
    "package": {
        "files": ["main.py", "utils.py", "requirements.txt"],
        "description": "Multi-file Python package",
    },
    "web": {
        "files": ["app.py", "requirements.txt"],
        "description": "Web application",
    },
    "cli": {
        "files": ["cli.py", "core.py", "requirements.txt"],
        "description": "Command-line tool",
    },
    "data": {
        "files": ["main.py", "data_loader.py", "requirements.txt"],
        "description": "Data processing pipeline",
    },
    "api": {
        "files": ["server.py", "routes.py", "models.py", "requirements.txt"],
        "description": "REST API server",
    },
}


# ── Prompts ─────────────────────────────────────────────────

PLAN_PROMPT = """You are a software architect. Plan a Python project for this task.

TASK: {task}

Return a structured plan with:
1. PROJECT_TYPE: one of (script, package, web, cli, data, api)
2. FILES: list each file that needs to be created, one per line, format: filename.py -- description
3. ENTRY_POINT: which file to run
4. DEPENDENCIES: Python packages needed (pip installable), comma separated, or "none"

Example format:
PROJECT_TYPE: script
FILES:
  main.py -- Main script that does the work
ENTRY_POINT: main.py
DEPENDENCIES: none

Plan:"""


FILE_PROMPT = """Write the complete Python code for this file.

PROJECT: {task}
FILE: {filename}
PURPOSE: {purpose}
OTHER FILES IN PROJECT: {other_files}
{context}

REQUIREMENTS:
- Complete, working code (no TODOs or placeholders)
- All necessary imports at the top
- Clear variable names
- Print output so we can verify it works

Return ONLY the Python code. No markdown, no explanations."""


FIX_PROMPT = """Fix this file in a multi-file project.

PROJECT: {task}
FILE: {filename}

CODE:
```python
{code}
```

ERROR when running {entry_point}:
{error}

OTHER PROJECT FILES: {other_files}

Fix ONLY the code in {filename}. Return the COMPLETE fixed file.
Return ONLY Python code, no markdown."""


@dataclass
class ProjectPlan:
    """Parsed project plan."""
    project_type: str = "script"
    files: list[tuple[str, str]] = field(default_factory=list)  # (filename, purpose)
    entry_point: str = "main.py"
    dependencies: list[str] = field(default_factory=list)


@dataclass
class BuildSession:
    """State for the entire build process."""
    task: str
    plan: Optional[ProjectPlan] = None
    project_dir: str = ""
    iteration: int = 0
    max_iterations: int = 10
    total_model_calls: int = 0
    files_written: dict = field(default_factory=dict)     # filename -> code
    file_versions: dict = field(default_factory=dict)      # filename -> version count
    error_history: list[str] = field(default_factory=list)
    succeeded: bool = False
    final_output: str = ""


class ProjectBuilder(Agent):
    """
    Autonomous project builder.
    Creates complete projects from natural language descriptions.
    """

    agent_type = "builder"

    def __init__(self, node: "Node"):
        super().__init__(node)
        self._sandbox: Optional[Sandbox] = None
        self._autofixer = AutoFixer()
        self._session: Optional[BuildSession] = None
        self._log = LiveLog.get()

    # Override base PEVR -- we do our own loop
    async def plan(self, goal: TaskGoal) -> list[PlanStep]:
        return []

    async def execute_step(self, step: PlanStep) -> Any:
        return None

    async def run(self, goal: TaskGoal) -> AgentResult:
        start = time.time()
        session = BuildSession(
            task=goal.description,
            max_iterations=min(goal.max_retries * 2 + 4, 14),
        )
        self._session = session

        # Create sandbox
        project_name = self._slugify(goal.description)[:30]
        sandbox_dir = str(self.node.config.home_path / "projects" / project_name)
        self._sandbox = Sandbox(base_dir=sandbox_dir, timeout_seconds=30)
        session.project_dir = sandbox_dir

        self._log.build(f"Starting project: {goal.description[:60]}")
        self._log.info(f"Project directory: {sandbox_dir}")

        try:
            result = await self._build_loop(session)
        except Exception as e:
            result = AgentResult(success=False, output=f"Build error: {e}", errors=[str(e)])

        result.time_elapsed = round(time.time() - start, 2)

        # Record skill if successful
        if result.success:
            self._record_skill(session)

        # Store in memory
        self.node.memory.store(
            f"Project: {session.task}\nType: {session.plan.project_type if session.plan else 'unknown'}\n"
            f"Result: {'SUCCESS' if result.success else 'FAILED'}\n"
            f"Files: {list(session.files_written.keys())}\n"
            f"Iterations: {session.iteration}",
            category="project_build",
            metadata={"success": result.success, "type": session.plan.project_type if session.plan else "unknown"},
        )

        return result

    async def _build_loop(self, session: BuildSession) -> AgentResult:
        self.state = AgentState.PLANNING

        # ── Phase 1: Plan the project ───────────────────────
        self._log.plan("Planning project structure...")
        plan = await self._create_plan(session)
        if not plan or not plan.files:
            self._log.error("Could not generate a project plan")
            return AgentResult(success=False, output="Failed to plan project.", errors=["Empty plan"])

        session.plan = plan
        self._log.ok(f"Plan: {plan.project_type} with {len(plan.files)} files")
        for fname, purpose in plan.files:
            self._log.info(f"  {fname} -- {purpose}")
        if plan.dependencies:
            self._log.info(f"  Dependencies: {', '.join(plan.dependencies)}")

        # ── Phase 2: Generate all files ─────────────────────
        self.state = AgentState.EXECUTING
        self._log.build("Writing project files...")

        for filename, purpose in plan.files:
            code = await self._generate_file(session, filename, purpose)
            if code:
                self._sandbox.write_file(filename, code)
                session.files_written[filename] = code
                session.file_versions[filename] = 1
                line_count = len(code.splitlines())
                self._log.write(f"{filename}", f"({line_count} lines)")
            else:
                self._log.warn(f"Could not generate {filename}")

        # Write requirements.txt if dependencies exist
        if plan.dependencies:
            req_content = "\n".join(plan.dependencies) + "\n"
            self._sandbox.write_file("requirements.txt", req_content)
            self._log.write("requirements.txt", f"({len(plan.dependencies)} packages)")

        # ── Phase 3: Execute and fix loop ───────────────────
        self._log.build(f"Running {plan.entry_point}...")

        for iteration in range(session.max_iterations):
            session.iteration = iteration + 1

            result = self._sandbox.execute(plan.entry_point)

            if result.success:
                self._log.ok(
                    f"Success on iteration {session.iteration}!",
                    f"({result.duration_seconds:.1f}s)"
                )
                if result.stdout.strip():
                    output_preview = result.stdout.strip()
                    if len(output_preview) > 300:
                        output_preview = output_preview[:300] + "..."
                    self._log.info(f"Output: {output_preview}")

                session.succeeded = True
                session.final_output = result.stdout
                break

            # ── Error handling ──────────────────────────────
            error_key = f"{result.exception_type}:{(result.exception_msg or '')[:50]}"
            session.error_history.append(error_key)
            self._log.error(
                f"{result.exception_type or 'Error'}: {result.exception_msg or 'unknown'}",
                f"line {result.exception_line}" if result.exception_line else ""
            )

            # Detect stuck loops (same error 3+ times)
            if len(session.error_history) >= 3 and len(set(session.error_history[-3:])) == 1:
                self._log.warn("Same error 3 times -- attempting full rewrite of failing file")
                fixed = await self._rewrite_failing_file(session, result)
                if fixed:
                    continue
                else:
                    self._log.error("Rewrite failed, giving up")
                    break

            # Identify which file has the error
            error_file = self._identify_error_file(result, plan)

            if error_file and error_file in session.files_written:
                code = session.files_written[error_file]

                # Try autofix first (free)
                fixed_code, fix_desc = self._autofixer.try_fix(code, result)
                if fixed_code:
                    self._log.fix(f"Auto-fixed {error_file}: {fix_desc}")
                    self._sandbox.write_file(error_file, fixed_code)
                    session.files_written[error_file] = fixed_code
                    session.file_versions[error_file] = session.file_versions.get(error_file, 1) + 1
                    continue

                # Model-based fix
                self._log.fix(f"Using AI to fix {error_file}...")
                fixed_code = await self._fix_file(session, error_file, result)
                if fixed_code and fixed_code != code:
                    self._sandbox.write_file(error_file, fixed_code)
                    session.files_written[error_file] = fixed_code
                    session.file_versions[error_file] = session.file_versions.get(error_file, 1) + 1
                    self._log.write(f"{error_file}", f"(v{session.file_versions[error_file]})")
                    continue

            self._log.warn(f"Could not identify or fix error source")

        # ── Build result ────────────────────────────────────
        return self._build_result(session)

    # ── Planning ────────────────────────────────────────────

    async def _create_plan(self, session: BuildSession) -> Optional[ProjectPlan]:
        prompt = PLAN_PROMPT.format(task=session.task)
        session.total_model_calls += 1
        response = self.node.intelligence.generate(prompt, max_new_tokens=600)
        return self._parse_plan(response, session.task)

    def _parse_plan(self, response: str, task: str) -> ProjectPlan:
        plan = ProjectPlan()

        # Parse PROJECT_TYPE
        m = re.search(r'PROJECT_TYPE:\s*(\w+)', response, re.IGNORECASE)
        if m:
            ptype = m.group(1).lower()
            if ptype in TEMPLATES:
                plan.project_type = ptype

        # Parse FILES
        files_section = False
        for line in response.split("\n"):
            line = line.strip()
            if line.upper().startswith("FILES"):
                files_section = True
                continue
            if files_section:
                if line.upper().startswith("ENTRY_POINT") or line.upper().startswith("DEPENDENCIES"):
                    files_section = False
                elif "--" in line:
                    parts = line.lstrip("- ").split("--", 1)
                    fname = parts[0].strip()
                    purpose = parts[1].strip() if len(parts) > 1 else ""
                    if fname and ("." in fname or fname == "requirements.txt"):
                        plan.files.append((fname, purpose))

        # Parse ENTRY_POINT
        m = re.search(r'ENTRY_POINT:\s*(\S+)', response, re.IGNORECASE)
        if m:
            plan.entry_point = m.group(1).strip()

        # Parse DEPENDENCIES
        m = re.search(r'DEPENDENCIES:\s*(.+)', response, re.IGNORECASE)
        if m:
            deps = m.group(1).strip()
            if deps.lower() != "none":
                plan.dependencies = [d.strip() for d in deps.split(",") if d.strip()]

        # Fallback: if no files parsed, use template
        if not plan.files:
            template = TEMPLATES.get(plan.project_type, TEMPLATES["script"])
            plan.files = [(f, "Project file") for f in template["files"]]

        # Ensure entry point is in files
        entry_names = [f[0] for f in plan.files]
        if plan.entry_point not in entry_names and plan.files:
            plan.entry_point = plan.files[0][0]

        return plan

    # ── File Generation ─────────────────────────────────────

    async def _generate_file(self, session: BuildSession, filename: str, purpose: str) -> Optional[str]:
        other_files = ", ".join(
            f for f, _ in session.plan.files if f != filename
        ) or "none"

        # Check memory for similar past work
        context = ""
        memories = self.node.memory.recall(f"{session.task} {filename}", limit=2)
        for mem in memories:
            if mem.get("category") == "project_build" and "SUCCESS" in mem.get("text", ""):
                context = f"\nCONTEXT FROM PAST SUCCESS:\n{mem['text'][:200]}"
                break

        prompt = FILE_PROMPT.format(
            task=session.task,
            filename=filename,
            purpose=purpose,
            other_files=other_files,
            context=context,
        )
        session.total_model_calls += 1
        response = self.node.intelligence.generate(prompt, max_new_tokens=1500)
        return self._extract_code(response)

    async def _fix_file(self, session: BuildSession, filename: str, exec_result: ExecResult) -> Optional[str]:
        code = session.files_written.get(filename, "")
        other_files = ", ".join(
            f"{f} ({len(c.splitlines())} lines)" for f, c in session.files_written.items() if f != filename
        )

        prompt = FIX_PROMPT.format(
            task=session.task,
            filename=filename,
            code=code,
            entry_point=session.plan.entry_point if session.plan else "main.py",
            error=f"{exec_result.exception_type}: {exec_result.exception_msg}\n"
                  f"Line: {exec_result.exception_line}\n"
                  f"Traceback:\n{exec_result.stderr[:400]}",
            other_files=other_files,
        )
        session.total_model_calls += 1
        response = self.node.intelligence.generate(prompt, max_new_tokens=1500)
        fixed = self._extract_code(response)

        # Sanity: don't accept drastically shorter code
        if fixed and len(fixed) < len(code) * 0.3 and len(code) > 50:
            return None
        return fixed

    async def _rewrite_failing_file(self, session: BuildSession, exec_result: ExecResult) -> bool:
        """Full rewrite of the file that keeps failing."""
        error_file = self._identify_error_file(exec_result, session.plan)
        if not error_file or error_file not in session.files_written:
            return False

        purpose = ""
        if session.plan:
            for f, p in session.plan.files:
                if f == error_file:
                    purpose = p
                    break

        error_summary = "\n".join(f"  - {e}" for e in set(session.error_history[-3:]))
        prompt = (
            f"Write a completely new version of {error_file}. "
            f"The previous version kept failing with these errors:\n{error_summary}\n\n"
            f"PROJECT: {session.task}\n"
            f"FILE: {error_file}\n"
            f"PURPOSE: {purpose}\n"
            f"Use a simpler approach. Avoid the patterns that caused errors.\n"
            f"Return ONLY Python code."
        )
        session.total_model_calls += 1
        response = self.node.intelligence.generate(prompt, max_new_tokens=1500)
        new_code = self._extract_code(response)

        if new_code and new_code != session.files_written[error_file]:
            self._sandbox.write_file(error_file, new_code)
            session.files_written[error_file] = new_code
            session.file_versions[error_file] = session.file_versions.get(error_file, 1) + 1
            self._log.write(f"Rewrote {error_file}", f"(v{session.file_versions[error_file]})")
            return True
        return False

    # ── Helpers ──────────────────────────────────────────────

    def _identify_error_file(self, result: ExecResult, plan: Optional[ProjectPlan]) -> Optional[str]:
        """Figure out which file caused the error from the traceback."""
        if not result.stderr:
            return plan.entry_point if plan else None

        # Look for 'File "xxx.py"' in traceback
        files_mentioned = re.findall(r'File "([^"]+\.py)"', result.stderr)
        if not files_mentioned:
            return plan.entry_point if plan else None

        # Prefer project files over stdlib
        sandbox_dir = str(self._sandbox.directory) if self._sandbox else ""
        for f in reversed(files_mentioned):
            if sandbox_dir and f.startswith(sandbox_dir):
                return Path(f).name
            # Also check if it's just a relative name matching our project
            fname = Path(f).name
            if plan and any(fname == pf for pf, _ in plan.files):
                return fname

        # Default to entry point
        return plan.entry_point if plan else Path(files_mentioned[-1]).name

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
        code_starts = ["import ", "from ", "def ", "class ", "#", "print(", "if ", "for ", "while "]
        if any(first_line.startswith(s) for s in code_starts):
            return text
        return text

    def _slugify(self, text: str) -> str:
        slug = re.sub(r'[^\w\s-]', '', text.lower())
        slug = re.sub(r'[\s-]+', '_', slug).strip('_')
        return slug or "project"

    def _build_result(self, session: BuildSession) -> AgentResult:
        lines = []
        lines.append(f"Project: {session.task}")
        lines.append(f"Status: {'SUCCESS' if session.succeeded else 'FAILED'}")
        lines.append(f"Type: {session.plan.project_type if session.plan else 'unknown'}")
        lines.append(f"Directory: {session.project_dir}")
        lines.append(f"Iterations: {session.iteration}")
        lines.append(f"Model calls: {session.total_model_calls}")
        lines.append("")

        lines.append("-- Files --")
        for fname, code in session.files_written.items():
            v = session.file_versions.get(fname, 1)
            lines.append(f"  {fname:25s} {len(code.splitlines()):>4} lines  v{v}")

        if session.succeeded and session.final_output:
            lines.append("")
            lines.append("-- Output --")
            output = session.final_output.strip()
            if len(output) > 1000:
                output = output[:1000] + f"\n... ({len(session.final_output)} chars)"
            lines.append(output)

        if session.error_history:
            lines.append("")
            unique = list(set(session.error_history))
            lines.append(f"-- Errors encountered ({len(session.error_history)} total, {len(unique)} unique) --")
            for e in unique[:5]:
                lines.append(f"  - {e}")

        return AgentResult(
            success=session.succeeded,
            output="\n".join(lines),
            artifacts={
                "project_dir": session.project_dir,
                "files": list(session.files_written.keys()),
                "entry_point": session.plan.entry_point if session.plan else "",
            },
            steps_taken=session.iteration,
            errors=list(set(session.error_history)) if not session.succeeded else [],
        )

    def _record_skill(self, session: BuildSession):
        trace = [
            {"action": "plan_project", "params": {"type": session.plan.project_type if session.plan else ""},
             "description": f"Plan {session.plan.project_type if session.plan else 'unknown'} project"},
        ]
        for fname in session.files_written:
            trace.append({
                "action": "write_file",
                "params": {"filename": fname},
                "description": f"Write {fname}",
            })
        trace.append({
            "action": "execute_and_fix",
            "params": {"iterations": session.iteration},
            "description": f"Execute and fix ({session.iteration} iterations)",
        })

        self.node.memory.skills.create_from_trace(
            name=f"project_{self._slugify(session.task)[:20]}_{int(time.time())}",
            description=session.task[:100],
            action_trace=trace,
        )
