"""
File Operations Plugin — Read, write, search, and manage files.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import TYPE_CHECKING

from hail.plugins.manager import Plugin, PluginTool

if TYPE_CHECKING:
    from hail.core.node import Node


def read_file(path: str, max_lines: int = 1000) -> str:
    p = Path(path).expanduser()
    if not p.exists():
        return f"File not found: {p}"
    if not p.is_file():
        return f"Not a file: {p}"
    lines = p.read_text(errors="replace").splitlines()
    if len(lines) > max_lines:
        return "\n".join(lines[:max_lines]) + f"\n... ({len(lines) - max_lines} more lines)"
    return "\n".join(lines)


def write_file(path: str, content: str) -> str:
    p = Path(path).expanduser()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content)
    return f"Written {len(content)} characters to {p}"


def append_file(path: str, content: str) -> str:
    p = Path(path).expanduser()
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a") as f:
        f.write(content)
    return f"Appended {len(content)} characters to {p}"


def list_directory(path: str = ".", recursive: bool = False, pattern: str = "*") -> str:
    p = Path(path).expanduser()
    if not p.is_dir():
        return f"Not a directory: {p}"
    if recursive:
        entries = list(p.rglob(pattern))[:500]
    else:
        entries = list(p.glob(pattern))[:200]
    lines = []
    for e in sorted(entries):
        kind = "D" if e.is_dir() else "F"
        size = e.stat().st_size if e.is_file() else 0
        rel = e.relative_to(p)
        lines.append(f"  {kind} {str(rel):50s} {size:>10,}")
    return f"Directory: {p} ({len(entries)} entries)\n" + "\n".join(lines)


def search_files(directory: str, query: str, file_pattern: str = "*.py") -> str:
    p = Path(directory).expanduser()
    if not p.is_dir():
        return f"Not a directory: {p}"
    results = []
    for f in p.rglob(file_pattern):
        if not f.is_file() or f.stat().st_size > 1_000_000:
            continue
        try:
            for i, line in enumerate(f.read_text(errors="replace").splitlines(), 1):
                if query.lower() in line.lower():
                    results.append(f"{f}:{i}: {line.strip()}")
        except Exception:
            pass
        if len(results) >= 100:
            break
    return f"Found {len(results)} matches:\n" + "\n".join(results[:50])


def copy_path(src: str, dst: str) -> str:
    s, d = Path(src).expanduser(), Path(dst).expanduser()
    if s.is_dir():
        shutil.copytree(str(s), str(d))
    else:
        shutil.copy2(str(s), str(d))
    return f"Copied {s} → {d}"


def move_path(src: str, dst: str) -> str:
    shutil.move(str(Path(src).expanduser()), str(Path(dst).expanduser()))
    return f"Moved {src} → {dst}"


def delete_path(path: str) -> str:
    p = Path(path).expanduser()
    if p.is_dir():
        shutil.rmtree(str(p))
    elif p.is_file():
        p.unlink()
    else:
        return f"Path not found: {p}"
    return f"Deleted {p}"


def file_info(path: str) -> str:
    p = Path(path).expanduser()
    if not p.exists():
        return f"Not found: {p}"
    stat = p.stat()
    import time
    return (
        f"Path: {p.absolute()}\n"
        f"Type: {'directory' if p.is_dir() else 'file'}\n"
        f"Size: {stat.st_size:,} bytes\n"
        f"Modified: {time.ctime(stat.st_mtime)}\n"
        f"Created: {time.ctime(stat.st_ctime)}\n"
    )


def register(node) -> Plugin:
    return Plugin(
        name="file_ops",
        version="1.0.0",
        description="File system operations",
        tools=[
            PluginTool(name="read_file", description="Read a file's contents", function=read_file),
            PluginTool(name="write_file", description="Write content to a file",
                       function=write_file, requires_permission="file_write"),
            PluginTool(name="append_file", description="Append to a file",
                       function=append_file, requires_permission="file_write"),
            PluginTool(name="list_dir", description="List directory contents", function=list_directory),
            PluginTool(name="search_files", description="Search for text in files", function=search_files),
            PluginTool(name="copy", description="Copy file or directory",
                       function=copy_path, requires_permission="file_write"),
            PluginTool(name="move", description="Move/rename file or directory",
                       function=move_path, requires_permission="file_write"),
            PluginTool(name="delete", description="Delete file or directory",
                       function=delete_path, requires_permission="file_write"),
            PluginTool(name="file_info", description="Get file metadata", function=file_info),
        ],
    )
