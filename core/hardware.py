"""
Hardware Detection & Monitoring

Real-time detection of CPU, RAM, GPU, disk, and network capabilities.
Produces a HardwareProfile that the rest of the system uses to adapt.
"""

from __future__ import annotations

import os
import platform
import shutil
import time
import threading
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional

import psutil


class ComputeTier(Enum):
    """Discrete tiers that drive system-wide adaptation decisions."""
    MINIMAL = auto()   # <=4 GB RAM, no GPU — rule-based fallbacks only
    LOW = auto()       # 4-8 GB RAM, CPU — tiny quantized models
    MEDIUM = auto()    # 8-16 GB RAM, maybe iGPU — small models
    HIGH = auto()      # 16-32 GB RAM, discrete GPU — medium models
    CLUSTER = auto()   # 32+ GB or multi-node — large models, distribution


@dataclass(frozen=True)
class GPUInfo:
    name: str
    vram_total_mb: int
    vram_free_mb: int
    compute_capability: Optional[str] = None
    index: int = 0


@dataclass
class HardwareProfile:
    """Snapshot of the current machine's capabilities."""
    # CPU
    cpu_name: str = ""
    cpu_cores_physical: int = 1
    cpu_cores_logical: int = 1
    cpu_freq_mhz: float = 0.0
    cpu_percent: float = 0.0

    # Memory
    ram_total_mb: int = 0
    ram_available_mb: int = 0
    swap_total_mb: int = 0
    swap_free_mb: int = 0

    # GPU
    gpus: list[GPUInfo] = field(default_factory=list)
    gpu_available: bool = False
    total_vram_mb: int = 0

    # Disk
    disk_total_gb: float = 0.0
    disk_free_gb: float = 0.0
    disk_read_speed_mbps: float = 0.0  # estimated

    # Network
    network_available: bool = False
    network_bandwidth_mbps: float = 0.0

    # OS / Platform
    os_name: str = ""
    os_version: str = ""
    python_version: str = ""
    architecture: str = ""

    # Derived
    tier: ComputeTier = ComputeTier.MINIMAL
    timestamp: float = 0.0

    def max_model_params_millions(self) -> int:
        """Estimate the largest model (in M params) we can load."""
        # 4-bit quantized: ~0.5 GB per billion params
        if self.gpu_available and self.total_vram_mb > 0:
            usable_vram = self.total_vram_mb * 0.85
            return int(usable_vram / 0.5)  # millions
        # CPU: use ~60% of available RAM
        usable_ram = self.ram_available_mb * 0.6
        return int(usable_ram / 0.5)

    def recommended_batch_size(self) -> int:
        if self.tier == ComputeTier.MINIMAL:
            return 1
        if self.tier == ComputeTier.LOW:
            return 1
        if self.tier == ComputeTier.MEDIUM:
            return 4
        if self.tier == ComputeTier.HIGH:
            return 16
        return 64

    def recommended_quantization(self) -> str:
        if self.tier in (ComputeTier.MINIMAL, ComputeTier.LOW):
            return "4bit"
        if self.tier == ComputeTier.MEDIUM:
            return "8bit"
        return "fp16"


def _detect_gpus() -> list[GPUInfo]:
    """Try to detect NVIDIA GPUs via pynvml, fall back gracefully."""
    gpus = []
    try:
        import pynvml
        pynvml.nvmlInit()
        count = pynvml.nvmlDeviceGetCount()
        for i in range(count):
            handle = pynvml.nvmlDeviceGetHandleByIndex(i)
            name = pynvml.nvmlDeviceGetName(handle)
            if isinstance(name, bytes):
                name = name.decode()
            mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
            gpus.append(GPUInfo(
                name=name,
                vram_total_mb=int(mem.total / 1024 / 1024),
                vram_free_mb=int(mem.free / 1024 / 1024),
                index=i,
            ))
        pynvml.nvmlShutdown()
    except Exception:
        pass

    if not gpus:
        # Try torch as fallback
        try:
            import torch
            if torch.cuda.is_available():
                for i in range(torch.cuda.device_count()):
                    props = torch.cuda.get_device_properties(i)
                    free, total = torch.cuda.mem_get_info(i)
                    gpus.append(GPUInfo(
                        name=props.name,
                        vram_total_mb=int(total / 1024 / 1024),
                        vram_free_mb=int(free / 1024 / 1024),
                        compute_capability=f"{props.major}.{props.minor}",
                        index=i,
                    ))
        except Exception:
            pass

    return gpus


def _classify_tier(ram_mb: int, gpu_available: bool, vram_mb: int, cpu_cores: int) -> ComputeTier:
    if ram_mb <= 4096 and not gpu_available:
        return ComputeTier.MINIMAL
    if ram_mb <= 8192 and not gpu_available:
        return ComputeTier.LOW
    if ram_mb <= 16384:
        return ComputeTier.MEDIUM
    if gpu_available and vram_mb > 4096:
        return ComputeTier.HIGH
    if ram_mb > 32768 or (gpu_available and vram_mb > 16384):
        return ComputeTier.CLUSTER
    return ComputeTier.MEDIUM


def detect_hardware() -> HardwareProfile:
    """Take a full snapshot of current hardware capabilities."""
    vm = psutil.virtual_memory()
    sw = psutil.swap_memory()
    disk = shutil.disk_usage(os.path.expanduser("~"))

    cpu_freq = psutil.cpu_freq()
    freq_mhz = cpu_freq.current if cpu_freq else 0.0

    gpus = _detect_gpus()
    total_vram = sum(g.vram_total_mb for g in gpus)

    ram_total = int(vm.total / 1024 / 1024)
    ram_avail = int(vm.available / 1024 / 1024)

    tier = _classify_tier(
        ram_mb=ram_total,
        gpu_available=len(gpus) > 0,
        vram_mb=total_vram,
        cpu_cores=psutil.cpu_count(logical=False) or 1,
    )

    return HardwareProfile(
        cpu_name=platform.processor() or "unknown",
        cpu_cores_physical=psutil.cpu_count(logical=False) or 1,
        cpu_cores_logical=psutil.cpu_count(logical=True) or 1,
        cpu_freq_mhz=freq_mhz,
        cpu_percent=psutil.cpu_percent(interval=0.1),
        ram_total_mb=ram_total,
        ram_available_mb=ram_avail,
        swap_total_mb=int(sw.total / 1024 / 1024),
        swap_free_mb=int(sw.free / 1024 / 1024),
        gpus=gpus,
        gpu_available=len(gpus) > 0,
        total_vram_mb=total_vram,
        disk_total_gb=round(disk.total / 1024**3, 1),
        disk_free_gb=round(disk.free / 1024**3, 1),
        network_available=_check_network(),
        os_name=platform.system(),
        os_version=platform.version(),
        python_version=platform.python_version(),
        architecture=platform.machine(),
        tier=tier,
        timestamp=time.time(),
    )


def _check_network() -> bool:
    import socket
    try:
        socket.create_connection(("8.8.8.8", 53), timeout=2).close()
        return True
    except OSError:
        return False


class HardwareMonitor:
    """Background thread that continuously updates the hardware profile."""

    def __init__(self, interval_seconds: float = 10.0):
        self._interval = interval_seconds
        self._profile: Optional[HardwareProfile] = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    @property
    def profile(self) -> HardwareProfile:
        with self._lock:
            if self._profile is None:
                self._profile = detect_hardware()
            return self._profile

    def start(self):
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    def _run(self):
        while not self._stop.is_set():
            try:
                new_profile = detect_hardware()
                with self._lock:
                    self._profile = new_profile
            except Exception:
                pass
            self._stop.wait(self._interval)
