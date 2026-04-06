"""
Live Step Logger -- Transparent real-time logging.

Every action HAIL takes prints a clear, timestamped step
so the user always knows what is happening.

  [10:42:01] [PLAN]  Breaking task into 4 steps
  [10:42:02] [WRITE] Creating main.py (47 lines)
  [10:42:03] [RUN]   Executing main.py...
  [10:42:03] [ERROR] NameError: name 'json' is not defined (line 3)
  [10:42:03] [FIX]   Auto-fix: added 'import json'
  [10:42:04] [RUN]   Executing main.py (v2)...
  [10:42:04] [OK]    Exit code 0 -- output: {"result": 42}
"""

from __future__ import annotations

import sys
import time
from enum import Enum
from typing import Optional, TextIO


class Step(Enum):
    PLAN = "PLAN"
    WRITE = "WRITE"
    RUN = "RUN"
    ERROR = "ERROR"
    FIX = "FIX"
    OK = "OK"
    WARN = "WARN"
    INFO = "INFO"
    SKIP = "SKIP"
    DEBUG = "DEBUG"
    CLEAN = "CLEAN"
    OPEN = "OPEN"
    SCAN = "SCAN"
    MOVE = "MOVE"
    BUILD = "BUILD"


# ANSI codes
_COLORS = {
    Step.PLAN:  "\033[36m",     # cyan
    Step.WRITE: "\033[34m",     # blue
    Step.RUN:   "\033[33m",     # yellow
    Step.ERROR: "\033[31m",     # red
    Step.FIX:   "\033[35m",     # magenta
    Step.OK:    "\033[32m",     # green
    Step.WARN:  "\033[33m",     # yellow
    Step.INFO:  "\033[37m",     # white
    Step.SKIP:  "\033[2m",      # dim
    Step.DEBUG: "\033[2m",      # dim
    Step.CLEAN: "\033[36m",     # cyan
    Step.OPEN:  "\033[34m",     # blue
    Step.SCAN:  "\033[36m",     # cyan
    Step.MOVE:  "\033[34m",     # blue
    Step.BUILD: "\033[33m",     # yellow
}
_RESET = "\033[0m"
_BOLD = "\033[1m"
_DIM = "\033[2m"


class LiveLog:
    """
    Singleton-style live logger. All HAIL subsystems call this
    to show the user what is happening in real time.
    """

    _instance: Optional["LiveLog"] = None

    def __init__(self, stream: TextIO = None, color: bool = True):
        self._stream = stream or sys.stdout
        self._color = color
        self._entries: list[dict] = []
        self._indent = 0
        self._muted = False

    @classmethod
    def get(cls) -> "LiveLog":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def init(cls, stream: TextIO = None, color: bool = True):
        cls._instance = cls(stream=stream, color=color)
        return cls._instance

    def mute(self):
        self._muted = True

    def unmute(self):
        self._muted = False

    def indent(self):
        self._indent += 1

    def dedent(self):
        self._indent = max(0, self._indent - 1)

    def log(self, step: Step, message: str, detail: str = ""):
        """Log a step with optional detail."""
        ts = time.strftime("%H:%M:%S")
        entry = {
            "timestamp": time.time(),
            "step": step.value,
            "message": message,
            "detail": detail,
        }
        self._entries.append(entry)

        if self._muted:
            return

        prefix = "  " * self._indent
        if self._color:
            color = _COLORS.get(step, "")
            tag = f"{color}{_BOLD}[{step.value:5s}]{_RESET}"
            ts_str = f"{_DIM}{ts}{_RESET}"
            msg_str = message
            if detail:
                msg_str += f" {_DIM}{detail}{_RESET}"
            line = f"  {ts_str} {prefix}{tag} {msg_str}"
        else:
            line = f"  {ts} {prefix}[{step.value:5s}] {message}"
            if detail:
                line += f" -- {detail}"

        try:
            print(line, file=self._stream, flush=True)
        except UnicodeEncodeError:
            # Windows fallback
            safe = line.encode("ascii", errors="replace").decode("ascii")
            print(safe, file=self._stream, flush=True)

    # Convenience methods
    def plan(self, msg: str, detail: str = ""):
        self.log(Step.PLAN, msg, detail)

    def write(self, msg: str, detail: str = ""):
        self.log(Step.WRITE, msg, detail)

    def run(self, msg: str, detail: str = ""):
        self.log(Step.RUN, msg, detail)

    def error(self, msg: str, detail: str = ""):
        self.log(Step.ERROR, msg, detail)

    def fix(self, msg: str, detail: str = ""):
        self.log(Step.FIX, msg, detail)

    def ok(self, msg: str, detail: str = ""):
        self.log(Step.OK, msg, detail)

    def warn(self, msg: str, detail: str = ""):
        self.log(Step.WARN, msg, detail)

    def info(self, msg: str, detail: str = ""):
        self.log(Step.INFO, msg, detail)

    def build(self, msg: str, detail: str = ""):
        self.log(Step.BUILD, msg, detail)

    def get_log(self, last_n: int = 50) -> list[dict]:
        return self._entries[-last_n:]

    def clear(self):
        self._entries.clear()
