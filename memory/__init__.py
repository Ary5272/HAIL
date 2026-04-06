"""
Multi-Layer Memory System

Three tiers:
  1. Context (short-term): recent conversation/task state
  2. Long-term: persistent knowledge stored in SQLite + optional vector index
  3. Skills: learned procedures that can be replayed
"""

from hail.memory.context import ContextMemory
from hail.memory.longterm import LongTermMemory
from hail.memory.skills import SkillMemory


class MemorySystem:
    """Unified interface to all memory layers."""

    def __init__(self, config, hw_profile):
        self.context = ContextMemory(max_tokens=config.memory.short_term_max_tokens)
        self.longterm = LongTermMemory(
            db_path=str(config.home_path / "memory" / "longterm.db"),
            max_entries=config.memory.long_term_max_entries,
        )
        self.skills = SkillMemory(
            skills_dir=str(config.home_path / config.memory.skill_memory_path),
        )
        self._compress_threshold = config.memory.compress_after_tokens

    def store(self, text: str, category: str = "general", metadata: dict = None):
        """Store in both context and long-term."""
        self.context.add(text, category)
        self.longterm.store(text, category, metadata or {})

    def recall(self, query: str, limit: int = 5) -> list[dict]:
        """Search long-term memory."""
        return self.longterm.search(query, limit)

    def get_context(self, max_tokens: int = 2048) -> str:
        """Get recent context for prompt construction."""
        return self.context.render(max_tokens)

    def flush(self):
        self.longterm.flush()

    def compress_context(self):
        """Compress old context entries into summaries."""
        if self.context.token_count > self._compress_threshold:
            summary = self.context.compress()
            self.longterm.store(summary, "context_summary", {"auto": True})
