"""
Demo catalog -- Ready-to-run demos that showcase HAIL's capabilities.

Each demo is a self-contained Python script that HAIL writes, runs,
and shows to the user. No AI model needed -- these are baked in.
"""

from __future__ import annotations

import tempfile
import time
from pathlib import Path
from typing import Optional

from hail.agents.sandbox import Sandbox
from hail.core.live_log import LiveLog, Step


# ── Demo Scripts ────────────────────────────────────────────

DEMO_GAME = '''\
"""Snake Game -- Built by HAIL"""
import random

GRID = 15
snake = [(7, 7), (7, 6), (7, 5)]
direction = (0, 1)
food = (3, 10)
score = 0

def place_food():
    while True:
        pos = (random.randint(0, GRID-1), random.randint(0, GRID-1))
        if pos not in snake:
            return pos

def render():
    for y in range(GRID):
        row = ""
        for x in range(GRID):
            if (y, x) == snake[0]:
                row += "@ "
            elif (y, x) in snake:
                row += "# "
            elif (y, x) == food:
                row += "* "
            else:
                row += ". "
        print(row)

def step():
    global snake, food, score, direction
    head = snake[0]
    new_head = ((head[0] + direction[0]) % GRID, (head[1] + direction[1]) % GRID)

    if new_head in snake:
        return False

    snake.insert(0, new_head)
    if new_head == food:
        score += 1
        food = place_food()
    else:
        snake.pop()
    return True

# Simulate 20 moves with random turns
moves = [(0,1), (0,1), (1,0), (1,0), (0,-1), (0,1), (1,0), (-1,0),
         (0,1), (0,1), (1,0), (0,-1), (-1,0), (0,1), (1,0), (1,0),
         (0,-1), (-1,0), (0,1), (0,1)]

print("=== SNAKE GAME (Simulated 20 moves) ===\\n")
for i, move in enumerate(moves):
    direction = move
    alive = step()
    if not alive:
        print(f"\\nGame Over after {i+1} moves! Score: {score}")
        break

print(f"\\nFinal state (Score: {score}):")
render()
print(f"\\nSnake length: {len(snake)}")
print("\\nThis is a working Snake game engine!")
print("To make it interactive, HAIL can add keyboard input + real-time rendering.")
'''

DEMO_AUTOMATION = '''\
"""System Automation Demo -- Built by HAIL"""
import os
import platform
import time
from pathlib import Path
from datetime import datetime

print("=== HAIL AUTOMATION DEMO ===\\n")

# 1. System Info Report
print("[1/4] Generating system report...")
info = {
    "OS": f"{platform.system()} {platform.release()}",
    "Machine": platform.machine(),
    "Processor": platform.processor()[:50] or "Unknown",
    "Python": platform.python_version(),
    "User": os.environ.get("USERNAME", os.environ.get("USER", "unknown")),
    "Home": str(Path.home()),
    "Time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
}
for k, v in info.items():
    print(f"  {k:12s}: {v}")

# 2. Directory scanner
print("\\n[2/4] Scanning home directory...")
home = Path.home()
stats = {"files": 0, "dirs": 0, "total_size": 0}
try:
    for item in home.iterdir():
        try:
            if item.is_file():
                stats["files"] += 1
                stats["total_size"] += item.stat().st_size
            elif item.is_dir():
                stats["dirs"] += 1
        except (PermissionError, OSError):
            pass
except (PermissionError, OSError):
    pass
print(f"  Files: {stats['files']}")
print(f"  Folders: {stats['dirs']}")
print(f"  Total size: {stats['total_size'] / 1024 / 1024:.1f} MB")

# 3. Generate a report file
print("\\n[3/4] Writing report to temp file...")
report_path = Path(os.environ.get("TEMP", "/tmp")) / "hail_system_report.txt"
with open(report_path, "w") as f:
    f.write("HAIL System Report\\n")
    f.write(f"Generated: {datetime.now()}\\n\\n")
    for k, v in info.items():
        f.write(f"{k}: {v}\\n")
    f.write(f"\\nHome directory: {stats['files']} files, {stats['dirs']} folders\\n")
print(f"  Report saved to: {report_path}")

# 4. File type analysis
print("\\n[4/4] Analyzing file types in home directory...")
ext_counts = {}
try:
    for item in home.iterdir():
        if item.is_file():
            ext = item.suffix.lower() or "(no ext)"
            ext_counts[ext] = ext_counts.get(ext, 0) + 1
except (PermissionError, OSError):
    pass

top = sorted(ext_counts.items(), key=lambda x: x[1], reverse=True)[:10]
for ext, count in top:
    bar = "#" * min(count, 30)
    print(f"  {ext:10s} {count:3d} {bar}")

print("\\n=== AUTOMATION COMPLETE ===")
print("HAIL can automate tasks like this -- file management, reports, monitoring.")
'''

DEMO_CODING = '''\
"""Coding Demo -- Algorithms Built by HAIL"""
import time

print("=== HAIL CODING DEMO ===\\n")

# 1. Fibonacci with memoization
print("[1/3] Fibonacci with memoization")
memo = {}
def fib(n):
    if n in memo: return memo[n]
    if n <= 1: return n
    memo[n] = fib(n-1) + fib(n-2)
    return memo[n]

start = time.time()
results = [fib(i) for i in range(30)]
elapsed = time.time() - start
print(f"  fib(0..29) = {results[:10]}... {results[-1]}")
print(f"  Computed in {elapsed*1000:.2f}ms\\n")

# 2. Sorting algorithm comparison
print("[2/3] Sorting algorithm comparison")
import random
data = [random.randint(1, 10000) for _ in range(5000)]

def bubble_sort(arr):
    a = arr.copy()
    n = len(a)
    for i in range(min(n, 100)):  # limited for speed
        for j in range(n-i-1):
            if a[j] > a[j+1]:
                a[j], a[j+1] = a[j+1], a[j]
    return a

def quick_sort(arr):
    if len(arr) <= 1: return arr
    pivot = arr[len(arr)//2]
    left = [x for x in arr if x < pivot]
    mid = [x for x in arr if x == pivot]
    right = [x for x in arr if x > pivot]
    return quick_sort(left) + mid + quick_sort(right)

start = time.time()
bubble_sort(data)
bubble_time = time.time() - start

start = time.time()
quick_sort(data)
quick_time = time.time() - start

start = time.time()
sorted(data)
builtin_time = time.time() - start

print(f"  Bubble sort (100 passes): {bubble_time*1000:.1f}ms")
print(f"  Quick sort:               {quick_time*1000:.1f}ms")
print(f"  Python built-in:          {builtin_time*1000:.1f}ms")
print(f"  Quick sort is {bubble_time/max(quick_time, 0.0001):.0f}x faster than bubble sort\\n")

# 3. Data structures
print("[3/3] Data structure demo")

class Stack:
    def __init__(self): self._items = []
    def push(self, item): self._items.append(item)
    def pop(self): return self._items.pop() if self._items else None
    def peek(self): return self._items[-1] if self._items else None
    def size(self): return len(self._items)

class Queue:
    def __init__(self): self._items = []
    def enqueue(self, item): self._items.append(item)
    def dequeue(self): return self._items.pop(0) if self._items else None
    def size(self): return len(self._items)

stack = Stack()
for x in [1, 2, 3, 4, 5]:
    stack.push(x)
print(f"  Stack: pushed 1-5, peek={stack.peek()}, pop={stack.pop()}, size={stack.size()}")

queue = Queue()
for x in ["task_a", "task_b", "task_c"]:
    queue.enqueue(x)
print(f"  Queue: enqueued 3 tasks, dequeue={queue.dequeue()}, size={queue.size()}")

# Bonus: simple hash map
class HashMap:
    def __init__(self, size=16):
        self.size = size
        self.buckets = [[] for _ in range(size)]
    def _hash(self, key): return hash(key) % self.size
    def put(self, key, value):
        idx = self._hash(key)
        for i, (k, v) in enumerate(self.buckets[idx]):
            if k == key:
                self.buckets[idx][i] = (key, value)
                return
        self.buckets[idx].append((key, value))
    def get(self, key):
        idx = self._hash(key)
        for k, v in self.buckets[idx]:
            if k == key: return v
        return None

hm = HashMap()
hm.put("name", "HAIL")
hm.put("version", "0.3")
hm.put("type", "AI OS Layer")
print(f"  HashMap: get('name')={hm.get('name')}, get('type')={hm.get('type')}")

print("\\n=== CODING DEMO COMPLETE ===")
print("HAIL can generate, run, debug, and fix code like this automatically.")
'''


# ── Demo Registry ──────────────────────────────────────────

DEMOS = {
    "game": {
        "name": "Snake Game",
        "description": "A working Snake game engine with simulation",
        "code": DEMO_GAME,
        "filename": "snake_game.py",
    },
    "automation": {
        "name": "System Automation",
        "description": "System report, directory scan, file analysis",
        "code": DEMO_AUTOMATION,
        "filename": "automation_demo.py",
    },
    "coding": {
        "name": "Coding Algorithms",
        "description": "Fibonacci, sorting comparisons, data structures",
        "code": DEMO_CODING,
        "filename": "coding_demo.py",
    },
}


def list_demos() -> str:
    """Return a formatted list of available demos."""
    lines = ["Available demos:\n"]
    for key, demo in DEMOS.items():
        lines.append(f"  hail demo {key:12s}  {demo['description']}")
    lines.append(f"\n  hail demo all          Run all demos")
    return "\n".join(lines)


def run_demo(name: str, save_dir: Optional[str] = None) -> str:
    """
    Run a built-in demo. Returns output string.
    The demo is written to a sandbox, executed, and the output captured.
    """
    log = LiveLog.get()
    name_lower = name.lower().strip()

    if name_lower == "all":
        outputs = []
        for key in DEMOS:
            outputs.append(run_demo(key, save_dir))
        return "\n\n".join(outputs)

    demo = DEMOS.get(name_lower)
    if not demo:
        return f"Unknown demo: '{name}'\n{list_demos()}"

    log.build(f"Running demo: {demo['name']}")
    log.write(demo['filename'], f"({len(demo['code'].splitlines())} lines)")

    # Create sandbox and run
    sandbox = Sandbox(timeout_seconds=30)
    sandbox.write_file(demo['filename'], demo['code'])

    log.run(f"Executing {demo['filename']}...")
    result = sandbox.execute(demo['filename'])

    if result.success:
        log.ok(f"Demo complete!", f"({result.duration_seconds:.1f}s)")

        # Optionally save the script
        if save_dir:
            save_path = Path(save_dir) / demo['filename']
            save_path.write_text(demo['code'], encoding='utf-8')
            log.info(f"Script saved to {save_path}")

        sandbox.cleanup()
        return result.stdout
    else:
        log.error(f"Demo failed: {result.exception_msg}")
        sandbox.cleanup()
        return f"Demo error: {result.stderr}"
