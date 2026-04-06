"""
Plugin Manager — Dynamic capability loading.

Plugins are Python modules that register tools (functions) that
agents can invoke. Each plugin declares its capabilities and
resource requirements.
"""

from __future__ import annotations

import importlib
import importlib.util
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from hail.core.node import Node

logger = logging.getLogger(__name__)


@dataclass
class PluginTool:
    """A callable tool provided by a plugin."""
    name: str
    description: str
    function: Callable
    requires_permission: str = ""  # e.g., "shell", "file_write", "network"
    parameters: dict = field(default_factory=dict)


@dataclass
class Plugin:
    """A loaded plugin."""
    name: str
    version: str
    description: str
    tools: list[PluginTool] = field(default_factory=list)
    enabled: bool = True
    module: Any = field(default=None, repr=False)


class PluginManager:
    """
    Discovers, loads, and manages plugins.

    Plugins can be:
      1. Built-in (hail.plugins.builtins.*)
      2. User-installed (in ~/.hail/plugins/)
    """

    def __init__(self, node: "Node"):
        self.node = node
        self._plugins: dict[str, Plugin] = {}
        self._tools: dict[str, PluginTool] = {}

    def discover(self):
        """Discover and load all available plugins."""
        # Load built-ins
        self._load_builtins()
        # Load user plugins
        self._load_user_plugins()
        logger.info(f"Loaded {len(self._plugins)} plugins with {len(self._tools)} tools")

    def _load_builtins(self):
        """Load built-in plugins."""
        builtin_modules = [
            "hail.plugins.builtins.file_ops",
            "hail.plugins.builtins.shell",
            "hail.plugins.builtins.web",
        ]
        for mod_name in builtin_modules:
            try:
                mod = importlib.import_module(mod_name)
                if hasattr(mod, "register"):
                    plugin = mod.register(self.node)
                    self._register_plugin(plugin)
            except Exception as e:
                logger.debug(f"Could not load builtin {mod_name}: {e}")

    def _load_user_plugins(self):
        """Load plugins from the user's plugin directory."""
        plugins_dir = self.node.config.home_path / self.node.config.plugins_dir
        if not plugins_dir.exists():
            return

        for plugin_file in plugins_dir.glob("*.py"):
            try:
                spec = importlib.util.spec_from_file_location(
                    f"hail_plugin_{plugin_file.stem}", plugin_file
                )
                if spec and spec.loader:
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                    if hasattr(mod, "register"):
                        plugin = mod.register(self.node)
                        self._register_plugin(plugin)
            except Exception as e:
                logger.warning(f"Failed to load plugin {plugin_file}: {e}")

    def _register_plugin(self, plugin: Plugin):
        self._plugins[plugin.name] = plugin
        for tool in plugin.tools:
            full_name = f"{plugin.name}.{tool.name}"
            self._tools[full_name] = tool
            self._tools[tool.name] = tool  # short name too

    def get_tool(self, name: str) -> Optional[PluginTool]:
        return self._tools.get(name)

    async def invoke_tool(self, name: str, **kwargs) -> Any:
        """Invoke a tool by name with permission checking."""
        tool = self.get_tool(name)
        if tool is None:
            raise ValueError(f"Unknown tool: {name}. Available: {list(self._tools.keys())}")

        if tool.requires_permission:
            if not self.node.safety.can_execute(tool.requires_permission):
                raise PermissionError(
                    f"Tool '{name}' requires '{tool.requires_permission}' permission"
                )

        return await tool.function(**kwargs) if asyncio.iscoroutinefunction(tool.function) else tool.function(**kwargs)

    def list_tools(self) -> list[dict]:
        seen = set()
        tools = []
        for name, tool in self._tools.items():
            if tool.name not in seen:
                seen.add(tool.name)
                tools.append({
                    "name": tool.name,
                    "description": tool.description,
                    "permission": tool.requires_permission,
                })
        return tools

    def list_plugins(self) -> list[dict]:
        return [
            {"name": p.name, "version": p.version, "description": p.description,
             "tools": len(p.tools), "enabled": p.enabled}
            for p in self._plugins.values()
        ]


# Need asyncio for the invoke_tool check
import asyncio
