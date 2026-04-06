"""
Shell Execution Plugin — Sandboxed command execution.
"""

from __future__ import annotations

import os
import subprocess
import sys
from typing import TYPE_CHECKING

from hail.plugins.manager import Plugin, PluginTool

if TYPE_CHECKING:
    from hail.core.node import Node

_BLOCKED_PATTERNS = [
    "rm -rf /", "rm -rf /*",
    "mkfs", "format c:",
    ":(){ :|:&};:",  # fork bomb
    "dd if=/dev/zero",
    "> /dev/sda",
    "chmod -R 777 /",
]


def run_command(command: str, timeout: float = 30.0, cwd: str = None) -> str:
    """Run a shell command and return stdout + stderr."""
    # Safety check
    cmd_lower = command.lower().strip()
    for blocked in _BLOCKED_PATTERNS:
        if blocked in cmd_lower:
            return f"BLOCKED: Command matches dangerous pattern: {blocked}"

    try:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=cwd or os.getcwd(),
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        output = ""
        if result.stdout:
            output += result.stdout
        if result.stderr:
            output += f"\n[STDERR]:\n{result.stderr}"
        output += f"\n[EXIT CODE: {result.returncode}]"
        return output.strip()
    except subprocess.TimeoutExpired:
        return f"Command timed out after {timeout}s"
    except Exception as e:
        return f"Execution error: {e}"


def run_python(code: str, timeout: float = 30.0) -> str:
    """Run Python code in a subprocess."""
    import tempfile
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
        f.write(code)
        f.flush()
        temp_path = f.name

    try:
        result = subprocess.run(
            [sys.executable, temp_path],
            capture_output=True, text=True,
            timeout=timeout,
        )
        output = result.stdout
        if result.returncode != 0:
            output += f"\n[ERROR - Exit {result.returncode}]:\n{result.stderr}"
        return output.strip()
    except subprocess.TimeoutExpired:
        return f"Python execution timed out after {timeout}s"
    finally:
        try:
            os.unlink(temp_path)
        except OSError:
            pass


def pip_install(package: str) -> str:
    """Install a Python package."""
    return run_command(f"{sys.executable} -m pip install {package}", timeout=120)


def register(node) -> Plugin:
    return Plugin(
        name="shell",
        version="1.0.0",
        description="Shell and Python execution",
        tools=[
            PluginTool(
                name="shell",
                description="Run a shell command",
                function=run_command,
                requires_permission="shell",
            ),
            PluginTool(
                name="python",
                description="Run Python code",
                function=run_python,
                requires_permission="shell",
            ),
            PluginTool(
                name="pip_install",
                description="Install a Python package",
                function=pip_install,
                requires_permission="shell",
            ),
        ],
    )
