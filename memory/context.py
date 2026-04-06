"""
Short-Term Context Memory

Ring buffer of recent interactions and task state.
Lightweight — no external dependencies.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from collections import deque
from typing import Optional


@dataclass
class ContextEntry:
    text: str
    category: str
    timestamp: float = field(default_factory=time.time)
    token_estimate: int = 0

    def __post_init__(self):
        if self.token_estimate == 0:
            # Rough estimate: 1 token ≈ 4 chars
            self.token_estimate = max(1, len(self.text) // 4)


class ContextMemory:
    """
    Fixed-capacity short-term memory.
    Oldest entries are evicted when capacity is exceeded.
    """

    def __init__(self, max_tokens: int = 4096):
        self._max_tokens = max_tokens
        self._entries: deque[ContextEntry] = deque()
        self._token_count = 0

    @property
    def token_count(self) -> int:
        return self._token_count

    def add(self, text: str, category: str = "general"):
        entry = ContextEntry(text=text, category=category)
        self._entries.append(entry)
        self._token_count += entry.token_estimate
        self._evict()

    def _evict(self):
        while self._token_count > self._max_tokens and self._entries:
            removed = self._entries.popleft()
            self._token_count -= removed.token_estimate

    def render(self, max_tokens: int = 2048) -> str:
        """Render recent context as a string, newest last."""
        parts = []
        budget = max_tokens
        # Walk backwards from newest
        for entry in reversed(self._entries):
            if budget <= 0:
                break
            parts.append(f"[{entry.category}] {entry.text}")
            budget -= entry.token_estimate
        parts.reverse()
        return "\n".join(parts)

    def compress(self) -> str:
        """Compress all entries into a summary string and clear."""
        all_text = "\n".join(e.text for e in self._entries)
        # Simple extractive compression: keep first sentence of each entry
        sentences = []
        for entry in self._entries:
            first_sentence = entry.text.split(".")[0].strip()
            if first_sentence:
                sentences.append(first_sentence)
        summary = "Context summary: " + "; ".join(sentences[-20:])
        self._entries.clear()
        self._token_count = 0
        return summary

    def clear(self):
        self._entries.clear()
        self._token_count = 0

    def recent(self, n: int = 10) -> list[ContextEntry]:
        return list(self._entries)[-n:]
