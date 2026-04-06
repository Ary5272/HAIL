"""
Rule-Based Fallback System

When hardware is too constrained for neural inference, or when
a task is simple enough, use deterministic rule-based processing.
This ensures HAIL *always* works, even on the weakest hardware.
"""

from __future__ import annotations

import re
import json
import subprocess
import sys
from typing import Optional


class RuleEngine:
    """Pattern-matching rule engine for zero-cost inference fallback."""

    def __init__(self):
        self._rules: list[tuple[str, callable]] = []
        self._register_defaults()

    def _register_defaults(self):
        """Register built-in rules for common tasks."""

        # File operations
        self.add_rule(
            r"(?:read|show|cat|display)\s+(?:file\s+)?(.+)",
            self._handle_read_file,
        )
        self.add_rule(
            r"(?:list|ls|show)\s+(?:files|directory|dir|folder)\s*(.*)",
            self._handle_list_dir,
        )
        self.add_rule(
            r"(?:create|write|make)\s+(?:a\s+)?file\s+(.+?)\s+(?:with|containing)\s+(.*)",
            self._handle_write_file,
        )

        # System info
        self.add_rule(
            r"(?:system|hardware|hw)\s+(?:info|status|stats)",
            self._handle_system_info,
        )

        # Math
        self.add_rule(
            r"(?:calc(?:ulate)?|compute|eval(?:uate)?)\s+(.+)",
            self._handle_math,
        )

        # Search
        self.add_rule(
            r"(?:search|find|grep)\s+(?:for\s+)?[\"']?(.+?)[\"']?\s+(?:in)\s+(.+)",
            self._handle_search,
        )

        # Time/date
        self.add_rule(
            r"(?:what\s+(?:is\s+)?(?:the\s+)?)?(?:time|date|now)",
            self._handle_time,
        )

        # Help
        self.add_rule(
            r"(?:help|commands|what can you do)",
            self._handle_help,
        )

    def add_rule(self, pattern: str, handler: callable):
        self._rules.append((pattern, handler))

    def try_match(self, text: str) -> Optional[str]:
        """Try to match input against rules. Returns response or None."""
        text_lower = text.strip().lower()
        for pattern, handler in self._rules:
            m = re.match(pattern, text_lower, re.IGNORECASE)
            if m:
                try:
                    return handler(m)
                except Exception as e:
                    return f"Rule matched but execution failed: {e}"
        return None

    def can_handle(self, text: str) -> bool:
        text_lower = text.strip().lower()
        return any(re.match(p, text_lower, re.IGNORECASE) for p, _ in self._rules)

    # ── Handlers ────────────────────────────────────────────────

    def _handle_read_file(self, m) -> str:
        from pathlib import Path
        path = Path(m.group(1).strip().strip("'\""))
        if not path.exists():
            return f"File not found: {path}"
        if path.stat().st_size > 1_000_000:
            return f"File too large to display ({path.stat().st_size} bytes). Use a specific tool."
        return path.read_text(errors="replace")[:10000]

    def _handle_list_dir(self, m) -> str:
        from pathlib import Path
        dir_path = Path(m.group(1).strip() or ".").expanduser()
        if not dir_path.is_dir():
            return f"Not a directory: {dir_path}"
        entries = sorted(dir_path.iterdir())[:100]
        lines = []
        for e in entries:
            kind = "DIR " if e.is_dir() else "FILE"
            size = e.stat().st_size if e.is_file() else 0
            lines.append(f"  {kind}  {e.name:40s} {size:>10,} bytes")
        return f"Contents of {dir_path}:\n" + "\n".join(lines)

    def _handle_write_file(self, m) -> str:
        from pathlib import Path
        path = Path(m.group(1).strip().strip("'\""))
        content = m.group(2).strip()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        return f"Written {len(content)} chars to {path}"

    def _handle_system_info(self, m) -> str:
        import platform
        import psutil
        vm = psutil.virtual_memory()
        return json.dumps({
            "os": platform.system(),
            "version": platform.version(),
            "cpu": platform.processor(),
            "cores": psutil.cpu_count(),
            "ram_total_gb": round(vm.total / 1024**3, 1),
            "ram_available_gb": round(vm.available / 1024**3, 1),
            "cpu_percent": psutil.cpu_percent(),
        }, indent=2)

    def _handle_math(self, m) -> str:
        expr = m.group(1).strip()
        # Only allow safe math characters
        if not re.match(r'^[\d\s\+\-\*\/\.\(\)\%\*\*]+$', expr):
            return "Only numeric expressions are supported in fallback mode."
        try:
            result = eval(expr, {"__builtins__": {}})
            return f"{expr} = {result}"
        except Exception as e:
            return f"Math error: {e}"

    def _handle_search(self, m) -> str:
        from pathlib import Path
        query = m.group(1).strip()
        location = Path(m.group(2).strip()).expanduser()
        if not location.exists():
            return f"Path not found: {location}"
        results = []
        if location.is_file():
            files = [location]
        else:
            files = list(location.rglob("*"))[:500]
        for f in files:
            if f.is_file() and f.stat().st_size < 1_000_000:
                try:
                    text = f.read_text(errors="replace")
                    for i, line in enumerate(text.split("\n"), 1):
                        if query.lower() in line.lower():
                            results.append(f"{f}:{i}: {line.strip()}")
                except Exception:
                    pass
        if not results:
            return f"No matches for '{query}' in {location}"
        return f"Found {len(results)} matches:\n" + "\n".join(results[:50])

    def _handle_time(self, m) -> str:
        from datetime import datetime
        now = datetime.now()
        return f"Current date/time: {now.strftime('%Y-%m-%d %H:%M:%S')}"

    def _handle_help(self, m) -> str:
        return (
            "HAIL Rule-Based Mode. Available commands:\n"
            "  read file <path>        — Display file contents\n"
            "  list files <dir>        — List directory contents\n"
            "  create file <p> with <c>— Write content to file\n"
            "  system info             — Show hardware info\n"
            "  calculate <expr>        — Evaluate math expression\n"
            "  search for <q> in <dir> — Search files for text\n"
            "  time/date               — Show current time\n"
            "\nFor AI-powered features, a model needs to be loaded."
        )
