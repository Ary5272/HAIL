"""
Sandboxed Code Execution Engine

Production-grade subprocess execution with:
  - stdout/stderr/exit code capture
  - Timeout enforcement
  - Working directory isolation
  - File I/O within sandbox only
  - Resource tracking
  - Version history of executed files
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class ExecResult:
    """Complete result of a code execution."""
    stdout: str
    stderr: str
    exit_code: int
    timed_out: bool = False
    duration_seconds: float = 0.0
    file_path: str = ""
    exception_type: Optional[str] = None   # parsed from stderr
    exception_line: Optional[int] = None   # parsed from stderr
    exception_msg: Optional[str] = None    # parsed from stderr

    @property
    def success(self) -> bool:
        return self.exit_code == 0 and not self.timed_out

    @property
    def has_exception(self) -> bool:
        return self.exception_type is not None

    def summary(self) -> str:
        if self.success:
            out = self.stdout.strip()
            if len(out) > 500:
                out = out[:500] + f"... ({len(self.stdout)} chars total)"
            return f"[OK] exit=0 ({self.duration_seconds:.1f}s)\n{out}"
        if self.timed_out:
            return f"[TIMEOUT] after {self.duration_seconds:.1f}s"
        parts = [f"[FAIL] exit={self.exit_code} ({self.duration_seconds:.1f}s)"]
        if self.exception_type:
            parts.append(f"  {self.exception_type}: {self.exception_msg}")
            if self.exception_line:
                parts.append(f"  at line {self.exception_line}")
        elif self.stderr:
            # Show last 5 lines of stderr
            lines = self.stderr.strip().splitlines()
            parts.extend(f"  {l}" for l in lines[-5:])
        return "\n".join(parts)


@dataclass
class FileVersion:
    """A snapshot of a file at a point in time."""
    version: int
    code: str
    timestamp: float
    checksum: str
    exec_result: Optional[ExecResult] = None


class Sandbox:
    """
    Isolated execution environment.

    Creates a temporary working directory, manages file versions,
    and runs code in restricted subprocesses.
    """

    def __init__(
        self,
        base_dir: Optional[str] = None,
        timeout_seconds: float = 30.0,
        max_output_bytes: int = 100_000,
        allowed_imports: Optional[list[str]] = None,
    ):
        self._timeout = timeout_seconds
        self._max_output = max_output_bytes

        # Create sandbox directory
        if base_dir:
            self._dir = Path(base_dir)
            self._dir.mkdir(parents=True, exist_ok=True)
        else:
            import tempfile
            self._dir = Path(tempfile.mkdtemp(prefix="hail_sandbox_"))

        # File version history: filename → list of versions
        self._history: dict[str, list[FileVersion]] = {}

        # Execution log
        self._exec_log: list[ExecResult] = []

        # Blocked patterns in code (safety)
        self._blocked_patterns = [
            "shutil.rmtree('/'",  "shutil.rmtree(\"/\"",
            "os.remove('/'",      "os.remove(\"/\"",
            "subprocess.call('rm -rf",
            "__import__('ctypes'",
            "os.system('rm -rf",
            "exec(input(",
        ]

    @property
    def directory(self) -> Path:
        return self._dir

    @property
    def exec_count(self) -> int:
        return len(self._exec_log)

    def write_file(self, filename: str, code: str) -> FileVersion:
        """Write code to a file in the sandbox, recording version history."""
        # Safety check
        for pattern in self._blocked_patterns:
            if pattern in code:
                raise PermissionError(f"Blocked dangerous pattern in code: {pattern[:30]}...")

        # Enforce sandbox boundary
        target = (self._dir / filename).resolve()
        if not str(target).startswith(str(self._dir.resolve())):
            raise PermissionError(f"Path escapes sandbox: {filename}")

        target.parent.mkdir(parents=True, exist_ok=True)
        checksum = hashlib.sha256(code.encode()).hexdigest()[:16]

        # Check if this is the same as the last version (skip duplicate writes)
        history = self._history.get(filename, [])
        if history and history[-1].checksum == checksum:
            return history[-1]

        version = FileVersion(
            version=len(history) + 1,
            code=code,
            timestamp=time.time(),
            checksum=checksum,
        )

        target.write_text(code, encoding="utf-8")
        history.append(version)
        self._history[filename] = history

        return version

    def read_file(self, filename: str) -> str:
        """Read a file from the sandbox."""
        target = (self._dir / filename).resolve()
        if not str(target).startswith(str(self._dir.resolve())):
            raise PermissionError(f"Path escapes sandbox: {filename}")
        if not target.exists():
            raise FileNotFoundError(f"Not in sandbox: {filename}")
        return target.read_text(encoding="utf-8", errors="replace")

    def get_current_code(self, filename: str) -> Optional[str]:
        """Get the latest version of a file's code."""
        history = self._history.get(filename, [])
        if history:
            return history[-1].code
        return None

    def get_version(self, filename: str, version: int) -> Optional[FileVersion]:
        """Get a specific version of a file."""
        history = self._history.get(filename, [])
        if 1 <= version <= len(history):
            return history[version - 1]
        return None

    def get_history(self, filename: str) -> list[FileVersion]:
        """Get full version history for a file."""
        return list(self._history.get(filename, []))

    def rollback(self, filename: str, version: int) -> Optional[FileVersion]:
        """Rollback a file to a previous version."""
        prev = self.get_version(filename, version)
        if prev is None:
            return None
        return self.write_file(filename, prev.code)

    def execute(
        self,
        filename: str,
        args: list[str] = None,
        stdin_data: str = None,
        env_extra: dict = None,
        timeout_override: float = None,
    ) -> ExecResult:
        """
        Execute a Python file in a subprocess.

        Returns a detailed ExecResult with parsed error information.
        """
        target = (self._dir / filename).resolve()
        if not target.exists():
            return ExecResult(
                stdout="", stderr=f"File not found: {filename}",
                exit_code=-1, file_path=str(target),
            )

        cmd = [sys.executable, str(target)]
        if args:
            cmd.extend(args)

        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        if env_extra:
            env.update(env_extra)

        timeout = timeout_override or self._timeout
        start = time.time()

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=str(self._dir),
                env=env,
            )

            duration = time.time() - start

            # Truncate oversized output
            stdout = result.stdout[:self._max_output]
            stderr = result.stderr[:self._max_output]

            exec_result = ExecResult(
                stdout=stdout,
                stderr=stderr,
                exit_code=result.returncode,
                duration_seconds=round(duration, 2),
                file_path=str(target),
            )

        except subprocess.TimeoutExpired as e:
            duration = time.time() - start
            exec_result = ExecResult(
                stdout=e.stdout or "" if hasattr(e, "stdout") and e.stdout else "",
                stderr=e.stderr or "" if hasattr(e, "stderr") and e.stderr else "",
                exit_code=-1,
                timed_out=True,
                duration_seconds=round(duration, 2),
                file_path=str(target),
            )

        except Exception as e:
            duration = time.time() - start
            exec_result = ExecResult(
                stdout="",
                stderr=str(e),
                exit_code=-1,
                duration_seconds=round(duration, 2),
                file_path=str(target),
            )

        # Parse exception details from stderr
        if not exec_result.success:
            self._parse_exception(exec_result)

        # Record in version history
        history = self._history.get(filename, [])
        if history:
            history[-1].exec_result = exec_result

        # Record in exec log
        self._exec_log.append(exec_result)

        return exec_result

    def _parse_exception(self, result: ExecResult):
        """Parse Python traceback from stderr to extract structured error info."""
        if not result.stderr:
            return

        lines = result.stderr.strip().splitlines()
        if not lines:
            return

        # The last line of a Python traceback is usually "ErrorType: message"
        last_line = lines[-1].strip()
        if ":" in last_line:
            parts = last_line.split(":", 1)
            candidate_type = parts[0].strip()
            # Check it looks like a Python exception class
            if (candidate_type[0].isupper() or candidate_type in (
                "syntax error", "indentation error"
            )) and " " not in candidate_type.rstrip("Error").rstrip("Exception"):
                result.exception_type = candidate_type
                result.exception_msg = parts[1].strip()

        # Find line number from traceback
        for line in reversed(lines):
            line = line.strip()
            if line.startswith("File ") and ", line " in line:
                try:
                    line_part = line.split(", line ")[1]
                    line_num = int(line_part.split(",")[0].split()[0])
                    result.exception_line = line_num
                except (ValueError, IndexError):
                    pass
                break

        # Handle SyntaxError specially — it often has a caret indicator
        if result.exception_type == "SyntaxError" and not result.exception_line:
            for i, line in enumerate(lines):
                if "line " in line.lower():
                    import re
                    m = re.search(r'line\s+(\d+)', line)
                    if m:
                        result.exception_line = int(m.group(1))
                        break

    def list_files(self) -> list[dict]:
        """List all files in the sandbox with their version counts."""
        results = []
        for f in sorted(self._dir.rglob("*")):
            if f.is_file():
                rel = str(f.relative_to(self._dir))
                versions = len(self._history.get(rel, []))
                results.append({
                    "name": rel,
                    "size": f.stat().st_size,
                    "versions": versions,
                })
        return results

    def cleanup(self):
        """Remove the sandbox directory."""
        try:
            shutil.rmtree(str(self._dir), ignore_errors=True)
        except Exception:
            pass

    def get_exec_log(self) -> list[ExecResult]:
        """Get all execution results."""
        return list(self._exec_log)
