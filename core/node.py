"""
Fractal Node — The Core Unit of HAIL

Every HAIL instance is a Node. A node on a Raspberry Pi and a node on
a 8-GPU server run the same code — the Node introspects its hardware
and adapts its capabilities accordingly.

This is the central orchestrator that ties together:
  hardware → config → scheduler → memory → intelligence → agents
"""

from __future__ import annotations

import asyncio
import logging
import signal
import sys
import time
import uuid
from pathlib import Path
from typing import Optional

from hail.core.config import HAILConfig
from hail.core.hardware import HardwareMonitor, detect_hardware, ComputeTier
from hail.core.scheduler import Scheduler

logger = logging.getLogger("hail")


class Node:
    """
    A single HAIL node. Fractal: behaves the same at every scale.
    """

    def __init__(self, config: Optional[HAILConfig] = None):
        self.node_id = uuid.uuid4().hex[:16]
        self.config = config or HAILConfig.load()
        self.config.ensure_dirs()
        self.config.apply_env_overrides()

        # Core subsystems (initialized lazily for minimal footprint)
        self._hw_monitor = HardwareMonitor(interval_seconds=15.0)
        self._scheduler = Scheduler(self._hw_monitor)
        self._memory = None       # Lazy: hail.memory
        self._intelligence = None  # Lazy: hail.intelligence
        self._agents = None       # Lazy: hail.agents
        self._network = None      # Lazy: hail.network
        self._plugins = None      # Lazy: hail.plugins
        self._safety = None       # Lazy: hail.safety

        self._os_control = None   # Lazy: hail.core.os_control
        self._evolution = None    # Lazy: hail.core.evolution
        self._history = None      # Lazy: hail.core.history
        self._goals = None        # Lazy: hail.core.goals

        self._started = False
        self._start_time = 0.0

    # ── Properties ──────────────────────────────────────────────

    @property
    def hw(self):
        return self._hw_monitor

    @property
    def profile(self):
        return self._hw_monitor.profile

    @property
    def tier(self) -> ComputeTier:
        return self.profile.tier

    @property
    def scheduler(self) -> Scheduler:
        return self._scheduler

    @property
    def uptime(self) -> float:
        return time.time() - self._start_time if self._started else 0.0

    # ── Lazy subsystem access ───────────────────────────────────

    @property
    def memory(self):
        if self._memory is None:
            from hail.memory import MemorySystem
            self._memory = MemorySystem(self.config, self.profile)
        return self._memory

    @property
    def intelligence(self):
        if self._intelligence is None:
            from hail.intelligence.engine import IntelligenceEngine
            self._intelligence = IntelligenceEngine(self.config, self._hw_monitor)
        return self._intelligence

    @property
    def agents(self):
        if self._agents is None:
            from hail.agents import AgentPool
            self._agents = AgentPool(self)
        return self._agents

    @property
    def network(self):
        if self._network is None:
            from hail.network.peer import PeerNetwork
            self._network = PeerNetwork(self)
        return self._network

    @property
    def plugins(self):
        if self._plugins is None:
            from hail.plugins.manager import PluginManager
            self._plugins = PluginManager(self)
        return self._plugins

    @property
    def safety(self):
        if self._safety is None:
            from hail.safety.permissions import PermissionManager
            self._safety = PermissionManager(self.config.safety)
        return self._safety

    @property
    def os_control(self):
        if self._os_control is None:
            from hail.core.os_control import OSControl
            self._os_control = OSControl()
        return self._os_control

    @property
    def evolution(self):
        if self._evolution is None:
            from hail.core.evolution import EvolutionEngine
            self._evolution = EvolutionEngine(self)
        return self._evolution

    @property
    def history(self):
        if self._history is None:
            from hail.core.history import TaskHistory
            self._history = TaskHistory(str(self.config.home_path / "history"))
        return self._history

    @property
    def goals(self):
        if self._goals is None:
            from hail.core.goals import GoalEngine
            self._goals = GoalEngine(self)
        return self._goals

    # ── Lifecycle ───────────────────────────────────────────────

    async def start(self):
        """Boot the node."""
        self._start_time = time.time()
        self._started = True

        # Start hardware monitoring
        self._hw_monitor.start()
        profile = self._hw_monitor.profile

        logger.info(f"HAIL Node {self.node_id} starting")
        logger.info(f"  Tier: {profile.tier.name}")
        logger.info(f"  CPU: {profile.cpu_cores_physical}C/{profile.cpu_cores_logical}T @ {profile.cpu_freq_mhz:.0f}MHz")
        logger.info(f"  RAM: {profile.ram_total_mb}MB total, {profile.ram_available_mb}MB available")
        if profile.gpu_available:
            for gpu in profile.gpus:
                logger.info(f"  GPU: {gpu.name} ({gpu.vram_total_mb}MB VRAM)")
        else:
            logger.info("  GPU: None detected (CPU-only mode)")
        logger.info(f"  Max model size: ~{profile.max_model_params_millions()}M params")
        logger.info(f"  Quantization: {profile.recommended_quantization()}")

        # Load plugins
        self.plugins.discover()

        # Start network if enabled
        if self.config.network.enabled:
            await self.network.start()

        logger.info("Node ready.")

    async def stop(self):
        """Graceful shutdown."""
        logger.info("Shutting down...")
        self._hw_monitor.stop()
        if self._network:
            await self._network.stop()
        if self._memory:
            self._memory.flush()
        self._started = False
        logger.info("Node stopped.")

    async def execute(self, goal: str) -> str:
        """
        High-level entry point: take a natural-language goal,
        plan it, execute it, return the result.
        """
        from hail.agents.base import TaskGoal
        return await self.agents.execute_goal(TaskGoal(description=goal))

    def status(self) -> dict:
        profile = self.profile
        return {
            "node_id": self.node_id,
            "tier": profile.tier.name,
            "uptime_seconds": round(self.uptime, 1),
            "ram_used_percent": round(
                (1 - profile.ram_available_mb / max(1, profile.ram_total_mb)) * 100, 1
            ),
            "cpu_percent": profile.cpu_percent,
            "gpu_available": profile.gpu_available,
            "scheduler": self._scheduler.status(),
        }
