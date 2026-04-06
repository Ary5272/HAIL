"""
Skill Memory — Learned Procedures

Skills are reusable, named sequences of actions that HAIL has learned
work well. They are stored as JSON files and can be:
  - Discovered from successful task completions
  - Manually authored by users
  - Shared between nodes
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional


@dataclass
class SkillStep:
    action: str          # e.g., "shell", "write_file", "call_agent"
    params: dict = field(default_factory=dict)
    description: str = ""
    fallback: Optional[str] = None  # alternative action if this fails


@dataclass
class Skill:
    name: str
    description: str
    steps: list[SkillStep] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    success_count: int = 0
    fail_count: int = 0
    created_at: float = field(default_factory=time.time)
    last_used: float = 0.0
    version: int = 1

    @property
    def reliability(self) -> float:
        total = self.success_count + self.fail_count
        if total == 0:
            return 0.5
        return self.success_count / total

    def to_dict(self) -> dict:
        d = asdict(self)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Skill":
        steps = [SkillStep(**s) for s in d.pop("steps", [])]
        return cls(steps=steps, **d)


class SkillMemory:
    def __init__(self, skills_dir: str):
        self._dir = Path(skills_dir)
        self._dir.mkdir(parents=True, exist_ok=True)
        self._cache: dict[str, Skill] = {}
        self._load_all()

    def _load_all(self):
        for f in self._dir.glob("*.json"):
            try:
                data = json.loads(f.read_text())
                skill = Skill.from_dict(data)
                self._cache[skill.name] = skill
            except Exception:
                pass

    def save(self, skill: Skill):
        self._cache[skill.name] = skill
        path = self._dir / f"{skill.name}.json"
        path.write_text(json.dumps(skill.to_dict(), indent=2))

    def get(self, name: str) -> Optional[Skill]:
        return self._cache.get(name)

    def search(self, query: str, limit: int = 5) -> list[Skill]:
        """
        Similarity search over skills using keyword overlap + fuzzy matching.
        Returns skills sorted by relevance * reliability.
        """
        query_lower = query.lower()
        terms = set(query_lower.split())
        # Remove common stop words
        stops = {"a", "an", "the", "to", "for", "of", "in", "on", "and", "or", "is", "it", "that", "this", "with"}
        terms -= stops

        scored = []
        for skill in self._cache.values():
            text = f"{skill.name} {skill.description} {' '.join(skill.tags)}".lower()
            text_words = set(text.split())

            # Exact term matches
            exact_score = sum(1 for t in terms if t in text)

            # Partial matches (substring)
            partial_score = sum(0.5 for t in terms for w in text_words
                                if len(t) > 3 and (t in w or w in t) and t != w)

            # Bigram matches (adjacent word pairs)
            query_bigrams = set()
            qwords = list(terms)
            for i in range(len(qwords) - 1):
                query_bigrams.add(f"{qwords[i]} {qwords[i+1]}")
            text_bigrams = set()
            twords = text.split()
            for i in range(len(twords) - 1):
                text_bigrams.add(f"{twords[i]} {twords[i+1]}")
            bigram_score = len(query_bigrams & text_bigrams) * 2

            total_score = exact_score + partial_score + bigram_score
            if total_score > 0:
                # Weight by reliability (successful skills rank higher)
                weighted = total_score * (0.5 + skill.reliability * 0.5)
                scored.append((weighted, skill.reliability, skill))

        scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
        return [s[2] for s in scored[:limit]]

    def find_reusable(self, task_description: str, min_reliability: float = 0.5) -> Optional[Skill]:
        """
        Find the best reusable skill for a task.
        Returns None if no good match exists.
        """
        results = self.search(task_description, limit=3)
        for skill in results:
            if skill.reliability >= min_reliability and (skill.success_count + skill.fail_count) >= 1:
                return skill
        return None

    def record_outcome(self, name: str, success: bool):
        skill = self._cache.get(name)
        if skill:
            if success:
                skill.success_count += 1
            else:
                skill.fail_count += 1
            skill.last_used = time.time()
            self.save(skill)

    def create_from_trace(self, name: str, description: str, action_trace: list[dict]) -> Skill:
        """Create a new skill from a recorded sequence of actions."""
        steps = [
            SkillStep(
                action=a.get("action", "unknown"),
                params=a.get("params", {}),
                description=a.get("description", ""),
            )
            for a in action_trace
        ]
        skill = Skill(name=name, description=description, steps=steps)
        self.save(skill)
        return skill

    def list_all(self) -> list[Skill]:
        return sorted(self._cache.values(), key=lambda s: s.reliability, reverse=True)

    def prune(self, min_reliability: float = 0.3, min_uses: int = 3) -> int:
        """Remove low-reliability skills that have been used enough to judge."""
        to_remove = []
        for name, skill in self._cache.items():
            total_uses = skill.success_count + skill.fail_count
            if total_uses >= min_uses and skill.reliability < min_reliability:
                to_remove.append(name)
        for name in to_remove:
            self.delete(name)
        return len(to_remove)

    def get_stats(self) -> dict:
        """Get skill system statistics."""
        skills = list(self._cache.values())
        if not skills:
            return {"total": 0, "avg_reliability": 0, "total_uses": 0}
        total_uses = sum(s.success_count + s.fail_count for s in skills)
        avg_rel = sum(s.reliability for s in skills) / len(skills)
        high_rel = sum(1 for s in skills if s.reliability >= 0.7)
        return {
            "total": len(skills),
            "avg_reliability": round(avg_rel, 2),
            "total_uses": total_uses,
            "high_reliability": high_rel,
        }

    def delete(self, name: str):
        self._cache.pop(name, None)
        path = self._dir / f"{name}.json"
        if path.exists():
            path.unlink()
