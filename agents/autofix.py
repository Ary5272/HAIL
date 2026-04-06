"""
Rule-Based Auto-Fixer — Zero-Cost Error Repair

Fixes common Python errors without calling the model.
This saves model calls on low-end hardware and catches
the ~40% of errors that are mechanical (missing imports,
syntax issues, indentation, typos).

Each fixer takes (code, ExecResult) and returns either
fixed code or None (if it can't fix it).
"""

from __future__ import annotations

import re
from typing import Optional

from hail.agents.sandbox import ExecResult


class AutoFixer:
    """
    Deterministic error fixer. Tries each rule in order.
    Returns (fixed_code, description) or (None, None) if no rule matches.
    """

    def __init__(self):
        self._fixers: list[tuple[str, callable]] = [
            ("missing_import", self._fix_missing_import),
            ("missing_colon", self._fix_missing_colon),
            ("indentation", self._fix_indentation),
            ("missing_parens", self._fix_missing_parens),
            ("unterminated_string", self._fix_unterminated_string),
            ("name_error_typo", self._fix_name_error),
            ("type_error_args", self._fix_type_error_args),
            ("file_not_found", self._fix_file_not_found),
            ("zero_division", self._fix_zero_division),
            ("encoding_header", self._fix_encoding),
            ("print_statement", self._fix_print_statement),
            ("tab_space_mix", self._fix_tab_space_mix),
            ("trailing_comma_import", self._fix_trailing_comma),
            ("f_string_backslash", self._fix_fstring_backslash),
        ]

        # Common module → import mappings
        self._import_map = {
            "json": "import json",
            "os": "import os",
            "sys": "import sys",
            "re": "import re",
            "math": "import math",
            "random": "import random",
            "time": "import time",
            "datetime": "from datetime import datetime",
            "Path": "from pathlib import Path",
            "pathlib": "from pathlib import Path",
            "Counter": "from collections import Counter",
            "defaultdict": "from collections import defaultdict",
            "deque": "from collections import deque",
            "dataclass": "from dataclasses import dataclass",
            "dataclasses": "from dataclasses import dataclass, field",
            "typing": "from typing import Any, Optional, List, Dict",
            "List": "from typing import List",
            "Dict": "from typing import Dict",
            "Optional": "from typing import Optional",
            "Tuple": "from typing import Tuple",
            "Any": "from typing import Any",
            "subprocess": "import subprocess",
            "shutil": "import shutil",
            "tempfile": "import tempfile",
            "hashlib": "import hashlib",
            "csv": "import csv",
            "io": "import io",
            "StringIO": "from io import StringIO",
            "BytesIO": "from io import BytesIO",
            "itertools": "import itertools",
            "functools": "import functools",
            "operator": "import operator",
            "copy": "import copy",
            "deepcopy": "from copy import deepcopy",
            "sleep": "from time import sleep",
            "argv": "from sys import argv",
            "platform": "import platform",
            "socket": "import socket",
            "threading": "import threading",
            "asyncio": "import asyncio",
            "urllib": "import urllib.request",
            "requests": "import requests",
            "np": "import numpy as np",
            "numpy": "import numpy as np",
            "pd": "import pandas as pd",
            "pandas": "import pandas as pd",
            "plt": "import matplotlib.pyplot as plt",
            "matplotlib": "import matplotlib.pyplot as plt",
        }

    def try_fix(self, code: str, result: ExecResult) -> tuple[Optional[str], Optional[str]]:
        """
        Try to auto-fix code based on the execution result.
        Returns (fixed_code, description) or (None, None).
        """
        for name, fixer in self._fixers:
            try:
                fixed = fixer(code, result)
                if fixed is not None and fixed != code:
                    return fixed, f"auto-fix:{name}"
            except Exception:
                continue
        return None, None

    def _fix_missing_import(self, code: str, result: ExecResult) -> Optional[str]:
        """Fix ModuleNotFoundError and NameError for known modules."""
        if result.exception_type not in ("ModuleNotFoundError", "NameError"):
            return None

        msg = result.exception_msg or ""
        stderr = result.stderr or ""

        # Extract the missing name
        name = None

        # "No module named 'xxx'"
        m = re.search(r"No module named ['\"](\w+)['\"]", msg + stderr)
        if m:
            name = m.group(1)

        # "name 'xxx' is not defined"
        if not name:
            m = re.search(r"name ['\"](\w+)['\"] is not defined", msg + stderr)
            if m:
                name = m.group(1)

        if not name or name not in self._import_map:
            return None

        import_line = self._import_map[name]

        # Check if already imported (maybe wrong form)
        if import_line in code:
            return None

        # Insert import at top, after any existing imports or docstrings
        lines = code.split("\n")
        insert_idx = 0

        # Skip shebang, encoding, docstrings
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            if line.startswith("#!") or line.startswith("# -*-"):
                insert_idx = i + 1
                i += 1
            elif line.startswith('"""') or line.startswith("'''"):
                # Skip multiline docstring
                quote = line[:3]
                if line.count(quote) >= 2 and len(line) > 3:
                    insert_idx = i + 1
                    i += 1
                else:
                    i += 1
                    while i < len(lines) and quote not in lines[i]:
                        i += 1
                    insert_idx = i + 1
                    i += 1
            elif line.startswith("import ") or line.startswith("from "):
                insert_idx = i + 1
                i += 1
            elif line == "" and insert_idx > 0:
                i += 1
            else:
                break

        lines.insert(insert_idx, import_line)
        return "\n".join(lines)

    def _fix_missing_colon(self, code: str, result: ExecResult) -> Optional[str]:
        """Fix missing colon after if/for/while/def/class/elif/else/try/except/finally/with."""
        if result.exception_type != "SyntaxError":
            return None
        if not result.exception_line:
            return None

        lines = code.split("\n")
        idx = result.exception_line - 1

        # SyntaxError often points to the line AFTER the problem
        for check_idx in [idx, idx - 1]:
            if 0 <= check_idx < len(lines):
                line = lines[check_idx]
                stripped = line.rstrip()
                # Check if it's a statement that needs a colon
                pattern = r'^\s*(if|elif|else|for|while|def|class|try|except|finally|with)\b'
                if re.match(pattern, stripped) and not stripped.endswith(":"):
                    lines[check_idx] = stripped + ":"
                    return "\n".join(lines)

        return None

    def _fix_indentation(self, code: str, result: ExecResult) -> Optional[str]:
        """Fix IndentationError by normalizing to 4 spaces."""
        if result.exception_type not in ("IndentationError", "TabError"):
            return None

        lines = code.split("\n")
        fixed_lines = []
        for line in lines:
            if line.strip() == "":
                fixed_lines.append("")
                continue
            # Count leading whitespace, normalize tabs to 4 spaces
            stripped = line.lstrip()
            leading = line[:len(line) - len(stripped)]
            # Replace tabs with 4 spaces
            leading = leading.replace("\t", "    ")
            fixed_lines.append(leading + stripped)

        return "\n".join(fixed_lines)

    def _fix_missing_parens(self, code: str, result: ExecResult) -> Optional[str]:
        """Fix unmatched parentheses/brackets."""
        if result.exception_type != "SyntaxError":
            return None
        if "EOF" not in (result.exception_msg or "") and "unexpected" not in (result.exception_msg or "").lower():
            return None

        # Count parens/brackets/braces
        open_chars = {"(": ")", "[": "]", "{": "}"}
        close_chars = {v: k for k, v in open_chars.items()}
        stack = []

        for ch in code:
            if ch in open_chars:
                stack.append(ch)
            elif ch in close_chars:
                if stack and stack[-1] == close_chars[ch]:
                    stack.pop()

        if stack:
            # Add missing closing chars at end
            closing = "".join(open_chars[c] for c in reversed(stack))
            lines = code.rstrip().split("\n")
            lines[-1] = lines[-1].rstrip() + closing
            return "\n".join(lines)

        return None

    def _fix_unterminated_string(self, code: str, result: ExecResult) -> Optional[str]:
        """Fix unterminated string literal."""
        if result.exception_type != "SyntaxError":
            return None
        msg = (result.exception_msg or "").lower()
        if "unterminated" not in msg and "eol" not in msg:
            return None
        if not result.exception_line:
            return None

        lines = code.split("\n")
        idx = result.exception_line - 1
        if 0 <= idx < len(lines):
            line = lines[idx]
            # Count quotes
            for q in ['"""', "'''", '"', "'"]:
                count = line.count(q)
                if count % 2 != 0:
                    lines[idx] = line.rstrip() + q
                    return "\n".join(lines)

        return None

    def _fix_name_error(self, code: str, result: ExecResult) -> Optional[str]:
        """Fix simple NameError typos (True/False/None capitalization)."""
        if result.exception_type != "NameError":
            return None

        msg = result.exception_msg or ""
        m = re.search(r"name ['\"](\w+)['\"] is not defined", msg)
        if not m:
            return None

        name = m.group(1)
        typo_map = {
            "true": "True", "false": "False", "none": "None",
            "TRUE": "True", "FALSE": "False", "NONE": "None",
            "null": "None", "NULL": "None",
            "nil": "None",
            "string": "str", "integer": "int", "boolean": "bool",
            "array": "list", "dictionary": "dict",
        }

        if name in typo_map:
            return code.replace(name, typo_map[name])

        # Check if already handled by import fixer
        return None

    def _fix_type_error_args(self, code: str, result: ExecResult) -> Optional[str]:
        """Fix 'takes N positional arguments but M were given' — often missing self."""
        if result.exception_type != "TypeError":
            return None
        msg = result.exception_msg or ""
        if "positional argument" not in msg:
            return None

        # Check if a method is missing 'self'
        m = re.search(r"(\w+)\(\) takes (\d+) positional argument", msg)
        if not m:
            return None

        func_name = m.group(1)
        # Find the function definition
        lines = code.split("\n")
        for i, line in enumerate(lines):
            stripped = line.strip()
            if stripped.startswith(f"def {func_name}("):
                # Check if it's inside a class and missing self
                indent = len(line) - len(line.lstrip())
                if indent >= 4:  # likely inside a class
                    if "self" not in stripped.split("(")[1].split(")")[0]:
                        # Add self as first parameter
                        lines[i] = line.replace(f"def {func_name}(", f"def {func_name}(self, ", 1)
                        if f"def {func_name}(self, )" in lines[i]:
                            lines[i] = lines[i].replace("self, )", "self)")
                        return "\n".join(lines)
        return None

    def _fix_file_not_found(self, code: str, result: ExecResult) -> Optional[str]:
        """Fix FileNotFoundError by creating the directory."""
        if result.exception_type != "FileNotFoundError":
            return None

        msg = result.exception_msg or ""
        m = re.search(r"\[Errno 2\].*?['\"](.+?)['\"]", msg + (result.stderr or ""))
        if not m:
            return None

        path = m.group(1)
        # Add os.makedirs before the file operation
        fix = f"\nimport os\nos.makedirs(os.path.dirname('{path}') or '.', exist_ok=True)\n"

        # Insert after imports
        lines = code.split("\n")
        insert_idx = 0
        for i, line in enumerate(lines):
            if line.strip().startswith("import ") or line.strip().startswith("from "):
                insert_idx = i + 1

        lines.insert(insert_idx, fix.strip())
        return "\n".join(lines)

    def _fix_zero_division(self, code: str, result: ExecResult) -> Optional[str]:
        """Add zero-division guard."""
        if result.exception_type != "ZeroDivisionError":
            return None
        if not result.exception_line:
            return None

        lines = code.split("\n")
        idx = result.exception_line - 1
        if 0 <= idx < len(lines):
            line = lines[idx]
            # Wrap division in a safe form
            # Replace x / y with (x / y if y != 0 else 0)
            if "/" in line and "//" not in line.replace("//", ""):
                # Simple case: a / b → a / b if b != 0 else 0
                # This is too complex to do reliably with regex for arbitrary expressions
                # Instead, wrap the whole line in a try/except
                indent = line[:len(line) - len(line.lstrip())]
                lines[idx] = f"{indent}try:\n{indent}    {line.strip()}\n{indent}except ZeroDivisionError:\n{indent}    pass  # division by zero guarded"
                return "\n".join(lines)

        return None

    def _fix_encoding(self, code: str, result: ExecResult) -> Optional[str]:
        """Add encoding declaration if needed."""
        if result.exception_type != "SyntaxError":
            return None
        msg = (result.exception_msg or "").lower()
        if "encoding" not in msg and "codec" not in msg:
            return None

        if "# -*- coding:" not in code and "# coding:" not in code:
            return "# -*- coding: utf-8 -*-\n" + code

        return None

    def _fix_print_statement(self, code: str, result: ExecResult) -> Optional[str]:
        """Fix Python 2 style print statements → print() calls."""
        if result.exception_type != "SyntaxError":
            return None

        # Check for 'print xxx' without parens
        lines = code.split("\n")
        fixed = False
        for i, line in enumerate(lines):
            stripped = line.strip()
            if re.match(r'^print\s+[^(]', stripped):
                # Convert: print "hello" → print("hello")
                # Convert: print x, y → print(x, y)
                indent = line[:len(line) - len(line.lstrip())]
                content = stripped[6:].strip()
                # Handle >> redirect
                if content.startswith(">>"):
                    continue
                lines[i] = f"{indent}print({content})"
                fixed = True

        return "\n".join(lines) if fixed else None

    def _fix_tab_space_mix(self, code: str, result: ExecResult) -> Optional[str]:
        """Fix inconsistent use of tabs and spaces."""
        if result.exception_type not in ("TabError", "IndentationError"):
            return None
        if "tab" not in (result.exception_msg or "").lower() and \
           "indent" not in (result.exception_msg or "").lower():
            return None

        # Replace all tabs with 4 spaces
        return code.replace("\t", "    ")

    def _fix_trailing_comma(self, code: str, result: ExecResult) -> Optional[str]:
        """Fix trailing comma issues in imports."""
        if result.exception_type != "SyntaxError":
            return None
        if not result.exception_line:
            return None

        lines = code.split("\n")
        idx = result.exception_line - 1
        if 0 <= idx < len(lines):
            line = lines[idx].rstrip()
            # Trailing comma before closing paren
            if re.search(r',\s*\)', line):
                lines[idx] = re.sub(r',(\s*\))', r'\1', line)
                return "\n".join(lines)

        return None

    def _fix_fstring_backslash(self, code: str, result: ExecResult) -> Optional[str]:
        """Fix backslash in f-string (not allowed in Python <3.12)."""
        if result.exception_type != "SyntaxError":
            return None
        if "f-string" not in (result.exception_msg or "").lower() and \
           "backslash" not in (result.exception_msg or "").lower():
            return None

        # Replace f"...{x\n}..." with using a variable
        # This is complex — just flag the line for model-based fix
        return None
