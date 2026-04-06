"""
Task Scheduler & Resource Allocator

Assigns tasks to execution slots based on current hardware state.
Implements priority queues, resource budgets, and preemption.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, Callable, Coroutine, Optional
import heapq
import threading
import logging

from hail.core.hardware import HardwareMonitor, ComputeTier

logger = logging.getLogger(__name__)


class TaskPriority(Enum):
    CRITICAL = 0
    HIGH = 1
    NORMAL = 2
    LOW = 3
    BACKGROUND = 4


class TaskState(Enum):
    PENDING = auto()
    RUNNING = auto()
    PAUSED = auto()
    COMPLETED = auto()
    FAILED = auto()
    CANCELLED = auto()


@dataclass
class ResourceBudget:
    """How much resource a task is allowed to consume."""
    max_ram_mb: int = 512
    max_cpu_percent: float = 50.0
    max_time_seconds: float = 60.0
    requires_gpu: bool = False
    max_vram_mb: int = 0


@dataclass(order=True)
class Task:
    priority: int
    task_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12], compare=False)
    name: str = field(default="", compare=False)
    coroutine_factory: Any = field(default=None, compare=False, repr=False)
    budget: ResourceBudget = field(default_factory=ResourceBudget, compare=False)
    state: TaskState = field(default=TaskState.PENDING, compare=False)
    result: Any = field(default=None, compare=False, repr=False)
    error: Optional[str] = field(default=None, compare=False)
    created_at: float = field(default_factory=time.time, compare=False)
    started_at: float = field(default=0.0, compare=False)
    completed_at: float = field(default=0.0, compare=False)
    _future: Any = field(default=None, compare=False, repr=False)


class Scheduler:
    """
    Priority-based task scheduler with resource awareness.

    On low-end hardware, tasks run sequentially with strict budgets.
    On high-end hardware, tasks run concurrently with generous allocations.
    """

    def __init__(self, hw_monitor: HardwareMonitor):
        self._hw = hw_monitor
        self._queue: list[Task] = []
        self._active: dict[str, Task] = {}
        self._completed: list[Task] = []
        self._lock = threading.Lock()
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    @property
    def max_concurrent(self) -> int:
        tier = self._hw.profile.tier
        return {
            ComputeTier.MINIMAL: 1,
            ComputeTier.LOW: 2,
            ComputeTier.MEDIUM: 4,
            ComputeTier.HIGH: 8,
            ComputeTier.CLUSTER: 32,
        }.get(tier, 2)

    def submit(
        self,
        name: str,
        coro_factory: Callable[[], Coroutine],
        priority: TaskPriority = TaskPriority.NORMAL,
        budget: Optional[ResourceBudget] = None,
    ) -> Task:
        """Submit a task for execution. Returns the Task handle."""
        task = Task(
            priority=priority.value,
            name=name,
            coroutine_factory=coro_factory,
            budget=budget or self._default_budget(),
        )
        with self._lock:
            heapq.heappush(self._queue, task)
        logger.debug(f"Task submitted: {task.name} [{task.task_id}]")
        return task

    def _default_budget(self) -> ResourceBudget:
        profile = self._hw.profile
        return ResourceBudget(
            max_ram_mb=max(256, profile.ram_available_mb // 4),
            max_cpu_percent=min(80.0, 100.0 / max(1, len(self._active) + 1)),
            max_time_seconds=60.0,
            requires_gpu=False,
        )

    def _can_run(self, task: Task) -> bool:
        """Check if we have resources for this task."""
        if len(self._active) >= self.max_concurrent:
            return False
        profile = self._hw.profile
        if task.budget.requires_gpu and not profile.gpu_available:
            return False
        if task.budget.max_ram_mb > profile.ram_available_mb * 0.8:
            return False
        return True

    async def run_loop(self):
        """Main scheduling loop. Call from an async context."""
        self._loop = asyncio.get_event_loop()
        while True:
            self._dispatch_ready()
            self._reap_finished()
            await asyncio.sleep(0.1)

    def _dispatch_ready(self):
        with self._lock:
            dispatchable = []
            remaining = []
            while self._queue:
                task = heapq.heappop(self._queue)
                if self._can_run(task):
                    dispatchable.append(task)
                else:
                    remaining.append(task)
            for t in remaining:
                heapq.heappush(self._queue, t)

        for task in dispatchable:
            self._start_task(task)

    def _start_task(self, task: Task):
        task.state = TaskState.RUNNING
        task.started_at = time.time()
        self._active[task.task_id] = task

        async def _wrapped():
            try:
                coro = task.coroutine_factory()
                result = await asyncio.wait_for(
                    coro, timeout=task.budget.max_time_seconds
                )
                task.result = result
                task.state = TaskState.COMPLETED
            except asyncio.TimeoutError:
                task.error = "Timeout exceeded"
                task.state = TaskState.FAILED
            except Exception as e:
                task.error = str(e)
                task.state = TaskState.FAILED
            finally:
                task.completed_at = time.time()

        if self._loop and self._loop.is_running():
            task._future = asyncio.ensure_future(_wrapped())
        else:
            task._future = asyncio.ensure_future(_wrapped())

    def _reap_finished(self):
        finished = [
            tid for tid, t in self._active.items()
            if t.state in (TaskState.COMPLETED, TaskState.FAILED, TaskState.CANCELLED)
        ]
        for tid in finished:
            task = self._active.pop(tid)
            self._completed.append(task)
            logger.debug(f"Task finished: {task.name} [{task.state.name}]")

    def cancel(self, task_id: str):
        with self._lock:
            # Check queue
            self._queue = [t for t in self._queue if t.task_id != task_id]
            heapq.heapify(self._queue)
        if task_id in self._active:
            task = self._active[task_id]
            if task._future and not task._future.done():
                task._future.cancel()
            task.state = TaskState.CANCELLED

    def status(self) -> dict:
        return {
            "queued": len(self._queue),
            "active": len(self._active),
            "completed": len(self._completed),
            "max_concurrent": self.max_concurrent,
            "tier": self._hw.profile.tier.name,
        }
