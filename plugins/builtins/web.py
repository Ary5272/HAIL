"""
Web / HTTP Plugin — Make HTTP requests and fetch web content.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from hail.plugins.manager import Plugin, PluginTool

if TYPE_CHECKING:
    from hail.core.node import Node


def http_get(url: str, timeout: float = 15.0) -> str:
    """Fetch a URL and return the response."""
    import urllib.request
    import urllib.error
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "HAIL/0.1"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read().decode("utf-8", errors="replace")
            return data[:50000]  # Cap response size
    except urllib.error.HTTPError as e:
        return f"HTTP Error {e.code}: {e.reason}"
    except Exception as e:
        return f"Request failed: {e}"


def http_post(url: str, data: str, content_type: str = "application/json", timeout: float = 15.0) -> str:
    """POST data to a URL."""
    import urllib.request
    import urllib.error
    try:
        req = urllib.request.Request(
            url,
            data=data.encode("utf-8"),
            headers={
                "User-Agent": "HAIL/0.1",
                "Content-Type": content_type,
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")[:50000]
    except urllib.error.HTTPError as e:
        return f"HTTP Error {e.code}: {e.reason}"
    except Exception as e:
        return f"Request failed: {e}"


def download_file(url: str, output_path: str, timeout: float = 60.0) -> str:
    """Download a file from URL."""
    import urllib.request
    from pathlib import Path
    try:
        path = Path(output_path).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(url, str(path))
        size = path.stat().st_size
        return f"Downloaded {size:,} bytes to {path}"
    except Exception as e:
        return f"Download failed: {e}"


def register(node) -> Plugin:
    return Plugin(
        name="web",
        version="1.0.0",
        description="HTTP requests and web operations",
        tools=[
            PluginTool(
                name="http_get",
                description="Fetch a URL via GET",
                function=http_get,
                requires_permission="network",
            ),
            PluginTool(
                name="http_post",
                description="POST data to a URL",
                function=http_post,
                requires_permission="network",
            ),
            PluginTool(
                name="download",
                description="Download a file from URL",
                function=download_file,
                requires_permission="network",
            ),
        ],
    )
