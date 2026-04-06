"""
Node Discovery — mDNS-based local network discovery.

Broadcasts the node's presence on the local network using
Zeroconf/mDNS so other HAIL nodes can find it automatically.
Falls back to static peer list if mDNS is unavailable.
"""

from __future__ import annotations

import logging
import socket
from typing import Optional

logger = logging.getLogger(__name__)

SERVICE_TYPE = "_hail._tcp.local."


class MDNSDiscovery:
    """mDNS-based peer discovery using zeroconf."""

    def __init__(self, node_id: str, port: int):
        self._node_id = node_id
        self._port = port
        self._zeroconf = None
        self._info = None

    def start(self) -> bool:
        """Register this node on mDNS. Returns True if successful."""
        try:
            from zeroconf import Zeroconf, ServiceInfo
            hostname = socket.gethostname()
            local_ip = self._get_local_ip()

            self._info = ServiceInfo(
                SERVICE_TYPE,
                f"hail-{self._node_id}.{SERVICE_TYPE}",
                addresses=[socket.inet_aton(local_ip)],
                port=self._port,
                properties={
                    "node_id": self._node_id,
                    "version": "0.1.0",
                },
                server=f"{hostname}.local.",
            )

            self._zeroconf = Zeroconf()
            self._zeroconf.register_service(self._info)
            logger.info(f"mDNS: registered as hail-{self._node_id} on {local_ip}:{self._port}")
            return True
        except ImportError:
            logger.debug("zeroconf not installed, mDNS discovery unavailable")
            return False
        except Exception as e:
            logger.warning(f"mDNS registration failed: {e}")
            return False

    def stop(self):
        if self._zeroconf and self._info:
            self._zeroconf.unregister_service(self._info)
            self._zeroconf.close()

    def discover_peers(self) -> list[tuple[str, int]]:
        """Scan for other HAIL nodes on the network."""
        peers = []
        try:
            from zeroconf import Zeroconf, ServiceBrowser

            zc = Zeroconf()
            found = []

            class Listener:
                def add_service(self, zc, type_, name):
                    info = zc.get_service_info(type_, name)
                    if info:
                        addr = socket.inet_ntoa(info.addresses[0])
                        found.append((addr, info.port))

                def remove_service(self, *args):
                    pass

                def update_service(self, *args):
                    pass

            browser = ServiceBrowser(zc, SERVICE_TYPE, Listener())
            import time
            time.sleep(3)  # Wait for responses
            browser.cancel()
            zc.close()
            peers = found
        except ImportError:
            pass
        except Exception as e:
            logger.debug(f"mDNS discovery error: {e}")
        return peers

    def _get_local_ip(self) -> str:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            return "127.0.0.1"
