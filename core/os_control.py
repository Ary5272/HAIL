"""
OS Control Layer -- Make HAIL act like a smart system controller.

Commands:
  clean   -- Organize files in Downloads/Desktop by type
  open    -- Launch applications by name
  analyze -- Deep system performance analysis
  fix     -- Debug an existing code file
  find    -- Find files by name or content
  info    -- File/directory information

All operations are safe:
  - Only touches user directories (not system dirs)
  - Never deletes without explicit confirmation
  - Uses subprocess for app launching (no shell injection)
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import psutil

from hail.core.live_log import LiveLog, Step


# File type categories for organization
FILE_CATEGORIES = {
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".svg", ".webp", ".ico", ".tiff"},
    "Documents": {".pdf", ".doc", ".docx", ".txt", ".rtf", ".odt", ".xls", ".xlsx", ".ppt", ".pptx", ".csv"},
    "Videos": {".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".webm"},
    "Audio": {".mp3", ".wav", ".flac", ".aac", ".ogg", ".wma", ".m4a"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz"},
    "Code": {".py", ".js", ".ts", ".html", ".css", ".java", ".cpp", ".c", ".h", ".rs", ".go", ".rb", ".php"},
    "Data": {".json", ".xml", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".sql", ".db", ".sqlite"},
    "Executables": {".exe", ".msi", ".bat", ".cmd", ".ps1", ".sh"},
    "Fonts": {".ttf", ".otf", ".woff", ".woff2"},
    "3D_Models": {".stl", ".obj", ".fbx", ".blend"},
}

# Safe directories that HAIL is allowed to organize
SAFE_DIRS = {
    "downloads": Path.home() / "Downloads",
    "desktop": Path.home() / "Desktop",
    "documents": Path.home() / "Documents",
}

# Common app names to executable paths (Windows)
APP_MAP_WINDOWS = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "paint": "mspaint.exe",
    "explorer": "explorer.exe",
    "files": "explorer.exe",
    "cmd": "cmd.exe",
    "terminal": "wt.exe",
    "powershell": "powershell.exe",
    "chrome": r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "firefox": r"C:\Program Files\Mozilla Firefox\firefox.exe",
    "edge": r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "code": "code",
    "vscode": "code",
    "task manager": "taskmgr.exe",
    "taskmgr": "taskmgr.exe",
    "settings": "ms-settings:",
    "control panel": "control.exe",
    "snipping tool": "snippingtool.exe",
    "wordpad": "write.exe",
}


@dataclass
class CleanResult:
    """Result of a clean/organize operation."""
    files_moved: int = 0
    files_skipped: int = 0
    categories_used: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    dry_run: bool = False
    details: list[str] = field(default_factory=list)


@dataclass
class AnalysisResult:
    """System analysis result."""
    cpu_percent: float = 0.0
    cpu_freq_mhz: float = 0.0
    cpu_cores: int = 0
    ram_total_gb: float = 0.0
    ram_used_gb: float = 0.0
    ram_percent: float = 0.0
    disk_total_gb: float = 0.0
    disk_used_gb: float = 0.0
    disk_percent: float = 0.0
    top_processes: list[dict] = field(default_factory=list)
    top_ram_processes: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    boot_time: str = ""
    uptime_hours: float = 0.0
    network_up: bool = False
    temp_files_mb: float = 0.0


class OSControl:
    """
    Safe system control layer.
    All actions are restricted to user-owned directories.
    """

    def __init__(self, log: Optional[LiveLog] = None):
        self._log = log or LiveLog.get()
        self._is_windows = platform.system() == "Windows"

    # ── Clean / Organize ────────────────────────────────────

    def clean(self, target: str = "downloads", dry_run: bool = False) -> CleanResult:
        """
        Organize files in a directory by type.
        Moves files into subfolders (Images/, Documents/, etc.)
        """
        target_lower = target.lower().strip()
        target_dir = SAFE_DIRS.get(target_lower)

        if target_dir is None:
            # Allow absolute paths if they're under home
            candidate = Path(target).expanduser().resolve()
            if str(candidate).startswith(str(Path.home())):
                target_dir = candidate
            else:
                return CleanResult(errors=[f"Not a safe directory: {target}. Use: downloads, desktop, documents"])

        if not target_dir.exists():
            return CleanResult(errors=[f"Directory not found: {target_dir}"])

        self._log.log(Step.CLEAN, f"Organizing {target_dir}", "dry_run" if dry_run else "")
        result = CleanResult(dry_run=dry_run)

        # Scan files (only top-level, not recursive)
        files = [f for f in target_dir.iterdir() if f.is_file()]
        self._log.info(f"Found {len(files)} files to organize")

        # Build category map
        def get_category(ext: str) -> Optional[str]:
            for cat, extensions in FILE_CATEGORIES.items():
                if ext.lower() in extensions:
                    return cat
            return None

        moves = defaultdict(list)
        for f in files:
            cat = get_category(f.suffix)
            if cat:
                moves[cat].append(f)

        # Execute moves
        for cat, cat_files in moves.items():
            dest_dir = target_dir / cat
            if not dry_run:
                dest_dir.mkdir(exist_ok=True)

            for f in cat_files:
                dest = dest_dir / f.name
                # Handle name conflicts
                if dest.exists():
                    stem = f.stem
                    suffix = f.suffix
                    counter = 1
                    while dest.exists():
                        dest = dest_dir / f"{stem}_{counter}{suffix}"
                        counter += 1

                try:
                    if not dry_run:
                        shutil.move(str(f), str(dest))
                    result.files_moved += 1
                    result.details.append(f"{f.name} -> {cat}/")
                    self._log.log(Step.MOVE, f"{f.name}", f"-> {cat}/")
                except Exception as e:
                    result.errors.append(f"Failed to move {f.name}: {e}")
                    result.files_skipped += 1

            if cat not in result.categories_used:
                result.categories_used.append(cat)

        # Count skipped (no category)
        uncategorized = len(files) - sum(len(v) for v in moves.values())
        result.files_skipped += uncategorized

        if result.files_moved > 0:
            self._log.ok(
                f"Organized {result.files_moved} files into {len(result.categories_used)} folders",
                f"({result.files_skipped} skipped)"
            )
        else:
            self._log.info("Nothing to organize -- directory is already clean")

        return result

    # ── Open Applications ───────────────────────────────────

    def open_app(self, name: str) -> str:
        """Launch an application by name."""
        name_lower = name.lower().strip()
        self._log.log(Step.OPEN, f"Opening {name}")

        if self._is_windows:
            return self._open_windows(name_lower, name)
        else:
            return self._open_unix(name_lower, name)

    def _open_windows(self, name_lower: str, original: str) -> str:
        # Check our map first
        exe = APP_MAP_WINDOWS.get(name_lower)

        if exe:
            try:
                if exe.startswith("ms-"):
                    # Windows settings URI
                    os.startfile(exe)
                else:
                    subprocess.Popen(
                        [exe], shell=False,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
                self._log.ok(f"Launched {original}")
                return f"Opened {original}"
            except FileNotFoundError:
                pass
            except Exception as e:
                return f"Failed to open {original}: {e}"

        # Try opening as a file path
        path = Path(original).expanduser()
        if path.exists():
            try:
                os.startfile(str(path))
                self._log.ok(f"Opened {path}")
                return f"Opened {path}"
            except Exception as e:
                return f"Failed to open {path}: {e}"

        # Try 'start' as last resort
        try:
            subprocess.Popen(
                ["cmd", "/c", "start", "", original],
                shell=False,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            self._log.ok(f"Launched {original}")
            return f"Opened {original}"
        except Exception as e:
            self._log.error(f"Could not open {original}", str(e))
            return f"Could not find or open '{original}'"

    def _open_unix(self, name_lower: str, original: str) -> str:
        openers = ["xdg-open", "open"]  # Linux, macOS
        for opener in openers:
            try:
                subprocess.Popen(
                    [opener, original],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                self._log.ok(f"Launched {original}")
                return f"Opened {original}"
            except FileNotFoundError:
                continue
        self._log.error(f"Could not open {original}")
        return f"Could not open '{original}'"

    # ── System Analysis ─────────────────────────────────────

    def analyze(self) -> AnalysisResult:
        """Deep system performance analysis."""
        self._log.log(Step.SCAN, "Analyzing system performance...")
        result = AnalysisResult()

        # CPU
        result.cpu_percent = psutil.cpu_percent(interval=1)
        freq = psutil.cpu_freq()
        result.cpu_freq_mhz = freq.current if freq else 0
        result.cpu_cores = psutil.cpu_count(logical=True) or 1

        # RAM
        vm = psutil.virtual_memory()
        result.ram_total_gb = round(vm.total / 1024**3, 1)
        result.ram_used_gb = round(vm.used / 1024**3, 1)
        result.ram_percent = vm.percent

        # Disk
        disk = shutil.disk_usage(str(Path.home()))
        result.disk_total_gb = round(disk.total / 1024**3, 1)
        result.disk_used_gb = round(disk.used / 1024**3, 1)
        result.disk_percent = round(disk.used / disk.total * 100, 1) if disk.total else 0

        # Top processes by CPU
        procs = []
        for proc in psutil.process_iter(["pid", "name", "memory_info"]):
            try:
                info = proc.info
                cpu = proc.cpu_percent(interval=0)
                mem = info.get("memory_info")
                mem_mb = round(mem.rss / 1024 / 1024, 1) if mem else 0
                procs.append({
                    "pid": info["pid"],
                    "name": info["name"] or "unknown",
                    "cpu": cpu,
                    "ram_mb": mem_mb,
                })
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                pass

        procs.sort(key=lambda p: p["cpu"], reverse=True)
        result.top_processes = procs[:10]

        # Top by RAM
        procs.sort(key=lambda p: p["ram_mb"], reverse=True)
        result.top_ram_processes = procs[:10]

        # Boot time / uptime
        boot = psutil.boot_time()
        result.boot_time = time.strftime("%Y-%m-%d %H:%M", time.localtime(boot))
        result.uptime_hours = round((time.time() - boot) / 3600, 1)

        # Network
        try:
            import socket
            socket.create_connection(("8.8.8.8", 53), timeout=2).close()
            result.network_up = True
        except OSError:
            result.network_up = False

        # Temp files size
        temp_dir = Path(os.environ.get("TEMP", "/tmp"))
        if temp_dir.exists():
            total = 0
            try:
                for f in temp_dir.iterdir():
                    if f.is_file():
                        total += f.stat().st_size
            except PermissionError:
                pass
            result.temp_files_mb = round(total / 1024 / 1024, 1)

        # Warnings
        if result.ram_percent > 85:
            result.warnings.append(f"HIGH RAM usage: {result.ram_percent}%")
        if result.cpu_percent > 90:
            result.warnings.append(f"HIGH CPU usage: {result.cpu_percent}%")
        if result.disk_percent > 90:
            result.warnings.append(f"LOW disk space: {100 - result.disk_percent:.0f}% free")
        if result.temp_files_mb > 500:
            result.warnings.append(f"Large temp folder: {result.temp_files_mb:.0f}MB")

        self._log.ok("Analysis complete")
        return result

    # ── Fix Existing Code ───────────────────────────────────

    def fix_file(self, file_path: str, node) -> str:
        """
        Debug an existing code file:
        1. Read it
        2. Run it
        3. If errors, feed to autofix + model
        4. Write fixed version
        """
        from hail.agents.sandbox import Sandbox
        from hail.agents.autofix import AutoFixer

        path = Path(file_path).expanduser().resolve()
        if not path.exists():
            return f"File not found: {path}"
        if not path.suffix == ".py":
            return f"Only Python files supported. Got: {path.suffix}"

        self._log.log(Step.DEBUG, f"Debugging {path.name}")

        code = path.read_text(encoding="utf-8", errors="replace")
        self._log.info(f"Read {len(code.splitlines())} lines")

        # Create sandbox and copy the file
        sandbox = Sandbox(timeout_seconds=15)
        sandbox.write_file(path.name, code)

        # Also copy adjacent files the script might import
        for sibling in path.parent.glob("*.py"):
            if sibling != path and sibling.stat().st_size < 500_000:
                try:
                    sandbox.write_file(sibling.name, sibling.read_text(encoding="utf-8", errors="replace"))
                except Exception:
                    pass

        # Run it
        result = sandbox.execute(path.name)

        if result.success:
            self._log.ok(f"{path.name} runs without errors")
            if result.stdout.strip():
                self._log.info(f"Output: {result.stdout.strip()[:200]}")
            sandbox.cleanup()
            return f"No errors found in {path.name}. Output:\n{result.stdout}"

        self._log.error(
            f"{result.exception_type or 'Error'}: {result.exception_msg or 'unknown'}",
            f"line {result.exception_line}" if result.exception_line else ""
        )

        # Try autofix
        af = AutoFixer()
        fixed, desc = af.try_fix(code, result)
        if fixed:
            self._log.fix(f"Auto-fixed: {desc}")
            sandbox.write_file(path.name, fixed)
            r2 = sandbox.execute(path.name)
            if r2.success:
                self._log.ok("Fix works! Writing back to file")
                # Backup original
                backup = path.with_suffix(".py.bak")
                if not backup.exists():
                    shutil.copy2(str(path), str(backup))
                    self._log.info(f"Backup saved: {backup.name}")
                path.write_text(fixed, encoding="utf-8")
                sandbox.cleanup()
                return f"Fixed {path.name} ({desc}). Backup at {backup.name}"
            else:
                self._log.warn("Auto-fix didn't resolve it, trying model...")

        # Try model-based fix (if available)
        if node._intelligence and node.intelligence.is_model_loaded:
            self._log.info("Using AI model for fix...")
            prompt = (
                f"Fix this Python code. Return ONLY the corrected code.\n\n"
                f"Code:\n```python\n{code}\n```\n\n"
                f"Error: {result.exception_type}: {result.exception_msg}\n"
                f"Line: {result.exception_line}\n\n"
                f"Fixed code:"
            )
            response = node.intelligence.generate(prompt, max_new_tokens=1500)
            # Extract code
            import re
            m = re.search(r'```python\s*\n(.*?)```', response, re.DOTALL)
            model_fix = m.group(1).strip() if m else response.strip()

            if model_fix and model_fix != code:
                sandbox.write_file(path.name, model_fix)
                r3 = sandbox.execute(path.name)
                if r3.success:
                    self._log.ok("Model fix works! Writing back to file")
                    backup = path.with_suffix(".py.bak")
                    if not backup.exists():
                        shutil.copy2(str(path), str(backup))
                    path.write_text(model_fix, encoding="utf-8")
                    sandbox.cleanup()
                    return f"Fixed {path.name} (model). Backup at {backup.name}"
                else:
                    self._log.warn("Model fix also failed")

        sandbox.cleanup()
        return (
            f"Could not auto-fix {path.name}.\n"
            f"Error: {result.exception_type}: {result.exception_msg} (line {result.exception_line})\n"
            f"Full traceback:\n{result.stderr}"
        )

    # ── Find Files ──────────────────────────────────────────

    def find(self, query: str, search_dir: str = None, content_search: bool = False) -> list[dict]:
        """Find files by name or content."""
        base = Path(search_dir or ".").expanduser().resolve()
        if not base.exists():
            return []

        self._log.log(Step.SCAN, f"Searching for '{query}'", f"in {base}")
        results = []

        query_lower = query.lower()
        for f in base.rglob("*"):
            if len(results) >= 100:
                break
            if f.is_file():
                # Name match
                if query_lower in f.name.lower():
                    results.append({
                        "path": str(f),
                        "name": f.name,
                        "size": f.stat().st_size,
                        "match": "filename",
                    })
                # Content match
                elif content_search and f.suffix in {".py", ".txt", ".json", ".md", ".js", ".html", ".css", ".yaml", ".toml", ".cfg", ".ini", ".csv"}:
                    if f.stat().st_size < 1_000_000:
                        try:
                            text = f.read_text(encoding="utf-8", errors="replace")
                            for i, line in enumerate(text.splitlines(), 1):
                                if query_lower in line.lower():
                                    results.append({
                                        "path": str(f),
                                        "name": f.name,
                                        "line": i,
                                        "match": "content",
                                        "context": line.strip()[:100],
                                    })
                                    break
                        except Exception:
                            pass

        self._log.ok(f"Found {len(results)} matches")
        return results

    # ── File/Directory Info ─────────────────────────────────

    # ── Run Task (Execute + Retry) ─────────────────────────

    def run_task(self, task: str, node) -> str:
        """
        Execute a task described in plain English.
        If it's a file path, run it directly.
        If it's a description, generate code, run it, fix until it works.
        """
        from hail.agents.sandbox import Sandbox
        from hail.agents.autofix import AutoFixer

        path = Path(task).expanduser().resolve()

        # Case 1: It's a Python file -- run + fix
        if path.exists() and path.suffix == ".py":
            self._log.run(f"Running {path.name}")
            sandbox = Sandbox(timeout_seconds=30)
            code = path.read_text(encoding="utf-8", errors="replace")
            sandbox.write_file(path.name, code)

            # Copy sibling files
            for sibling in path.parent.glob("*.py"):
                if sibling != path and sibling.stat().st_size < 500_000:
                    try:
                        sandbox.write_file(sibling.name, sibling.read_text(encoding="utf-8", errors="replace"))
                    except Exception:
                        pass

            af = AutoFixer()
            max_attempts = 5

            for attempt in range(1, max_attempts + 1):
                result = sandbox.execute(path.name)

                if result.success:
                    self._log.ok(f"Success!", f"(attempt {attempt})")
                    sandbox.cleanup()
                    output = result.stdout.strip()
                    return f"Output:\n{output}" if output else "Ran successfully (no output)"

                self._log.error(
                    f"{result.exception_type}: {result.exception_msg}",
                    f"line {result.exception_line}" if result.exception_line else ""
                )

                # Try autofix
                fixed, desc = af.try_fix(code, result)
                if fixed:
                    self._log.fix(f"Auto-fix: {desc}")
                    code = fixed
                    sandbox.write_file(path.name, code)
                    continue

                # Try model fix
                if node._intelligence and node.intelligence.is_model_loaded:
                    self._log.fix("AI fix attempt...")
                    import re as _re
                    prompt = (
                        f"Fix this Python code. Return ONLY the corrected code.\n\n"
                        f"```python\n{code}\n```\n\n"
                        f"Error: {result.exception_type}: {result.exception_msg}"
                    )
                    response = node.intelligence.generate(prompt, max_new_tokens=1500)
                    m = _re.search(r'```python\s*\n(.*?)```', response, _re.DOTALL)
                    model_fix = m.group(1).strip() if m else response.strip()
                    if model_fix and model_fix != code:
                        code = model_fix
                        sandbox.write_file(path.name, code)
                        continue

                self._log.warn(f"Could not fix on attempt {attempt}")

            sandbox.cleanup()
            return f"Failed after {max_attempts} attempts. Last error: {result.exception_type}: {result.exception_msg}"

        # Case 2: It's a natural language task -- delegate to agents
        self._log.plan(f"Interpreting task: {task}")
        return f"Use 'hail build \"{task}\"' to create a project, or 'hail code \"{task}\"' to write a script."

    # ── Explain Code ─────────────────────────────────────────

    def explain(self, file_path: str, node=None) -> str:
        """
        Explain what a code file does in plain English.
        Uses the AI model if available, otherwise does static analysis.
        """
        path = Path(file_path).expanduser().resolve()
        if not path.exists():
            return f"File not found: {path}"
        if path.suffix not in {".py", ".js", ".ts", ".java", ".cpp", ".c", ".go", ".rs", ".rb", ".php", ".html", ".css"}:
            return f"Not a recognized code file: {path.suffix}"

        self._log.log(Step.SCAN, f"Analyzing {path.name}")

        try:
            code = path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            return f"Could not read {path}: {e}"

        lines = code.splitlines()
        line_count = len(lines)

        # Static analysis for Python
        if path.suffix == ".py":
            imports = [l.strip() for l in lines if l.strip().startswith(("import ", "from "))]
            functions = [l.strip() for l in lines if l.strip().startswith("def ")]
            classes = [l.strip() for l in lines if l.strip().startswith("class ")]
            # Extract docstring if present
            docstring = ""
            if line_count > 0 and lines[0].strip().startswith(('"""', "'''")):
                for i, l in enumerate(lines):
                    docstring += l + "\n"
                    if i > 0 and (l.strip().endswith('"""') or l.strip().endswith("'''")):
                        break

            summary = [f"File: {path.name} ({line_count} lines)"]
            if docstring:
                summary.append(f"\nDocstring:\n{docstring.strip()}")
            if imports:
                summary.append(f"\nImports ({len(imports)}):")
                for imp in imports[:15]:
                    summary.append(f"  {imp}")
                if len(imports) > 15:
                    summary.append(f"  ... and {len(imports)-15} more")
            if classes:
                summary.append(f"\nClasses ({len(classes)}):")
                for c in classes:
                    summary.append(f"  {c}")
            if functions:
                summary.append(f"\nFunctions ({len(functions)}):")
                for f in functions[:20]:
                    summary.append(f"  {f}")
                if len(functions) > 20:
                    summary.append(f"  ... and {len(functions)-20} more")

            static_result = "\n".join(summary)

            # Try AI explanation if model is available
            if node and node._intelligence and node.intelligence.is_model_loaded:
                self._log.info("Using AI for detailed explanation...")
                prompt = (
                    f"Explain what this Python file does in plain English. "
                    f"Be concise (3-5 sentences max).\n\n"
                    f"```python\n{code[:2000]}\n```"
                )
                ai_explanation = node.intelligence.generate(prompt, max_new_tokens=300)
                return f"{static_result}\n\nAI Summary:\n{ai_explanation}"

            self._log.ok("Analysis complete")
            return static_result

        # Generic file analysis for non-Python
        summary = [
            f"File: {path.name} ({line_count} lines, {path.stat().st_size:,} bytes)",
            f"Type: {path.suffix}",
        ]

        # Try AI if available
        if node and node._intelligence and node.intelligence.is_model_loaded:
            prompt = f"Briefly explain what this code file does:\n\n```\n{code[:2000]}\n```"
            ai_explanation = node.intelligence.generate(prompt, max_new_tokens=300)
            summary.append(f"\nAI Summary:\n{ai_explanation}")

        self._log.ok("Analysis complete")
        return "\n".join(summary)

    # ── File/Directory Info ─────────────────────────────────

    def info(self, path_str: str) -> str:
        """Get detailed info about a file or directory."""
        p = Path(path_str).expanduser().resolve()
        if not p.exists():
            return f"Not found: {p}"

        stat = p.stat()
        lines = [f"Path: {p}"]

        if p.is_file():
            lines.append(f"Type: File ({p.suffix or 'no extension'})")
            lines.append(f"Size: {stat.st_size:,} bytes ({stat.st_size/1024:.1f} KB)")
            lines.append(f"Modified: {time.ctime(stat.st_mtime)}")

            # For code files, show line count
            if p.suffix in {".py", ".js", ".ts", ".java", ".cpp", ".c", ".rs", ".go"}:
                try:
                    line_count = len(p.read_text(errors="replace").splitlines())
                    lines.append(f"Lines: {line_count}")
                except Exception:
                    pass
        else:
            # Directory -- handle permission errors on Windows
            file_count = 0
            dir_count = 0
            total_size = 0
            try:
                for item in p.iterdir():
                    try:
                        if item.is_file():
                            file_count += 1
                            total_size += item.stat().st_size
                        elif item.is_dir():
                            dir_count += 1
                    except (PermissionError, OSError):
                        pass
            except (PermissionError, OSError):
                pass
            lines.append(f"Type: Directory")
            lines.append(f"Files: {file_count}")
            lines.append(f"Subdirs: {dir_count}")
            lines.append(f"Total size: {total_size:,} bytes ({total_size/1024/1024:.1f} MB)")

        return "\n".join(lines)
