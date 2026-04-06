"""
Permission System — Controls what actions are allowed.

Maps permission names to config flags.
Logs all permission checks for audit.
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

from hail.core.config import SafetyConfig

logger = logging.getLogger(__name__)


class PermissionManager:
    def __init__(self, config: SafetyConfig):
        self._config = config
        self._audit_log: list[dict] = []
        self._permission_map = {
            "shell": lambda: config.allow_shell_exec,
            "file_write": lambda: config.allow_file_write,
            "network": lambda: config.allow_network_access,
            "file_read": lambda: True,  # always allowed
        }

    def can_execute(self, permission: str) -> bool:
        """Check if an action is permitted."""
        checker = self._permission_map.get(permission)
        allowed = checker() if checker else False

        self._audit_log.append({
            "timestamp": time.time(),
            "permission": permission,
            "allowed": allowed,
        })

        if not allowed:
            logger.warning(f"Permission denied: {permission}")

        return allowed

    def grant(self, permission: str):
        """Dynamically grant a permission."""
        if permission == "shell":
            self._config.allow_shell_exec = True
        elif permission == "file_write":
            self._config.allow_file_write = True
        elif permission == "network":
            self._config.allow_network_access = True
        logger.info(f"Permission granted: {permission}")

    def revoke(self, permission: str):
        """Dynamically revoke a permission."""
        if permission == "shell":
            self._config.allow_shell_exec = False
        elif permission == "file_write":
            self._config.allow_file_write = False
        elif permission == "network":
            self._config.allow_network_access = False
        logger.info(f"Permission revoked: {permission}")

    def get_audit_log(self, last_n: int = 50) -> list[dict]:
        return self._audit_log[-last_n:]

    def status(self) -> dict:
        return {
            "shell": self._config.allow_shell_exec,
            "file_write": self._config.allow_file_write,
            "network": self._config.allow_network_access,
            "sandbox": self._config.sandbox_enabled,
            "audit_entries": len(self._audit_log),
        }
