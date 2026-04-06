"""
Built-in utilities -- The tools that make people use HAIL every day.

All pure Python. No AI. Instant.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import time
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Optional


# ── Calculator ─────────────────────────────────────────────

def calc(expression: str) -> str:
    """Safe math calculator. Supports basic math + common functions."""
    # Allowed names for eval
    safe_names = {
        "abs": abs, "round": round, "min": min, "max": max,
        "int": int, "float": float,
        "sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan,
        "log": math.log, "log2": math.log2, "log10": math.log10,
        "pi": math.pi, "e": math.e, "tau": math.tau,
        "pow": pow, "ceil": math.ceil, "floor": math.floor,
        "factorial": math.factorial,
        "degrees": math.degrees, "radians": math.radians,
    }
    expr = expression.strip()
    # Replace common symbols
    expr = expr.replace("^", "**").replace("x", "*")

    try:
        result = eval(expr, {"__builtins__": {}}, safe_names)
        if isinstance(result, float) and result == int(result) and abs(result) < 1e15:
            return str(int(result))
        if isinstance(result, float):
            return f"{result:.10g}"
        return str(result)
    except Exception as e:
        return f"Error: {e}"


# ── Timer / Stopwatch ─────────────────────────────────────

_timer_start: Optional[float] = None


def timer_start() -> str:
    global _timer_start
    _timer_start = time.time()
    return "Timer started."


def timer_stop() -> str:
    global _timer_start
    if _timer_start is None:
        return "No timer running. Use 'timer start' first."
    elapsed = time.time() - _timer_start
    _timer_start = None
    if elapsed < 60:
        return f"Elapsed: {elapsed:.2f} seconds"
    elif elapsed < 3600:
        return f"Elapsed: {elapsed/60:.1f} minutes ({elapsed:.1f}s)"
    else:
        return f"Elapsed: {elapsed/3600:.1f} hours ({elapsed:.0f}s)"


def countdown(seconds: int) -> str:
    """Countdown timer."""
    if seconds <= 0:
        return "Enter a positive number of seconds."
    print(f"  Counting down from {seconds}s...")
    for i in range(seconds, 0, -1):
        mins, secs = divmod(i, 60)
        print(f"  {mins:02d}:{secs:02d}", end="\r", flush=True)
        time.sleep(1)
    print("  00:00 -- Time's up!      ")
    return "Done!"


# ── Notes System ──────────────────────────────────────────

def _notes_file() -> Path:
    p = Path.home() / ".hail" / "notes.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def note_add(text: str) -> str:
    f = _notes_file()
    notes = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    notes.append({"text": text, "time": datetime.now().strftime("%Y-%m-%d %H:%M"), "id": len(notes) + 1})
    f.write_text(json.dumps(notes, indent=2), encoding="utf-8")
    return f"Note #{len(notes)} saved."


def note_list() -> str:
    f = _notes_file()
    notes = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    if not notes:
        return "No notes yet. Use 'note <text>' to add one."
    lines = []
    for n in notes[-20:]:
        lines.append(f"  #{n['id']:3d}  [{n['time']}]  {n['text']}")
    return "\n".join(lines)


def note_delete(note_id: int) -> str:
    f = _notes_file()
    notes = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    notes = [n for n in notes if n.get("id") != note_id]
    f.write_text(json.dumps(notes, indent=2), encoding="utf-8")
    return f"Note #{note_id} deleted."


# ── Todo List ─────────────────────────────────────────────

def _todo_file() -> Path:
    p = Path.home() / ".hail" / "todos.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def todo_add(text: str) -> str:
    f = _todo_file()
    todos = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    todos.append({"text": text, "done": False, "id": len(todos) + 1,
                   "added": datetime.now().strftime("%Y-%m-%d %H:%M")})
    f.write_text(json.dumps(todos, indent=2), encoding="utf-8")
    return f"Todo #{len(todos)} added."


def todo_list() -> str:
    f = _todo_file()
    todos = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    if not todos:
        return "No todos. Use 'todo <task>' to add one."
    lines = []
    for t in todos:
        mark = "[x]" if t["done"] else "[ ]"
        lines.append(f"  #{t['id']:3d} {mark} {t['text']}")
    pending = sum(1 for t in todos if not t["done"])
    done = sum(1 for t in todos if t["done"])
    lines.append(f"\n  {pending} pending, {done} done")
    return "\n".join(lines)


def todo_done(todo_id: int) -> str:
    f = _todo_file()
    todos = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    for t in todos:
        if t.get("id") == todo_id:
            t["done"] = True
            f.write_text(json.dumps(todos, indent=2), encoding="utf-8")
            return f"Todo #{todo_id} marked done."
    return f"Todo #{todo_id} not found."


def todo_clear() -> str:
    f = _todo_file()
    todos = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    todos = [t for t in todos if not t["done"]]
    f.write_text(json.dumps(todos, indent=2), encoding="utf-8")
    return "Cleared completed todos."


# ── Random Generator ──────────────────────────────────────

def random_gen(args: str) -> str:
    parts = args.strip().split()
    if not parts:
        return f"Random number: {random.randint(1, 100)}"

    cmd = parts[0].lower()
    if cmd == "number" or cmd == "num":
        lo = int(parts[1]) if len(parts) > 1 else 1
        hi = int(parts[2]) if len(parts) > 2 else 100
        return f"Random number ({lo}-{hi}): {random.randint(lo, hi)}"
    elif cmd == "coin" or cmd == "flip":
        return f"Coin flip: {'Heads' if random.random() > 0.5 else 'Tails'}"
    elif cmd == "dice" or cmd == "die":
        n = int(parts[1]) if len(parts) > 1 else 1
        rolls = [random.randint(1, 6) for _ in range(n)]
        return f"Dice roll ({n}d6): {rolls} = {sum(rolls)}"
    elif cmd == "password" or cmd == "pass":
        length = int(parts[1]) if len(parts) > 1 else 16
        chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!@#$%&*"
        pw = "".join(random.choice(chars) for _ in range(length))
        return f"Password ({length} chars): {pw}"
    elif cmd == "uuid":
        import uuid
        return f"UUID: {uuid.uuid4()}"
    elif cmd == "choice" or cmd == "pick":
        options = parts[1:]
        if options:
            return f"Choice: {random.choice(options)}"
        return "Usage: random choice option1 option2 option3"
    elif cmd == "color":
        r, g, b = random.randint(0, 255), random.randint(0, 255), random.randint(0, 255)
        return f"Color: rgb({r},{g},{b}) = #{r:02x}{g:02x}{b:02x}"
    else:
        return f"Random number: {random.randint(1, 100)}\nOptions: number, coin, dice, password, uuid, choice, color"


# ── Directory Tree ────────────────────────────────────────

def tree(path_str: str = ".", max_depth: int = 3, max_items: int = 200) -> str:
    base = Path(path_str).expanduser().resolve()
    if not base.exists():
        return f"Not found: {base}"

    lines = [str(base)]
    count = [0]

    def _walk(directory: Path, prefix: str, depth: int):
        if depth > max_depth or count[0] > max_items:
            return
        try:
            entries = sorted(directory.iterdir(), key=lambda e: (not e.is_dir(), e.name.lower()))
        except PermissionError:
            return

        dirs = [e for e in entries if e.is_dir() and not e.name.startswith(".")]
        files = [e for e in entries if e.is_file()]

        items = dirs + files
        for i, entry in enumerate(items):
            if count[0] > max_items:
                lines.append(f"{prefix}... (truncated)")
                return

            is_last = i == len(items) - 1
            connector = "+-" if is_last else "|-"
            extension = "  " if is_last else "| "

            if entry.is_dir():
                lines.append(f"{prefix}{connector} {entry.name}/")
                count[0] += 1
                _walk(entry, prefix + extension, depth + 1)
            else:
                size = entry.stat().st_size
                size_str = _format_size(size)
                lines.append(f"{prefix}{connector} {entry.name}  ({size_str})")
                count[0] += 1

    _walk(base, "", 1)
    if count[0] > max_items:
        lines.append(f"\n  (showing {max_items} of more items)")
    return "\n".join(lines)


# ── Find Largest Files ────────────────────────────────────

def find_largest(path_str: str = ".", count: int = 20) -> str:
    base = Path(path_str).expanduser().resolve()
    if not base.exists():
        return f"Not found: {base}"

    files = []
    try:
        for f in base.rglob("*"):
            if f.is_file():
                try:
                    files.append((f.stat().st_size, f))
                except (PermissionError, OSError):
                    pass
    except PermissionError:
        pass

    files.sort(reverse=True)
    lines = [f"Largest files in {base}:\n"]
    for size, f in files[:count]:
        rel = f.relative_to(base) if str(f).startswith(str(base)) else f
        lines.append(f"  {_format_size(size):>10s}  {rel}")

    total = sum(s for s, _ in files)
    lines.append(f"\n  Total: {_format_size(total)} across {len(files)} files")
    return "\n".join(lines)


# ── Duplicate File Finder ─────────────────────────────────

def find_duplicates(path_str: str = ".") -> str:
    base = Path(path_str).expanduser().resolve()
    if not base.exists():
        return f"Not found: {base}"

    # Group by size first (fast filter)
    size_groups = defaultdict(list)
    try:
        for f in base.rglob("*"):
            if f.is_file():
                try:
                    size_groups[f.stat().st_size].append(f)
                except (PermissionError, OSError):
                    pass
    except PermissionError:
        pass

    # Hash files with same size
    duplicates = []
    for size, group in size_groups.items():
        if len(group) < 2 or size == 0:
            continue
        hash_groups = defaultdict(list)
        for f in group:
            try:
                h = hashlib.md5(f.read_bytes()[:8192]).hexdigest()
                hash_groups[h].append(f)
            except (PermissionError, OSError):
                pass
        for h, matches in hash_groups.items():
            if len(matches) >= 2:
                duplicates.append((size, matches))

    if not duplicates:
        return "No duplicate files found."

    duplicates.sort(key=lambda x: x[0], reverse=True)
    lines = [f"Found {len(duplicates)} duplicate groups:\n"]
    wasted = 0
    for size, group in duplicates[:20]:
        wasted += size * (len(group) - 1)
        lines.append(f"  {_format_size(size)} -- {len(group)} copies:")
        for f in group:
            lines.append(f"    {f}")
    lines.append(f"\n  Wasted space: {_format_size(wasted)}")
    return "\n".join(lines)


# ── Bulk Rename ───────────────────────────────────────────

def bulk_rename(path_str: str, pattern: str, replacement: str, dry_run: bool = True) -> str:
    base = Path(path_str).expanduser().resolve()
    if not base.is_dir():
        return f"Not a directory: {base}"

    renames = []
    for f in sorted(base.iterdir()):
        if f.is_file():
            new_name = re.sub(pattern, replacement, f.name)
            if new_name != f.name:
                renames.append((f, base / new_name))

    if not renames:
        return "No files match the pattern."

    lines = []
    if dry_run:
        lines.append("Preview (dry run):\n")
    for old, new in renames:
        lines.append(f"  {old.name} -> {new.name}")
        if not dry_run:
            old.rename(new)

    if dry_run:
        lines.append(f"\n  {len(renames)} files would be renamed. Run with --apply to execute.")
    else:
        lines.append(f"\n  Renamed {len(renames)} files.")
    return "\n".join(lines)


# ── Zip / Unzip ──────────────────────────────────────────

def zip_files(target: str, output: str = None) -> str:
    target_path = Path(target).expanduser().resolve()
    if not target_path.exists():
        return f"Not found: {target_path}"

    if output:
        zip_path = Path(output).expanduser().resolve()
    else:
        zip_path = target_path.with_suffix(".zip") if target_path.is_file() else Path(str(target_path) + ".zip")

    try:
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            if target_path.is_file():
                zf.write(target_path, target_path.name)
            else:
                for f in target_path.rglob("*"):
                    if f.is_file():
                        zf.write(f, f.relative_to(target_path.parent))
        size = zip_path.stat().st_size
        return f"Created: {zip_path} ({_format_size(size)})"
    except Exception as e:
        return f"Zip error: {e}"


def unzip_file(zip_path_str: str, dest: str = None) -> str:
    zip_path = Path(zip_path_str).expanduser().resolve()
    if not zip_path.exists():
        return f"Not found: {zip_path}"

    dest_path = Path(dest).expanduser().resolve() if dest else zip_path.parent / zip_path.stem
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(dest_path)
            count = len(zf.namelist())
        return f"Extracted {count} files to {dest_path}"
    except Exception as e:
        return f"Unzip error: {e}"


# ── Process Tools ─────────────────────────────────────────

def list_processes(sort_by: str = "cpu", count: int = 15) -> str:
    import psutil
    procs = []
    for p in psutil.process_iter(["pid", "name", "memory_info"]):
        try:
            info = p.info
            cpu = p.cpu_percent(interval=0)
            mem = info.get("memory_info")
            mem_mb = round(mem.rss / 1024 / 1024, 1) if mem else 0
            procs.append({"pid": info["pid"], "name": info["name"] or "?", "cpu": cpu, "ram_mb": mem_mb})
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    if sort_by == "ram":
        procs.sort(key=lambda p: p["ram_mb"], reverse=True)
    else:
        procs.sort(key=lambda p: p["cpu"], reverse=True)

    lines = [f"  {'PID':>7s}  {'Name':25s}  {'CPU%':>6s}  {'RAM MB':>8s}"]
    lines.append("  " + "-" * 52)
    for p in procs[:count]:
        lines.append(f"  {p['pid']:>7d}  {p['name']:25s}  {p['cpu']:>5.1f}%  {p['ram_mb']:>7.1f}")
    return "\n".join(lines)


def kill_process(name_or_pid: str) -> str:
    import psutil
    killed = []
    try:
        pid = int(name_or_pid)
        p = psutil.Process(pid)
        pname = p.name()
        p.terminate()
        killed.append(f"Terminated PID {pid} ({pname})")
    except ValueError:
        # Name-based
        for p in psutil.process_iter(["pid", "name"]):
            try:
                if name_or_pid.lower() in (p.info["name"] or "").lower():
                    p.terminate()
                    killed.append(f"Terminated PID {p.info['pid']} ({p.info['name']})")
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
    except (psutil.NoSuchProcess, psutil.AccessDenied) as e:
        return f"Cannot kill: {e}"

    return "\n".join(killed) if killed else f"No process found: {name_or_pid}"


# ── System Diagnose ───────────────────────────────────────

def diagnose() -> str:
    """Explain why the system might be slow."""
    import psutil

    lines = ["System Diagnosis:\n"]
    issues = []

    # CPU
    cpu = psutil.cpu_percent(interval=1)
    lines.append(f"  CPU: {cpu}%")
    if cpu > 80:
        issues.append(f"HIGH CPU ({cpu}%)")
        # Find culprit
        top = []
        for p in psutil.process_iter(["pid", "name"]):
            try:
                c = p.cpu_percent(interval=0)
                if c > 10:
                    top.append((c, p.info["name"]))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        top.sort(reverse=True)
        if top:
            lines.append(f"    Culprits: {', '.join(f'{n} ({c:.0f}%)' for c, n in top[:3])}")

    # RAM
    vm = psutil.virtual_memory()
    lines.append(f"  RAM: {vm.percent}% used ({vm.available // 1024 // 1024}MB free)")
    if vm.percent > 85:
        issues.append(f"HIGH RAM ({vm.percent}%)")
        top_ram = []
        for p in psutil.process_iter(["pid", "name", "memory_info"]):
            try:
                mem = p.info.get("memory_info")
                if mem and mem.rss > 100 * 1024 * 1024:
                    top_ram.append((mem.rss // 1024 // 1024, p.info["name"]))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        top_ram.sort(reverse=True)
        if top_ram:
            lines.append(f"    Heavy: {', '.join(f'{n} ({m}MB)' for m, n in top_ram[:3])}")

    # Disk
    disk = shutil.disk_usage(str(Path.home()))
    disk_pct = round(disk.used / disk.total * 100, 1)
    free_gb = round(disk.free / 1024**3, 1)
    lines.append(f"  Disk: {disk_pct}% used ({free_gb}GB free)")
    if free_gb < 5:
        issues.append(f"LOW DISK ({free_gb}GB free)")

    # Temp files
    temp_dir = Path(os.environ.get("TEMP", "/tmp"))
    temp_size = 0
    try:
        for f in temp_dir.iterdir():
            if f.is_file():
                try:
                    temp_size += f.stat().st_size
                except (PermissionError, OSError):
                    pass
    except PermissionError:
        pass
    temp_mb = temp_size / 1024 / 1024
    if temp_mb > 500:
        issues.append(f"LARGE TEMP ({temp_mb:.0f}MB)")
        lines.append(f"  Temp: {temp_mb:.0f}MB (consider 'hail clean --deep')")

    # Uptime
    boot = psutil.boot_time()
    uptime_h = (time.time() - boot) / 3600
    lines.append(f"  Uptime: {uptime_h:.1f} hours")
    if uptime_h > 72:
        issues.append(f"Long uptime ({uptime_h:.0f}h) -- consider restarting")

    # Network
    try:
        import socket
        socket.create_connection(("8.8.8.8", 53), timeout=2).close()
        lines.append("  Network: Connected")
    except OSError:
        issues.append("NO INTERNET")
        lines.append("  Network: Disconnected")

    # Verdict
    lines.append("")
    if not issues:
        lines.append("  Verdict: System looks healthy!")
    else:
        lines.append("  Issues found:")
        for issue in issues:
            lines.append(f"    ! {issue}")
        lines.append("\n  Suggestions:")
        if any("CPU" in i for i in issues):
            lines.append("    - Close heavy apps or check for background processes")
        if any("RAM" in i for i in issues):
            lines.append("    - Close browser tabs, restart heavy apps")
        if any("DISK" in i for i in issues):
            lines.append("    - Run 'hail clean --deep' or delete old files")
        if any("TEMP" in i for i in issues):
            lines.append("    - Run 'hail clean --deep' to clear temp files")
        if any("INTERNET" in i for i in issues):
            lines.append("    - Check Wi-Fi/ethernet connection")
        if any("uptime" in i for i in issues):
            lines.append("    - Restart your computer")

    return "\n".join(lines)


# ── Deep Clean ────────────────────────────────────────────

def deep_clean(dry_run: bool = True) -> str:
    """Clean system junk: temp files, caches, logs."""
    targets = []

    # Temp directory
    temp_dir = Path(os.environ.get("TEMP", "/tmp"))
    if temp_dir.exists():
        targets.append(("Temp files", temp_dir))

    # Python cache
    home = Path.home()
    pip_cache = home / "AppData" / "Local" / "pip" / "cache"
    if pip_cache.exists():
        targets.append(("pip cache", pip_cache))

    lines = []
    total_freed = 0

    for name, directory in targets:
        size = 0
        count = 0
        try:
            for f in directory.rglob("*"):
                if f.is_file():
                    try:
                        s = f.stat().st_size
                        age_days = (time.time() - f.stat().st_mtime) / 86400
                        if age_days > 1:  # Only clean files older than 1 day
                            size += s
                            count += 1
                            if not dry_run:
                                try:
                                    f.unlink()
                                except (PermissionError, OSError):
                                    pass
                    except (PermissionError, OSError):
                        pass
        except PermissionError:
            pass

        if count > 0:
            lines.append(f"  {name}: {count} files ({_format_size(size)})")
            total_freed += size

    if not lines:
        return "Nothing to clean!"

    header = "Would clean:" if dry_run else "Cleaned:"
    result = [header, ""] + lines + ["", f"  Total: {_format_size(total_freed)}"]
    if dry_run:
        result.append("\n  Run 'clean --deep --apply' to actually delete.")
    return "\n".join(result)


# ── Network Tools ─────────────────────────────────────────

def ping_test(host: str = "8.8.8.8") -> str:
    """Ping a host and measure latency."""
    import socket
    try:
        start = time.time()
        sock = socket.create_connection((host, 53 if host == "8.8.8.8" else 80), timeout=5)
        latency = (time.time() - start) * 1000
        sock.close()
        return f"Connected to {host}: {latency:.0f}ms"
    except socket.timeout:
        return f"Timeout: {host} did not respond in 5s"
    except OSError as e:
        return f"Failed: {e}"


def check_website(url: str) -> str:
    """Check if a website is reachable."""
    import urllib.request
    import urllib.error
    if not url.startswith("http"):
        url = f"https://{url}"
    try:
        start = time.time()
        req = urllib.request.Request(url, method="HEAD")
        req.add_header("User-Agent", "HAIL/1.0")
        resp = urllib.request.urlopen(req, timeout=10)
        latency = (time.time() - start) * 1000
        return f"  {url}: {resp.status} ({latency:.0f}ms)"
    except urllib.error.HTTPError as e:
        return f"  {url}: HTTP {e.code}"
    except Exception as e:
        return f"  {url}: Failed ({e})"


def show_ip() -> str:
    """Show local and public IP."""
    import socket
    lines = []
    # Local IP
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()
        lines.append(f"  Local IP:  {local_ip}")
    except OSError:
        lines.append("  Local IP:  (no network)")

    # Public IP
    try:
        import urllib.request
        public_ip = urllib.request.urlopen("https://api.ipify.org", timeout=5).read().decode()
        lines.append(f"  Public IP: {public_ip}")
    except Exception:
        lines.append("  Public IP: (could not determine)")

    # Hostname
    lines.append(f"  Hostname:  {socket.gethostname()}")
    return "\n".join(lines)


def download_file(url: str, dest: str = None) -> str:
    """Download a file from URL."""
    import urllib.request
    if not url.startswith("http"):
        url = f"https://{url}"

    filename = url.split("/")[-1].split("?")[0] or "download"
    if dest:
        save_path = Path(dest).expanduser().resolve()
    else:
        save_path = Path.home() / "Downloads" / filename

    try:
        print(f"  Downloading {url}...")
        urllib.request.urlretrieve(url, str(save_path))
        size = save_path.stat().st_size
        return f"  Saved: {save_path} ({_format_size(size)})"
    except Exception as e:
        return f"  Download failed: {e}"


# ── Dev Tools ─────────────────────────────────────────────

def check_env() -> str:
    """Show Python environment info."""
    lines = [
        f"  Python:     {sys.version.split()[0]}",
        f"  Executable: {sys.executable}",
        f"  Platform:   {sys.platform}",
        f"  Prefix:     {sys.prefix}",
    ]

    # Virtual env?
    venv = os.environ.get("VIRTUAL_ENV")
    if venv:
        lines.append(f"  Venv:       {venv}")
    else:
        lines.append("  Venv:       (none)")

    # Check pip
    try:
        result = subprocess.run([sys.executable, "-m", "pip", "--version"],
                                capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            lines.append(f"  pip:        {result.stdout.strip().split()[1]}")
    except Exception:
        lines.append("  pip:        (not found)")

    return "\n".join(lines)


def list_packages(query: str = "") -> str:
    """List installed Python packages."""
    try:
        result = subprocess.run([sys.executable, "-m", "pip", "list", "--format=columns"],
                                capture_output=True, text=True, timeout=30)
        if result.returncode == 0:
            if query:
                lines = [l for l in result.stdout.splitlines() if query.lower() in l.lower()]
                return "\n".join(lines[:30]) if lines else f"No packages matching '{query}'"
            return result.stdout
    except Exception as e:
        return f"Error: {e}"
    return "Could not list packages."


def check_imports(file_path: str) -> str:
    """Check a Python file for missing imports."""
    path = Path(file_path).expanduser().resolve()
    if not path.exists():
        return f"Not found: {path}"

    try:
        code = path.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return f"Cannot read: {e}"

    # Find all imports
    imports = set()
    for line in code.splitlines():
        line = line.strip()
        if line.startswith("import "):
            mod = line.split()[1].split(".")[0]
            imports.add(mod)
        elif line.startswith("from "):
            mod = line.split()[1].split(".")[0]
            imports.add(mod)

    # Check which are available
    missing = []
    available = []
    for mod in sorted(imports):
        try:
            __import__(mod)
            available.append(mod)
        except ImportError:
            missing.append(mod)

    lines = [f"File: {path.name}", f"Imports found: {len(imports)}"]
    if missing:
        lines.append(f"\nMissing ({len(missing)}):")
        for m in missing:
            lines.append(f"  ! {m}")
        lines.append(f"\nInstall with: pip install {' '.join(missing)}")
    else:
        lines.append("\nAll imports available!")

    return "\n".join(lines)


def format_code(file_path: str) -> str:
    """Format a Python file using basic formatting rules."""
    path = Path(file_path).expanduser().resolve()
    if not path.exists():
        return f"Not found: {path}"
    if path.suffix != ".py":
        return "Only .py files supported."

    try:
        code = path.read_text(encoding="utf-8")
    except Exception as e:
        return f"Cannot read: {e}"

    original = code
    lines = code.splitlines()
    formatted = []
    prev_was_blank = False
    prev_was_class_or_def = False

    for i, line in enumerate(lines):
        stripped = line.rstrip()

        # Remove trailing whitespace
        # Collapse multiple blank lines into max 2
        if not stripped:
            if prev_was_blank and (i > 0 and not lines[i-1].strip()):
                continue
            prev_was_blank = True
        else:
            prev_was_blank = False

        # Ensure 2 blank lines before top-level def/class
        if (stripped.startswith("def ") or stripped.startswith("class ")) and not line.startswith(" "):
            if formatted and formatted[-1].strip():
                formatted.append("")
                if len(formatted) >= 2 and formatted[-2].strip():
                    formatted.append("")

        formatted.append(stripped)
        prev_was_class_or_def = stripped.startswith(("def ", "class "))

    # Ensure file ends with newline
    result = "\n".join(formatted).rstrip() + "\n"

    if result == original:
        return f"  {path.name}: already formatted."

    # Backup
    backup = path.with_suffix(".py.bak")
    if not backup.exists():
        path.rename(backup)
        backup.rename(backup)  # Restore original path
        import shutil as _shutil
        _shutil.copy2(str(path), str(backup))

    path.write_text(result, encoding="utf-8")
    diff_lines = len(original.splitlines()) - len(result.splitlines())
    return f"  Formatted {path.name}: {abs(diff_lines)} lines changed. Backup: {backup.name}"


def search_codebase(query: str, path_str: str = ".", extensions: str = ".py") -> str:
    """Search for a keyword across code files."""
    base = Path(path_str).expanduser().resolve()
    if not base.exists():
        return f"Not found: {base}"

    exts = set(extensions.split(","))
    results = []
    query_lower = query.lower()

    for f in base.rglob("*"):
        if not f.is_file() or f.suffix not in exts:
            continue
        if f.stat().st_size > 1_000_000:
            continue
        try:
            for i, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if query_lower in line.lower():
                    results.append((f, i, line.strip()[:100]))
                    if len(results) >= 100:
                        break
        except Exception:
            pass
        if len(results) >= 100:
            break

    if not results:
        return f"No matches for '{query}'"

    lines = [f"Found {len(results)} matches for '{query}':\n"]
    for f, linenum, context in results[:50]:
        try:
            rel = f.relative_to(base)
        except ValueError:
            rel = f
        lines.append(f"  {rel}:{linenum}  {context}")
    if len(results) > 50:
        lines.append(f"  ... and {len(results)-50} more")
    return "\n".join(lines)


# ── Helpers ───────────────────────────────────────────────

def _format_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes}B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes/1024:.1f}KB"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes/1024/1024:.1f}MB"
    else:
        return f"{size_bytes/1024/1024/1024:.1f}GB"


# ── Folder Comparison / Diff ─────────────────────────────

def diff_folders(path_a: str, path_b: str) -> str:
    """Compare two directories and show differences."""
    a = Path(path_a).expanduser().resolve()
    b = Path(path_b).expanduser().resolve()
    if not a.is_dir():
        return f"Not a directory: {a}"
    if not b.is_dir():
        return f"Not a directory: {b}"

    files_a = {}
    files_b = {}
    for f in a.rglob("*"):
        if f.is_file():
            rel = str(f.relative_to(a))
            files_a[rel] = f.stat().st_size
    for f in b.rglob("*"):
        if f.is_file():
            rel = str(f.relative_to(b))
            files_b[rel] = f.stat().st_size

    only_a = sorted(set(files_a) - set(files_b))
    only_b = sorted(set(files_b) - set(files_a))
    common = sorted(set(files_a) & set(files_b))
    diff_size = [(f, files_a[f], files_b[f]) for f in common if files_a[f] != files_b[f]]
    same = [f for f in common if files_a[f] == files_b[f]]

    lines = [f"Comparing:", f"  A: {a}", f"  B: {b}", ""]
    if only_a:
        lines.append(f"Only in A ({len(only_a)}):")
        for f in only_a[:30]:
            lines.append(f"  + {f}  ({_format_size(files_a[f])})")
        if len(only_a) > 30:
            lines.append(f"  ... and {len(only_a)-30} more")
    if only_b:
        lines.append(f"\nOnly in B ({len(only_b)}):")
        for f in only_b[:30]:
            lines.append(f"  + {f}  ({_format_size(files_b[f])})")
        if len(only_b) > 30:
            lines.append(f"  ... and {len(only_b)-30} more")
    if diff_size:
        lines.append(f"\nDifferent size ({len(diff_size)}):")
        for f, sa, sb in diff_size[:20]:
            lines.append(f"  ~ {f}  A={_format_size(sa)} B={_format_size(sb)}")
    lines.append(f"\nSummary: {len(same)} identical, {len(diff_size)} different, "
                 f"{len(only_a)} only in A, {len(only_b)} only in B")
    return "\n".join(lines)


# ── Project Scaffolder ───────────────────────────────────

PROJECT_TEMPLATES = {
    "script": {
        "description": "Simple Python script with arg parsing",
        "files": {
            "main.py": '''"""
{name} - A Python script
"""
import argparse
import sys


def main():
    parser = argparse.ArgumentParser(description="{name}")
    parser.add_argument("input", nargs="?", help="Input value")
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose output")
    args = parser.parse_args()

    print(f"Hello from {name}!")
    if args.input:
        print(f"Input: {{args.input}}")


if __name__ == "__main__":
    main()
''',
            "README.md": "# {name}\n\nA Python script.\n\n## Usage\n\n```\npython main.py [input]\n```\n",
        }
    },
    "game": {
        "description": "Pygame starter project",
        "files": {
            "main.py": '''"""
{name} - A Pygame game
"""
import sys

try:
    import pygame
except ImportError:
    print("Install pygame: pip install pygame")
    sys.exit(1)

WIDTH, HEIGHT = 800, 600
FPS = 60

pygame.init()
screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("{name}")
clock = pygame.time.Clock()

# Game state
player_x, player_y = WIDTH // 2, HEIGHT // 2
player_speed = 5

running = True
while running:
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            running = False

    keys = pygame.key.get_pressed()
    if keys[pygame.K_LEFT] or keys[pygame.K_a]:
        player_x -= player_speed
    if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
        player_x += player_speed
    if keys[pygame.K_UP] or keys[pygame.K_w]:
        player_y -= player_speed
    if keys[pygame.K_DOWN] or keys[pygame.K_s]:
        player_y += player_speed

    player_x = max(0, min(WIDTH - 40, player_x))
    player_y = max(0, min(HEIGHT - 40, player_y))

    screen.fill((20, 20, 30))
    pygame.draw.rect(screen, (0, 200, 255), (player_x, player_y, 40, 40))

    fps_text = pygame.font.SysFont(None, 24).render(f"FPS: {{clock.get_fps():.0f}}", True, (200, 200, 200))
    screen.blit(fps_text, (10, 10))

    pygame.display.flip()
    clock.tick(FPS)

pygame.quit()
''',
            "README.md": "# {name}\n\nA Pygame game.\n\n## Requirements\n```\npip install pygame\n```\n\n## Run\n```\npython main.py\n```\n",
        }
    },
    "web": {
        "description": "Flask web app starter",
        "files": {
            "app.py": '''"""
{name} - Flask Web App
"""
from flask import Flask, render_template_string

app = Flask(__name__)

HTML = """
<!DOCTYPE html>
<html>
<head><title>{name}</title>
<style>
  body {{ font-family: system-ui; max-width: 800px; margin: 50px auto; padding: 0 20px; }}
  h1 {{ color: #333; }}
</style></head>
<body>
  <h1>{name}</h1>
  <p>Your Flask app is running!</p>
</body>
</html>
"""

@app.route("/")
def index():
    return render_template_string(HTML)

if __name__ == "__main__":
    print("Starting {name} on http://localhost:5000")
    app.run(debug=True, port=5000)
''',
            "requirements.txt": "flask\n",
            "README.md": "# {name}\n\nA Flask web app.\n\n## Setup\n```\npip install -r requirements.txt\npython app.py\n```\n",
        }
    },
    "cli": {
        "description": "CLI tool with multiple commands",
        "files": {
            "main.py": '''"""
{name} - CLI Tool
"""
import argparse
import sys


def cmd_hello(args):
    print(f"Hello, {{args.name}}!")


def cmd_info(args):
    print(f"{name} v1.0.0")
    print(f"Python {{sys.version.split()[0]}}")


def main():
    parser = argparse.ArgumentParser(prog="{name}", description="{name} CLI")
    sub = parser.add_subparsers(dest="command")

    hello = sub.add_parser("hello", help="Say hello")
    hello.add_argument("name", default="World", nargs="?")

    sub.add_parser("info", help="Show info")

    args = parser.parse_args()
    commands = {{"hello": cmd_hello, "info": cmd_info}}

    if args.command in commands:
        commands[args.command](args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
''',
            "README.md": "# {name}\n\nA CLI tool.\n\n## Usage\n```\npython main.py hello [name]\npython main.py info\n```\n",
        }
    },
    "api": {
        "description": "REST API with FastAPI",
        "files": {
            "main.py": '''"""
{name} - FastAPI REST API
"""
try:
    from fastapi import FastAPI
    import uvicorn
except ImportError:
    print("Install: pip install fastapi uvicorn")
    import sys; sys.exit(1)

app = FastAPI(title="{name}", version="1.0.0")

items = {{}}

@app.get("/")
def root():
    return {{"app": "{name}", "status": "running"}}

@app.get("/items")
def list_items():
    return {{"items": items}}

@app.post("/items/{{item_id}}")
def create_item(item_id: str, value: str = ""):
    items[item_id] = value
    return {{"created": item_id}}

@app.delete("/items/{{item_id}}")
def delete_item(item_id: str):
    items.pop(item_id, None)
    return {{"deleted": item_id}}

if __name__ == "__main__":
    print("Starting {name} on http://localhost:8000")
    print("Docs at http://localhost:8000/docs")
    uvicorn.run(app, host="0.0.0.0", port=8000)
''',
            "requirements.txt": "fastapi\nuvicorn\n",
            "README.md": "# {name}\n\nA FastAPI REST API.\n\n## Setup\n```\npip install -r requirements.txt\npython main.py\n```\n\nDocs at http://localhost:8000/docs\n",
        }
    },
    "automation": {
        "description": "File automation / watcher script",
        "files": {
            "main.py": '''"""
{name} - File Automation Script
"""
import os
import time
import shutil
from pathlib import Path


WATCH_DIR = Path.home() / "Downloads"
CHECK_INTERVAL = 5  # seconds

RULES = {{
    ".pdf": "Documents",
    ".jpg": "Images", ".jpeg": "Images", ".png": "Images",
    ".mp4": "Videos", ".mov": "Videos",
    ".zip": "Archives", ".rar": "Archives",
}}


def organize_file(filepath: Path):
    ext = filepath.suffix.lower()
    if ext in RULES:
        dest_dir = WATCH_DIR / RULES[ext]
        dest_dir.mkdir(exist_ok=True)
        dest = dest_dir / filepath.name
        if not dest.exists():
            shutil.move(str(filepath), str(dest))
            print(f"  Moved: {{filepath.name}} -> {{RULES[ext]}}/")


def main():
    print(f"Watching: {{WATCH_DIR}}")
    print(f"Rules: {{len(RULES)}} file types")
    print("Press Ctrl+C to stop.\\n")

    seen = set()
    while True:
        try:
            for f in WATCH_DIR.iterdir():
                if f.is_file() and f not in seen:
                    seen.add(f)
                    organize_file(f)
            time.sleep(CHECK_INTERVAL)
        except KeyboardInterrupt:
            print("\\nStopped.")
            break


if __name__ == "__main__":
    main()
''',
            "README.md": "# {name}\n\nAutomatic file organizer.\n\n## Run\n```\npython main.py\n```\n",
        }
    },
    "data": {
        "description": "Data analysis project with pandas",
        "files": {
            "main.py": '''"""
{name} - Data Analysis
"""
try:
    import pandas as pd
except ImportError:
    print("Install: pip install pandas")
    import sys; sys.exit(1)
import csv
from pathlib import Path


def load_data(filepath: str) -> pd.DataFrame:
    path = Path(filepath)
    if path.suffix == ".csv":
        return pd.read_csv(path)
    elif path.suffix == ".json":
        return pd.read_json(path)
    elif path.suffix in (".xlsx", ".xls"):
        return pd.read_excel(path)
    else:
        raise ValueError(f"Unsupported format: {{path.suffix}}")


def analyze(df: pd.DataFrame):
    print(f"Shape: {{df.shape[0]}} rows x {{df.shape[1]}} columns")
    print(f"\\nColumns: {{list(df.columns)}}")
    print(f"\\nData types:\\n{{df.dtypes}}")
    print(f"\\nBasic stats:\\n{{df.describe()}}")
    print(f"\\nMissing values:\\n{{df.isnull().sum()}}")


def main():
    import argparse
    parser = argparse.ArgumentParser(description="{name}")
    parser.add_argument("file", help="Data file (csv, json, xlsx)")
    args = parser.parse_args()

    df = load_data(args.file)
    analyze(df)


if __name__ == "__main__":
    main()
''',
            "requirements.txt": "pandas\nopenpyxl\n",
            "README.md": "# {name}\n\nData analysis project.\n\n## Setup\n```\npip install -r requirements.txt\npython main.py data.csv\n```\n",
        }
    },
}


def create_project(name: str, template: str = "script", dest: str = ".") -> str:
    """Create a project from a template."""
    if template not in PROJECT_TEMPLATES:
        available = ", ".join(PROJECT_TEMPLATES.keys())
        return f"Unknown template: {template}\nAvailable: {available}"

    tmpl = PROJECT_TEMPLATES[template]
    project_dir = Path(dest).expanduser().resolve() / name
    if project_dir.exists():
        return f"Directory already exists: {project_dir}"

    project_dir.mkdir(parents=True)
    files_created = []
    for filename, content in tmpl["files"].items():
        filepath = project_dir / filename
        filepath.parent.mkdir(parents=True, exist_ok=True)
        filepath.write_text(content.replace("{name}", name), encoding="utf-8")
        files_created.append(filename)

    lines = [
        f"Created project: {name} ({template})",
        f"  Location: {project_dir}",
        f"  Files: {', '.join(files_created)}",
        f"\n  cd {name} && python {files_created[0]}",
    ]
    return "\n".join(lines)


def list_templates() -> str:
    """List available project templates."""
    lines = ["Available templates:\n"]
    for name, tmpl in PROJECT_TEMPLATES.items():
        files = ", ".join(tmpl["files"].keys())
        lines.append(f"  {name:12s}  {tmpl['description']}")
        lines.append(f"  {'':12s}  Files: {files}")
    lines.append(f"\nUsage: project <name> [template]")
    lines.append(f"  Default template: script")
    return "\n".join(lines)


# ── Environment Variables ────────────────────────────────

def show_env_vars(filter_str: str = "") -> str:
    """Show environment variables, optionally filtered."""
    env = dict(os.environ)
    if filter_str:
        env = {k: v for k, v in env.items() if filter_str.lower() in k.lower() or filter_str.lower() in v.lower()}

    if not env:
        return f"No environment variables matching '{filter_str}'"

    lines = [f"Environment variables ({len(env)}):\n"]
    for k in sorted(env.keys()):
        v = env[k]
        if len(v) > 100:
            v = v[:97] + "..."
        lines.append(f"  {k}={v}")
    return "\n".join(lines)


def show_path() -> str:
    """Show PATH entries."""
    path_var = os.environ.get("PATH", "")
    entries = path_var.split(os.pathsep)
    lines = [f"PATH ({len(entries)} entries):\n"]
    for i, entry in enumerate(entries, 1):
        exists = Path(entry).exists()
        marker = "  " if exists else "! "
        lines.append(f"  {marker}{i:3d}. {entry}")
    missing = sum(1 for e in entries if not Path(e).exists())
    if missing:
        lines.append(f"\n  ! = directory does not exist ({missing} missing)")
    return "\n".join(lines)


# ── Startup Programs (Windows) ───────────────────────────

def list_startup_programs() -> str:
    """List programs that run at Windows startup."""
    lines = ["Startup Programs:\n"]

    # User startup folder
    startup_folder = Path.home() / "AppData" / "Roaming" / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    if startup_folder.exists():
        items = list(startup_folder.iterdir())
        if items:
            lines.append("  User Startup Folder:")
            for item in items:
                lines.append(f"    {item.name}")
        else:
            lines.append("  User Startup Folder: (empty)")

    # Common startup folder
    common_startup = Path(r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs\Startup")
    if common_startup.exists():
        items = list(common_startup.iterdir())
        if items:
            lines.append("\n  All Users Startup Folder:")
            for item in items:
                lines.append(f"    {item.name}")

    # Registry startup (via reg query)
    for key_name, label in [
        (r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run", "User Registry (HKCU\\Run)"),
        (r"HKLM\Software\Microsoft\Windows\CurrentVersion\Run", "System Registry (HKLM\\Run)"),
    ]:
        try:
            result = subprocess.run(
                ["reg", "query", key_name],
                capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0:
                reg_lines = result.stdout.strip().splitlines()
                entries = [l.strip() for l in reg_lines if l.strip() and not l.strip().startswith("HK")]
                if entries:
                    lines.append(f"\n  {label}:")
                    for entry in entries:
                        parts = entry.split(None, 2)
                        if len(parts) >= 3:
                            lines.append(f"    {parts[0]:30s} {parts[2][:80]}")
        except Exception:
            pass

    return "\n".join(lines)


# ── File Watcher ─────────────────────────────────────────

def watch_folder(path_str: str = ".", action: str = "log", interval: float = 2.0) -> str:
    """Watch a folder for changes. Blocks until Ctrl+C."""
    base = Path(path_str).expanduser().resolve()
    if not base.is_dir():
        return f"Not a directory: {base}"

    def snapshot():
        files = {}
        try:
            for f in base.rglob("*"):
                if f.is_file():
                    try:
                        st = f.stat()
                        files[str(f)] = (st.st_size, st.st_mtime)
                    except (PermissionError, OSError):
                        pass
        except PermissionError:
            pass
        return files

    print(f"  Watching: {base}")
    print(f"  Action: {action}")
    print(f"  Interval: {interval}s")
    print(f"  Press Ctrl+C to stop.\n")

    prev = snapshot()
    try:
        while True:
            time.sleep(interval)
            curr = snapshot()

            # New files
            for path in set(curr) - set(prev):
                name = Path(path).name
                print(f"  [NEW]     {name}  ({_format_size(curr[path][0])})")

            # Deleted files
            for path in set(prev) - set(curr):
                name = Path(path).name
                print(f"  [DELETED] {name}")

            # Modified files
            for path in set(prev) & set(curr):
                if prev[path] != curr[path]:
                    name = Path(path).name
                    print(f"  [CHANGED] {name}  ({_format_size(curr[path][0])})")

            prev = curr
    except KeyboardInterrupt:
        print("\n  Stopped watching.")
        return "Watch ended."


# ── Hash / Checksum ──────────────────────────────────────

def file_hash(path_str: str, algo: str = "sha256") -> str:
    """Calculate hash of a file."""
    path = Path(path_str).expanduser().resolve()
    if not path.is_file():
        return f"Not a file: {path}"

    algos = {"md5": hashlib.md5, "sha1": hashlib.sha1, "sha256": hashlib.sha256}
    if algo not in algos:
        return f"Unknown algorithm: {algo}. Use: md5, sha1, sha256"

    h = algos[algo]()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)

    return f"  File: {path.name}\n  {algo.upper()}: {h.hexdigest()}"


# ── Text Grep (search inside files) ─────────────────────

def text_search(query: str, path_str: str = ".", file_types: str = "") -> str:
    """Search for text inside files."""
    base = Path(path_str).expanduser().resolve()
    if not base.exists():
        return f"Not found: {base}"

    if file_types:
        exts = set(f".{e.strip('.')}" for e in file_types.split(","))
    else:
        exts = {".py", ".txt", ".json", ".md", ".js", ".html", ".css", ".yaml", ".yml",
                ".toml", ".cfg", ".ini", ".csv", ".xml", ".rs", ".go", ".java", ".cpp",
                ".c", ".h", ".ts", ".tsx", ".jsx", ".rb", ".php", ".sh", ".bat", ".ps1"}

    results = []
    query_lower = query.lower()

    for f in base.rglob("*"):
        if not f.is_file() or f.suffix not in exts:
            continue
        if f.stat().st_size > 2_000_000:
            continue
        try:
            content = f.read_text(encoding="utf-8", errors="replace")
            for i, line in enumerate(content.splitlines(), 1):
                if query_lower in line.lower():
                    results.append((f, i, line.strip()[:120]))
                    if len(results) >= 200:
                        break
        except Exception:
            pass
        if len(results) >= 200:
            break

    if not results:
        return f"No matches for '{query}' in {base}"

    lines = [f"Found {len(results)} matches for '{query}':\n"]
    for f, linenum, context in results[:80]:
        try:
            rel = f.relative_to(base)
        except ValueError:
            rel = f
        lines.append(f"  {rel}:{linenum}  {context}")
    if len(results) > 80:
        lines.append(f"\n  ... and {len(results)-80} more matches")
    return "\n".join(lines)


# ── Quick Stats ──────────────────────────────────────────

def disk_usage_breakdown(path_str: str = ".") -> str:
    """Show disk usage breakdown by subdirectory."""
    base = Path(path_str).expanduser().resolve()
    if not base.is_dir():
        return f"Not a directory: {base}"

    sizes = {}
    for item in base.iterdir():
        try:
            if item.is_file():
                sizes[item.name] = item.stat().st_size
            elif item.is_dir() and not item.name.startswith("."):
                total = 0
                for f in item.rglob("*"):
                    if f.is_file():
                        try:
                            total += f.stat().st_size
                        except (PermissionError, OSError):
                            pass
                sizes[item.name + "/"] = total
        except (PermissionError, OSError):
            pass

    if not sizes:
        return f"Empty directory: {base}"

    sorted_items = sorted(sizes.items(), key=lambda x: x[1], reverse=True)
    total = sum(sizes.values())

    lines = [f"Disk usage: {base}\n"]
    for name, size in sorted_items[:30]:
        pct = (size / total * 100) if total else 0
        bar_len = int(pct / 3)
        bar = "#" * bar_len
        lines.append(f"  {_format_size(size):>10s}  {pct:5.1f}%  {bar:20s}  {name}")
    lines.append(f"\n  Total: {_format_size(total)}")
    return "\n".join(lines)


# ── Unit Converter ───────────────────────────────────────

CONVERSIONS = {
    # Temperature
    "c_to_f": lambda x: x * 9/5 + 32,
    "f_to_c": lambda x: (x - 32) * 5/9,
    "c_to_k": lambda x: x + 273.15,
    "k_to_c": lambda x: x - 273.15,
    # Distance
    "mi_to_km": lambda x: x * 1.60934,
    "km_to_mi": lambda x: x / 1.60934,
    "ft_to_m": lambda x: x * 0.3048,
    "m_to_ft": lambda x: x / 0.3048,
    "in_to_cm": lambda x: x * 2.54,
    "cm_to_in": lambda x: x / 2.54,
    # Weight
    "lb_to_kg": lambda x: x * 0.453592,
    "kg_to_lb": lambda x: x / 0.453592,
    "oz_to_g": lambda x: x * 28.3495,
    "g_to_oz": lambda x: x / 28.3495,
    # Data
    "gb_to_mb": lambda x: x * 1024,
    "mb_to_gb": lambda x: x / 1024,
    "tb_to_gb": lambda x: x * 1024,
    "gb_to_tb": lambda x: x / 1024,
    "mb_to_kb": lambda x: x * 1024,
    "kb_to_mb": lambda x: x / 1024,
    # Time
    "hr_to_min": lambda x: x * 60,
    "min_to_hr": lambda x: x / 60,
    "hr_to_sec": lambda x: x * 3600,
    "sec_to_hr": lambda x: x / 3600,
    "day_to_hr": lambda x: x * 24,
    "hr_to_day": lambda x: x / 24,
    # Speed
    "mph_to_kph": lambda x: x * 1.60934,
    "kph_to_mph": lambda x: x / 1.60934,
}

UNIT_NAMES = {
    "c": "Celsius", "f": "Fahrenheit", "k": "Kelvin",
    "mi": "miles", "km": "kilometers", "ft": "feet", "m": "meters",
    "in": "inches", "cm": "centimeters",
    "lb": "pounds", "kg": "kilograms", "oz": "ounces", "g": "grams",
    "gb": "GB", "mb": "MB", "tb": "TB", "kb": "KB",
    "hr": "hours", "min": "minutes", "sec": "seconds", "day": "days",
    "mph": "mph", "kph": "kph",
}


def convert(args: str) -> str:
    """Convert units. Usage: convert 100 c to f"""
    parts = args.lower().strip().split()
    if len(parts) < 4 or parts[2] != "to":
        # Show available conversions
        lines = ["Usage: convert <value> <from> to <to>", "", "Available conversions:"]
        cats = {"Temperature": ["c_to_f", "f_to_c", "c_to_k", "k_to_c"],
                "Distance": ["mi_to_km", "km_to_mi", "ft_to_m", "m_to_ft", "in_to_cm", "cm_to_in"],
                "Weight": ["lb_to_kg", "kg_to_lb", "oz_to_g", "g_to_oz"],
                "Data": ["gb_to_mb", "mb_to_gb", "tb_to_gb", "gb_to_tb"],
                "Time": ["hr_to_min", "min_to_hr", "day_to_hr", "hr_to_day"],
                "Speed": ["mph_to_kph", "kph_to_mph"]}
        for cat, keys in cats.items():
            examples = [k.replace("_to_", " -> ") for k in keys]
            lines.append(f"  {cat}: {', '.join(examples)}")
        lines.append("\n  Example: convert 100 f to c")
        return "\n".join(lines)

    try:
        value = float(parts[0])
    except ValueError:
        return f"Invalid number: {parts[0]}"

    from_unit = parts[1]
    to_unit = parts[3]
    key = f"{from_unit}_to_{to_unit}"

    if key not in CONVERSIONS:
        return f"Unknown conversion: {from_unit} -> {to_unit}"

    result = CONVERSIONS[key](value)
    from_name = UNIT_NAMES.get(from_unit, from_unit)
    to_name = UNIT_NAMES.get(to_unit, to_unit)
    return f"  {value:g} {from_name} = {result:.4g} {to_name}"


# ── Base64 / URL Encode/Decode ───────────────────────────

def encode_decode(args: str) -> str:
    """Encode or decode text. Usage: encode base64 <text> / decode url <text>"""
    import base64
    import urllib.parse

    parts = args.split(None, 2) if args else []
    if len(parts) < 2:
        return ("Usage:\n"
                "  encode base64 <text>    Encode to base64\n"
                "  decode base64 <text>    Decode from base64\n"
                "  encode url <text>       URL encode\n"
                "  decode url <text>       URL decode\n"
                "  encode hex <text>       Hex encode\n"
                "  decode hex <text>       Hex decode")

    action = "encode" if "encode" in args.split()[0].lower() else "decode"
    fmt = parts[0].lower() if parts[0].lower() in ("base64", "b64", "url", "hex") else parts[1].lower()
    # Get the text part
    text_start = args.lower().find(fmt) + len(fmt)
    text = args[text_start:].strip()
    if not text and len(parts) > 2:
        text = parts[2]

    try:
        if fmt in ("base64", "b64"):
            if action == "encode":
                result = base64.b64encode(text.encode()).decode()
            else:
                result = base64.b64decode(text.encode()).decode()
        elif fmt == "url":
            if action == "encode":
                result = urllib.parse.quote(text)
            else:
                result = urllib.parse.unquote(text)
        elif fmt == "hex":
            if action == "encode":
                result = text.encode().hex()
            else:
                result = bytes.fromhex(text).decode()
        else:
            return f"Unknown format: {fmt}. Use: base64, url, hex"
        return f"  {result}"
    except Exception as e:
        return f"Error: {e}"


# ── JSON Pretty Print / Validate ─────────────────────────

def json_tool(args: str) -> str:
    """Pretty-print or validate JSON."""
    if not args:
        return "Usage: json <file.json> or json validate <file.json>"

    parts = args.split(None, 1)
    validate_only = parts[0].lower() == "validate"
    file_path = parts[1] if validate_only and len(parts) > 1 else parts[0]

    path = Path(file_path).expanduser().resolve()

    # If it's a file
    if path.exists() and path.is_file():
        try:
            raw = path.read_text(encoding="utf-8")
            data = json.loads(raw)
            if validate_only:
                return f"  Valid JSON! ({len(raw)} bytes, {type(data).__name__})"
            pretty = json.dumps(data, indent=2, ensure_ascii=False)
            if len(pretty) > 5000:
                return pretty[:5000] + f"\n\n  ... truncated ({len(pretty)} chars total)"
            return pretty
        except json.JSONDecodeError as e:
            return f"  Invalid JSON: {e}"
        except Exception as e:
            return f"  Error: {e}"

    # Maybe it's raw JSON text
    try:
        data = json.loads(args)
        return json.dumps(data, indent=2, ensure_ascii=False)
    except json.JSONDecodeError:
        return f"  Not a valid JSON file or string: {file_path}"


# ── CSV Viewer ───────────────────────────────────────────

def csv_view(args: str) -> str:
    """Quick CSV viewer. Shows first N rows and column info."""
    import csv as csv_mod

    parts = args.split() if args else []
    if not parts:
        return "Usage: csv <file.csv> [rows]"

    file_path = parts[0]
    max_rows = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 10

    path = Path(file_path).expanduser().resolve()
    if not path.exists():
        return f"Not found: {path}"

    try:
        with open(path, "r", encoding="utf-8", errors="replace", newline="") as f:
            reader = csv_mod.reader(f)
            rows = []
            for i, row in enumerate(reader):
                rows.append(row)
                if i >= max_rows + 1:  # +1 for header
                    break

        if not rows:
            return "Empty CSV file."

        header = rows[0]
        data_rows = rows[1:]

        # Calculate column widths
        widths = [len(h) for h in header]
        for row in data_rows:
            for i, cell in enumerate(row):
                if i < len(widths):
                    widths[i] = max(widths[i], min(len(cell), 30))

        # Format output
        lines = [f"File: {path.name} ({len(header)} columns)\n"]

        # Header
        hdr = "  ".join(h[:30].ljust(widths[i]) for i, h in enumerate(header))
        lines.append(f"  {hdr}")
        lines.append(f"  {'  '.join('-' * w for w in widths)}")

        # Data
        for row in data_rows:
            cells = []
            for i, cell in enumerate(row):
                if i < len(widths):
                    cells.append(cell[:30].ljust(widths[i]))
            lines.append(f"  {'  '.join(cells)}")

        # Count total rows
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                total = sum(1 for _ in f) - 1  # minus header
            lines.append(f"\n  Showing {len(data_rows)} of {total} rows")
        except Exception:
            pass

        return "\n".join(lines)
    except Exception as e:
        return f"Error reading CSV: {e}"


# ── Simple HTTP File Server ──────────────────────────────

def serve_files(args: str = "") -> str:
    """Start a simple HTTP file server."""
    import http.server
    import threading

    parts = args.split() if args else []
    port = 8080
    directory = "."
    for p in parts:
        if p.isdigit():
            port = int(p)
        else:
            directory = p

    directory = str(Path(directory).expanduser().resolve())

    try:
        handler = lambda *a, **kw: http.server.SimpleHTTPRequestHandler(*a, directory=directory, **kw)
        server = http.server.HTTPServer(("", port), handler)
        print(f"  Serving {directory}")
        print(f"  URL: http://localhost:{port}")
        print(f"  Press Ctrl+C to stop.\n")
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
        return "\n  Server stopped."
    except OSError as e:
        return f"  Server error: {e} (port {port} might be in use)"


# ── Open Ports / Listening Services ──────────────────────

def show_ports() -> str:
    """Show listening ports and their processes."""
    import psutil

    connections = psutil.net_connections(kind="inet")
    listening = [c for c in connections if c.status == "LISTEN"]

    if not listening:
        return "  No listening ports found."

    # Map PID to process name
    pid_names = {}
    for p in psutil.process_iter(["pid", "name"]):
        try:
            pid_names[p.info["pid"]] = p.info["name"]
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    lines = [f"  {'Port':>6s}  {'Proto':5s}  {'Address':20s}  {'PID':>7s}  {'Process'}"]
    lines.append(f"  {'-'*65}")

    seen = set()
    for c in sorted(listening, key=lambda x: x.laddr.port):
        addr = f"{c.laddr.ip}:{c.laddr.port}"
        if addr in seen:
            continue
        seen.add(addr)
        pname = pid_names.get(c.pid, "?")
        lines.append(f"  {c.laddr.port:>6d}  {'TCP':5s}  {addr:20s}  {c.pid or 0:>7d}  {pname}")

    return "\n".join(lines)


# ── File Comparison (line-by-line) ───────────────────────

def compare_files(path_a: str, path_b: str) -> str:
    """Compare two files line by line."""
    a = Path(path_a).expanduser().resolve()
    b = Path(path_b).expanduser().resolve()
    if not a.is_file():
        return f"Not a file: {a}"
    if not b.is_file():
        return f"Not a file: {b}"

    try:
        lines_a = a.read_text(encoding="utf-8", errors="replace").splitlines()
        lines_b = b.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception as e:
        return f"Error reading files: {e}"

    max_lines = max(len(lines_a), len(lines_b))
    diffs = []
    same = 0

    for i in range(max_lines):
        la = lines_a[i] if i < len(lines_a) else None
        lb = lines_b[i] if i < len(lines_b) else None
        if la == lb:
            same += 1
        else:
            if len(diffs) < 50:
                diffs.append((i + 1, la, lb))

    if not diffs:
        return f"  Files are identical ({same} lines)"

    lines = [f"Comparing: {a.name} vs {b.name}", ""]
    for linenum, la, lb in diffs:
        lines.append(f"  Line {linenum}:")
        if la is not None:
            lines.append(f"    - {la[:120]}")
        else:
            lines.append(f"    - (missing)")
        if lb is not None:
            lines.append(f"    + {lb[:120]}")
        else:
            lines.append(f"    + (missing)")

    total_diffs = max_lines - same
    lines.append(f"\n  {total_diffs} differences, {same} identical lines")
    if total_diffs > 50:
        lines.append(f"  (showing first 50)")
    return "\n".join(lines)


# ── Word / Line / Char Counter ───────────────────────────

def count_file(path_str: str) -> str:
    """Count lines, words, characters in a file (like wc)."""
    path = Path(path_str).expanduser().resolve()
    if not path.is_file():
        return f"Not a file: {path}"

    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return f"Error: {e}"

    line_count = len(text.splitlines())
    word_count = len(text.split())
    char_count = len(text)
    byte_count = path.stat().st_size

    return (f"  File: {path.name}\n"
            f"  Lines:      {line_count:,}\n"
            f"  Words:      {word_count:,}\n"
            f"  Characters: {char_count:,}\n"
            f"  Bytes:      {byte_count:,}")


# ── Date / Time Tool ────────────────────────────────────

def date_tool(args: str = "") -> str:
    """Show date/time info, calculate date differences."""
    from datetime import datetime, timedelta

    now = datetime.now()
    if not args:
        lines = [
            f"  Local:      {now.strftime('%Y-%m-%d %H:%M:%S')}",
            f"  Date:       {now.strftime('%A, %B %d, %Y')}",
            f"  Time:       {now.strftime('%I:%M:%S %p')}",
            f"  ISO:        {now.isoformat()}",
            f"  Unix:       {int(now.timestamp())}",
            f"  Week:       {now.strftime('Week %W of %Y')}",
            f"  Day of year: {now.strftime('%j')}/365",
        ]
        return "\n".join(lines)

    sub = args.strip().lower()

    # Unix timestamp conversion
    if sub.isdigit() and len(sub) >= 10:
        try:
            dt = datetime.fromtimestamp(int(sub))
            return f"  {sub} = {dt.strftime('%Y-%m-%d %H:%M:%S')}"
        except (ValueError, OSError):
            pass

    # "X days ago" / "in X days"
    if "ago" in sub or "from now" in sub:
        try:
            num = int(re.search(r'\d+', sub).group())
            if "day" in sub:
                delta = timedelta(days=num)
            elif "hour" in sub:
                delta = timedelta(hours=num)
            elif "week" in sub:
                delta = timedelta(weeks=num)
            elif "month" in sub:
                delta = timedelta(days=num * 30)
            else:
                delta = timedelta(days=num)

            if "ago" in sub:
                result = now - delta
            else:
                result = now + delta
            return f"  {result.strftime('%Y-%m-%d %H:%M:%S')} ({result.strftime('%A')})"
        except (AttributeError, ValueError):
            pass

    # Days until a date
    try:
        for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m-%d-%Y", "%B %d %Y", "%b %d %Y"):
            try:
                target = datetime.strptime(sub, fmt)
                if target.year < 2000:
                    target = target.replace(year=now.year)
                diff = (target - now).days
                direction = "from now" if diff >= 0 else "ago"
                return f"  {target.strftime('%Y-%m-%d')} is {abs(diff)} days {direction}"
            except ValueError:
                continue
    except Exception:
        pass

    return f"  Now: {now.strftime('%Y-%m-%d %H:%M:%S')}\n  Could not parse: {args}"


# ── Extract Emails / URLs / IPs from Text ────────────────

def extract_patterns(path_str: str, pattern_type: str = "all") -> str:
    """Extract emails, URLs, or IPs from a file."""
    path = Path(path_str).expanduser().resolve()
    if not path.is_file():
        return f"Not a file: {path}"

    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return f"Error: {e}"

    results = {}

    if pattern_type in ("all", "email", "emails"):
        emails = set(re.findall(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', text))
        if emails:
            results["Emails"] = sorted(emails)

    if pattern_type in ("all", "url", "urls"):
        urls = set(re.findall(r'https?://[^\s<>"{}|\\^`\[\]]+', text))
        if urls:
            results["URLs"] = sorted(urls)

    if pattern_type in ("all", "ip", "ips"):
        ips = set(re.findall(r'\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b', text))
        if ips:
            results["IPs"] = sorted(ips)

    if pattern_type in ("all", "phone", "phones"):
        phones = set(re.findall(r'[\+]?[(]?[0-9]{3}[)]?[-\s.]?[0-9]{3}[-\s.]?[0-9]{4,6}', text))
        if phones:
            results["Phones"] = sorted(phones)

    if not results:
        return f"  No patterns found in {path.name}"

    lines = [f"Extracted from {path.name}:\n"]
    for category, items in results.items():
        lines.append(f"  {category} ({len(items)}):")
        for item in items[:30]:
            lines.append(f"    {item}")
        if len(items) > 30:
            lines.append(f"    ... and {len(items)-30} more")
    return "\n".join(lines)


# ── Battery Status ───────────────────────────────────────

def battery_status() -> str:
    """Show battery status (laptops)."""
    import psutil
    bat = psutil.sensors_battery()
    if bat is None:
        return "  No battery detected (desktop PC)."

    pct = bat.percent
    plugged = "Plugged in" if bat.power_plugged else "On battery"
    bar_len = int(pct / 5)
    bar = "#" * bar_len + "." * (20 - bar_len)

    lines = [
        f"  Battery: {pct}% [{bar}]",
        f"  Status:  {plugged}",
    ]
    if bat.secsleft > 0 and not bat.power_plugged:
        hrs = bat.secsleft // 3600
        mins = (bat.secsleft % 3600) // 60
        lines.append(f"  Remaining: {hrs}h {mins}m")

    if pct < 20 and not bat.power_plugged:
        lines.append(f"\n  WARNING: Low battery!")

    return "\n".join(lines)


# ── Lorem Ipsum Generator ───────────────────────────────

_LOREM_WORDS = (
    "lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod tempor "
    "incididunt ut labore et dolore magna aliqua ut enim ad minim veniam quis nostrud "
    "exercitation ullamco laboris nisi ut aliquip ex ea commodo consequat duis aute "
    "irure dolor in reprehenderit in voluptate velit esse cillum dolore eu fugiat nulla "
    "pariatur excepteur sint occaecat cupidatat non proident sunt in culpa qui officia "
    "deserunt mollit anim id est laborum"
).split()


def lorem(args: str = "") -> str:
    """Generate lorem ipsum text."""
    parts = args.strip().split()
    count = 1
    unit = "paragraph"
    for p in parts:
        if p.isdigit():
            count = min(int(p), 20)
        elif p in ("word", "words", "w"):
            unit = "words"
        elif p in ("sentence", "sentences", "s"):
            unit = "sentences"
        elif p in ("paragraph", "paragraphs", "p"):
            unit = "paragraph"

    if unit == "words":
        words = []
        while len(words) < count:
            words.extend(_LOREM_WORDS)
        return " ".join(words[:count]).capitalize() + "."

    if unit == "sentences":
        sentences = []
        for _ in range(count):
            length = random.randint(8, 16)
            words = [random.choice(_LOREM_WORDS) for _ in range(length)]
            words[0] = words[0].capitalize()
            sentences.append(" ".join(words) + ".")
        return " ".join(sentences)

    # Paragraphs
    paragraphs = []
    for _ in range(count):
        sents = []
        for _ in range(random.randint(3, 6)):
            length = random.randint(8, 16)
            words = [random.choice(_LOREM_WORDS) for _ in range(length)]
            words[0] = words[0].capitalize()
            sents.append(" ".join(words) + ".")
        paragraphs.append(" ".join(sents))
    return "\n\n".join(paragraphs)


# ── Color Converter ──────────────────────────────────────

def color_convert(args: str) -> str:
    """Convert between color formats."""
    text = args.strip()
    if not text:
        return ("Usage:\n"
                "  color #ff5500          Hex to RGB\n"
                "  color 255 85 0         RGB to Hex\n"
                "  color random           Random color")

    if text == "random":
        r, g, b = random.randint(0, 255), random.randint(0, 255), random.randint(0, 255)
        return f"  RGB: ({r}, {g}, {b})\n  Hex: #{r:02x}{g:02x}{b:02x}"

    # Hex to RGB
    hex_match = re.match(r'^#?([0-9a-fA-F]{6})$', text)
    if hex_match:
        h = hex_match.group(1)
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return f"  Hex: #{h.lower()}\n  RGB: ({r}, {g}, {b})\n  HSL: {_rgb_to_hsl(r, g, b)}"

    # RGB to Hex
    rgb_match = re.match(r'^(\d{1,3})\s+(\d{1,3})\s+(\d{1,3})$', text)
    if rgb_match:
        r, g, b = int(rgb_match.group(1)), int(rgb_match.group(2)), int(rgb_match.group(3))
        if all(0 <= x <= 255 for x in (r, g, b)):
            return f"  RGB: ({r}, {g}, {b})\n  Hex: #{r:02x}{g:02x}{b:02x}\n  HSL: {_rgb_to_hsl(r, g, b)}"
        return "  RGB values must be 0-255"

    return f"  Could not parse color: {text}"


def _rgb_to_hsl(r, g, b):
    r, g, b = r / 255, g / 255, b / 255
    mx, mn = max(r, g, b), min(r, g, b)
    l = (mx + mn) / 2
    if mx == mn:
        h = s = 0
    else:
        d = mx - mn
        s = d / (2 - mx - mn) if l > 0.5 else d / (mx + mn)
        if mx == r:
            h = (g - b) / d + (6 if g < b else 0)
        elif mx == g:
            h = (b - r) / d + 2
        else:
            h = (r - g) / d + 4
        h /= 6
    return f"hsl({h*360:.0f}, {s*100:.0f}%, {l*100:.0f}%)"


# ── Cheat Sheets ─────────────────────────────────────────

CHEAT_SHEETS = {
    "git": """Git Cheat Sheet:
  git init                      Initialize repo
  git clone <url>               Clone repo
  git add .                     Stage all changes
  git commit -m "msg"           Commit
  git push                      Push to remote
  git pull                      Pull from remote
  git branch <name>             Create branch
  git checkout <branch>         Switch branch
  git checkout -b <branch>      Create + switch
  git merge <branch>            Merge branch
  git log --oneline             Compact log
  git diff                      Show changes
  git stash / git stash pop     Stash changes
  git reset --soft HEAD~1       Undo last commit (keep changes)
  git remote -v                 Show remotes""",

    "python": """Python Cheat Sheet:
  python -m venv venv           Create virtual env
  source venv/bin/activate      Activate (Linux/Mac)
  venv\\Scripts\\activate         Activate (Windows)
  pip install <pkg>             Install package
  pip freeze > requirements.txt Save dependencies
  pip install -r requirements.txt  Install from file
  python -m pytest              Run tests
  python -m http.server 8000    Quick HTTP server
  python -c "code"              Run one-liner
  python -i script.py           Interactive after script
  f"Hello {name}"               F-strings
  [x for x in range(10)]        List comprehension
  with open("f") as f:          Context manager
  if __name__ == "__main__":    Entry point""",

    "bash": """Bash Cheat Sheet:
  ls -la                        List all files
  cd / pwd                      Change / print directory
  cp -r src dst                 Copy recursive
  mv old new                    Move / rename
  rm -rf dir                    Delete recursive (careful!)
  find . -name "*.py"           Find files
  grep -r "text" .              Search in files
  cat / head / tail             View file contents
  chmod +x script.sh            Make executable
  echo $PATH                    Show variable
  export VAR=value              Set variable
  cmd1 | cmd2                   Pipe
  cmd > file                    Redirect output
  cmd >> file                   Append output
  cmd &                         Run in background""",

    "docker": """Docker Cheat Sheet:
  docker build -t name .        Build image
  docker run -p 8080:80 name    Run container
  docker ps                     List running
  docker ps -a                  List all
  docker stop <id>              Stop container
  docker rm <id>                Remove container
  docker images                 List images
  docker rmi <id>               Remove image
  docker-compose up -d          Start services
  docker-compose down           Stop services
  docker logs <id>              View logs
  docker exec -it <id> bash     Shell into container""",

    "vim": """Vim Cheat Sheet:
  i                             Insert mode
  Esc                           Normal mode
  :w                            Save
  :q                            Quit
  :wq                           Save and quit
  :q!                           Quit without saving
  dd                            Delete line
  yy                            Copy line
  p                             Paste
  u                             Undo
  Ctrl+r                        Redo
  /text                         Search
  n / N                         Next / prev match
  :%s/old/new/g                 Replace all
  :set number                   Show line numbers""",

    "regex": """Regex Cheat Sheet:
  .                             Any character
  \\d \\w \\s                      Digit, word char, whitespace
  [abc]                         Character class
  [^abc]                        Not in class
  ^                             Start of string
  $                             End of string
  *                             0 or more
  +                             1 or more
  ?                             0 or 1
  {n}                           Exactly n
  {n,m}                         n to m
  (group)                       Capture group
  a|b                           Or
  (?:group)                     Non-capture group
  (?=look)                      Lookahead
  \\b                            Word boundary""",
}


def cheat(topic: str = "") -> str:
    """Show a cheat sheet."""
    topic = topic.strip().lower()
    if not topic or topic not in CHEAT_SHEETS:
        available = ", ".join(sorted(CHEAT_SHEETS.keys()))
        return f"Available cheat sheets: {available}\n  Usage: cheat <topic>"
    return CHEAT_SHEETS[topic]


# ── System Benchmark ─────────────────────────────────────

def benchmark() -> str:
    """Quick system benchmark (CPU, disk, memory)."""
    lines = ["System Benchmark:\n"]

    # CPU benchmark: calculate primes
    print("  Running CPU benchmark...")
    start = time.time()
    count = 0
    for n in range(2, 100000):
        is_prime = True
        for i in range(2, int(n**0.5) + 1):
            if n % i == 0:
                is_prime = False
                break
        if is_prime:
            count += 1
    cpu_time = time.time() - start
    lines.append(f"  CPU:    {cpu_time:.2f}s (found {count} primes under 100k)")
    if cpu_time < 0.5:
        lines.append(f"          Rating: EXCELLENT")
    elif cpu_time < 1.0:
        lines.append(f"          Rating: GOOD")
    elif cpu_time < 2.0:
        lines.append(f"          Rating: FAIR")
    else:
        lines.append(f"          Rating: SLOW")

    # Memory benchmark: allocate and fill
    print("  Running memory benchmark...")
    start = time.time()
    data = bytearray(50 * 1024 * 1024)  # 50MB
    for i in range(0, len(data), 4096):
        data[i] = 0xFF
    mem_time = time.time() - start
    del data
    lines.append(f"\n  Memory: {mem_time:.2f}s (50MB alloc+fill)")
    speed_mbps = 50 / mem_time if mem_time > 0 else 0
    lines.append(f"          {speed_mbps:.0f} MB/s")

    # Disk benchmark: write + read temp file
    print("  Running disk benchmark...")
    temp_file = Path(os.environ.get("TEMP", "/tmp")) / "hail_bench.tmp"
    test_data = os.urandom(10 * 1024 * 1024)  # 10MB

    start = time.time()
    temp_file.write_bytes(test_data)
    write_time = time.time() - start

    start = time.time()
    _ = temp_file.read_bytes()
    read_time = time.time() - start

    try:
        temp_file.unlink()
    except Exception:
        pass

    write_speed = 10 / write_time if write_time > 0 else 0
    read_speed = 10 / read_time if read_time > 0 else 0
    lines.append(f"\n  Disk:   Write {write_speed:.0f} MB/s | Read {read_speed:.0f} MB/s")

    lines.append(f"\n  Total benchmark time: {cpu_time + mem_time + write_time + read_time:.1f}s")
    return "\n".join(lines)


# ── Speed Test (basic) ───────────────────────────────────

def speedtest() -> str:
    """Basic internet speed test by downloading a test file."""
    import urllib.request

    lines = ["Internet Speed Test:\n"]

    # Latency
    import socket
    try:
        start = time.time()
        socket.create_connection(("8.8.8.8", 53), timeout=5).close()
        latency = (time.time() - start) * 1000
        lines.append(f"  Latency: {latency:.0f}ms")
    except OSError:
        lines.append("  Latency: FAILED (no connection)")
        return "\n".join(lines)

    # Download speed (use a small file for quick test)
    print("  Testing download speed...")
    test_urls = [
        ("https://speed.cloudflare.com/__down?bytes=1000000", 1_000_000),
        ("https://www.google.com/images/branding/googlelogo/2x/googlelogo_color_272x92dp.png", 13504),
    ]

    for url, expected_size in test_urls:
        try:
            start = time.time()
            req = urllib.request.Request(url)
            req.add_header("User-Agent", "HAIL/1.0")
            data = urllib.request.urlopen(req, timeout=10).read()
            elapsed = time.time() - start
            size_mb = len(data) / 1024 / 1024
            speed = size_mb / elapsed if elapsed > 0 else 0
            lines.append(f"  Download: {speed:.2f} MB/s ({_format_size(len(data))} in {elapsed:.1f}s)")
            break
        except Exception:
            continue
    else:
        lines.append("  Download: Could not test")

    return "\n".join(lines)


# ── WiFi Info (Windows) ──────────────────────────────────

def wifi_info() -> str:
    """Show WiFi connection info (Windows)."""
    lines = ["WiFi Info:\n"]

    try:
        result = subprocess.run(
            ["netsh", "wlan", "show", "interfaces"],
            capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0:
            for line in result.stdout.splitlines():
                line = line.strip()
                if any(k in line for k in ["SSID", "Signal", "Radio type",
                                            "Channel", "Authentication", "Band"]):
                    if "BSSID" not in line:  # Skip BSSID (MAC)
                        lines.append(f"  {line}")
        else:
            lines.append("  WiFi interface not found")
    except FileNotFoundError:
        lines.append("  netsh not available (not Windows?)")
    except Exception as e:
        lines.append(f"  Error: {e}")

    return "\n".join(lines)


# ── Clipboard Tool ───────────────────────────────────────

def clipboard(args: str = "") -> str:
    """Show or set clipboard contents (Windows)."""
    if not args or args.strip() == "show":
        try:
            result = subprocess.run(
                ["powershell", "-command", "Get-Clipboard"],
                capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0:
                content = result.stdout.strip()
                if content:
                    return f"  Clipboard ({len(content)} chars):\n  {content[:500]}"
                return "  Clipboard is empty."
            return "  Could not read clipboard."
        except Exception as e:
            return f"  Error: {e}"
    else:
        # Set clipboard
        try:
            proc = subprocess.Popen(
                ["powershell", "-command", "Set-Clipboard", "-Value", args],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            proc.wait(timeout=5)
            return f"  Copied to clipboard ({len(args)} chars)"
        except Exception as e:
            return f"  Error: {e}"


# ── File Age ─────────────────────────────────────────────

def file_age(path_str: str) -> str:
    """Show how old a file is."""
    path = Path(path_str).expanduser().resolve()
    if not path.exists():
        return f"Not found: {path}"

    stat = path.stat()
    now = time.time()

    def format_age(seconds):
        if seconds < 60:
            return f"{seconds:.0f} seconds"
        elif seconds < 3600:
            return f"{seconds/60:.1f} minutes"
        elif seconds < 86400:
            return f"{seconds/3600:.1f} hours"
        elif seconds < 86400 * 30:
            return f"{seconds/86400:.1f} days"
        elif seconds < 86400 * 365:
            return f"{seconds/86400/30:.1f} months"
        else:
            return f"{seconds/86400/365:.1f} years"

    created = now - stat.st_ctime
    modified = now - stat.st_mtime
    accessed = now - stat.st_atime

    lines = [
        f"  File: {path.name}",
        f"  Created:  {format_age(created)} ago  ({time.strftime('%Y-%m-%d %H:%M', time.localtime(stat.st_ctime))})",
        f"  Modified: {format_age(modified)} ago  ({time.strftime('%Y-%m-%d %H:%M', time.localtime(stat.st_mtime))})",
        f"  Accessed: {format_age(accessed)} ago  ({time.strftime('%Y-%m-%d %H:%M', time.localtime(stat.st_atime))})",
        f"  Size: {_format_size(stat.st_size)}",
    ]
    return "\n".join(lines)


# ── String Tools ─────────────────────────────────────────

def string_tool(args: str) -> str:
    """String manipulation tools."""
    parts = args.split(None, 1) if args else []
    if len(parts) < 2:
        return ("Usage:\n"
                "  string upper <text>     UPPERCASE\n"
                "  string lower <text>     lowercase\n"
                "  string title <text>     Title Case\n"
                "  string reverse <text>   esreveR\n"
                "  string length <text>    Character count\n"
                "  string words <text>     Word count\n"
                "  string slug <text>      url-safe-slug\n"
                "  string camel <text>     camelCase\n"
                "  string snake <text>     snake_case")

    cmd = parts[0].lower()
    text = parts[1]

    if cmd == "upper":
        return f"  {text.upper()}"
    elif cmd == "lower":
        return f"  {text.lower()}"
    elif cmd == "title":
        return f"  {text.title()}"
    elif cmd == "reverse":
        return f"  {text[::-1]}"
    elif cmd == "length" or cmd == "len":
        return f"  {len(text)} characters, {len(text.split())} words"
    elif cmd == "words":
        return f"  {len(text.split())} words"
    elif cmd == "slug":
        slug = re.sub(r'[^a-zA-Z0-9]+', '-', text.lower()).strip('-')
        return f"  {slug}"
    elif cmd == "camel":
        words = re.split(r'[\s_-]+', text)
        return f"  {words[0].lower() + ''.join(w.capitalize() for w in words[1:])}"
    elif cmd == "snake":
        snake = re.sub(r'[\s-]+', '_', text.lower())
        snake = re.sub(r'[^a-z0-9_]', '', snake)
        return f"  {snake}"
    else:
        return f"  Unknown: {cmd}"
