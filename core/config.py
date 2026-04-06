"""
Configuration Management

Hierarchical config: defaults → user file → environment → runtime overrides.
All paths resolve relative to HAIL_HOME (default: ~/.hail/).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Optional


def _hail_home() -> Path:
    return Path(os.environ.get("HAIL_HOME", Path.home() / ".hail"))


@dataclass
class NetworkConfig:
    enabled: bool = False
    listen_port: int = 9471
    discovery_method: str = "mdns"  # mdns | static | dht
    bootstrap_peers: list[str] = field(default_factory=list)
    max_peers: int = 16


@dataclass
class InferenceConfig:
    auto_select_model: bool = True
    preferred_model: str = ""  # empty = auto
    max_ram_percent: float = 60.0
    max_vram_percent: float = 85.0
    quantization: str = "auto"  # auto | 4bit | 8bit | fp16 | fp32
    generation_timeout_seconds: float = 120.0
    fallback_to_rules: bool = True


@dataclass
class MemoryConfig:
    short_term_max_tokens: int = 4096
    long_term_backend: str = "sqlite"  # sqlite | faiss | chromadb
    long_term_max_entries: int = 100_000
    skill_memory_path: str = "skills/"
    compress_after_tokens: int = 2048


@dataclass
class SafetyConfig:
    sandbox_enabled: bool = True
    allow_file_write: bool = True
    allow_shell_exec: bool = False
    allow_network_access: bool = True
    audit_log: bool = True
    max_exec_time_seconds: float = 30.0
    blocked_commands: list[str] = field(default_factory=lambda: [
        "rm -rf /", "format", "mkfs", ":(){:|:&};:",
    ])


@dataclass
class HAILConfig:
    home: str = ""
    network: NetworkConfig = field(default_factory=NetworkConfig)
    inference: InferenceConfig = field(default_factory=InferenceConfig)
    memory: MemoryConfig = field(default_factory=MemoryConfig)
    safety: SafetyConfig = field(default_factory=SafetyConfig)
    log_level: str = "INFO"
    plugins_dir: str = "plugins/"
    data_dir: str = "data/"

    def __post_init__(self):
        if not self.home:
            self.home = str(_hail_home())

    @property
    def home_path(self) -> Path:
        return Path(self.home)

    def ensure_dirs(self):
        """Create all necessary directories."""
        dirs = [
            self.home_path,
            self.home_path / "models",
            self.home_path / "data",
            self.home_path / "plugins",
            self.home_path / "skills",
            self.home_path / "logs",
            self.home_path / "memory",
        ]
        for d in dirs:
            d.mkdir(parents=True, exist_ok=True)

    def save(self, path: Optional[Path] = None):
        path = path or (self.home_path / "config.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2))

    @classmethod
    def load(cls, path: Optional[Path] = None) -> "HAILConfig":
        path = path or (_hail_home() / "config.json")
        if not path.exists():
            cfg = cls()
            cfg.save(path)
            return cfg
        data = json.loads(path.read_text())
        return cls(
            home=data.get("home", ""),
            network=NetworkConfig(**data.get("network", {})),
            inference=InferenceConfig(**data.get("inference", {})),
            memory=MemoryConfig(**data.get("memory", {})),
            safety=SafetyConfig(**data.get("safety", {})),
            log_level=data.get("log_level", "INFO"),
            plugins_dir=data.get("plugins_dir", "plugins/"),
            data_dir=data.get("data_dir", "data/"),
        )

    def apply_env_overrides(self):
        """Override config from HAIL_* environment variables."""
        env_map = {
            "HAIL_LOG_LEVEL": ("log_level", str),
            "HAIL_NETWORK_ENABLED": ("network.enabled", lambda x: x.lower() == "true"),
            "HAIL_NETWORK_PORT": ("network.listen_port", int),
            "HAIL_QUANTIZATION": ("inference.quantization", str),
            "HAIL_SANDBOX": ("safety.sandbox_enabled", lambda x: x.lower() == "true"),
            "HAIL_ALLOW_SHELL": ("safety.allow_shell_exec", lambda x: x.lower() == "true"),
        }
        for env_key, (attr_path, cast) in env_map.items():
            val = os.environ.get(env_key)
            if val is not None:
                parts = attr_path.split(".")
                obj = self
                for p in parts[:-1]:
                    obj = getattr(obj, p)
                setattr(obj, parts[-1], cast(val))
