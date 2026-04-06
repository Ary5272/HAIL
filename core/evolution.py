"""
Evolution Engine -- Self-Improvement Through Experience

  hail evolve

This is not a rewrite of HAIL's code. It's a rewrite of HAIL's BEHAVIOR.

The evolution loop:
  1. Analyze past task executions (successes and failures)
  2. Identify patterns: what worked, what didn't, what's slow
  3. Generate improved strategies (prompts, retry logic, tool preferences)
  4. Store strategies as reusable "evolutions" that future tasks use

Over time, HAIL gets better NOT because of a better model,
but because of better strategies learned from real execution.
"""

from __future__ import annotations

import json
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional, TYPE_CHECKING

from hail.core.live_log import LiveLog, Step

if TYPE_CHECKING:
    from hail.core.node import Node


@dataclass
class Strategy:
    """A learned behavior improvement."""
    name: str
    category: str                  # "prompt", "retry", "tool", "workflow"
    description: str
    rule: str                      # The actual strategy rule
    trigger: str                   # When to apply this strategy
    confidence: float = 0.5        # 0-1, increases with successful use
    times_applied: int = 0
    times_helped: int = 0
    created_at: float = field(default_factory=time.time)
    source_analysis: str = ""      # What pattern led to this strategy

    @property
    def effectiveness(self) -> float:
        if self.times_applied == 0:
            return self.confidence
        return self.times_helped / self.times_applied

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Strategy":
        return cls(**d)


@dataclass
class EvolutionReport:
    """Result of an evolution cycle."""
    tasks_analyzed: int = 0
    successes: int = 0
    failures: int = 0
    patterns_found: list[str] = field(default_factory=list)
    strategies_created: int = 0
    strategies_updated: int = 0
    performance_score: float = 0.0
    recommendations: list[str] = field(default_factory=list)


class EvolutionEngine:
    """
    Analyzes past behavior and generates strategies for improvement.

    Strategies are stored as JSON files and loaded at runtime.
    Future tasks check for applicable strategies before execution.
    """

    def __init__(self, node: "Node"):
        self.node = node
        self._log = LiveLog.get()
        self._strategies_dir = node.config.home_path / "strategies"
        self._strategies_dir.mkdir(parents=True, exist_ok=True)
        self._strategies: dict[str, Strategy] = {}
        self._perf_log: list[dict] = []  # runtime performance tracking
        self._load_strategies()

    def _load_strategies(self):
        for f in self._strategies_dir.glob("*.json"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                s = Strategy.from_dict(data)
                self._strategies[s.name] = s
            except Exception:
                pass

    def _save_strategy(self, strategy: Strategy):
        self._strategies[strategy.name] = strategy
        path = self._strategies_dir / f"{strategy.name}.json"
        path.write_text(json.dumps(strategy.to_dict(), indent=2), encoding="utf-8")

    # ── Main Evolution Loop ────────────────────────────────

    def evolve(self) -> EvolutionReport:
        """
        Run the full self-improvement cycle.
        Analyzes history, finds patterns, creates strategies.
        """
        self._log.build("Starting evolution cycle...")
        report = EvolutionReport()

        # Step 1: Gather task history
        self._log.plan("Analyzing past tasks...")
        history = self.node.memory.longterm.search("", limit=200)  # Get all recent
        task_results = [h for h in history if h.get("category") in
                        ("task_result", "coding_task", "project_build")]

        report.tasks_analyzed = len(task_results)
        if report.tasks_analyzed == 0:
            self._log.warn("No task history found. Run some tasks first!")
            report.recommendations.append("Run more tasks to build history for evolution")
            return report

        # Step 2: Classify successes and failures
        successes = []
        failures = []
        for t in task_results:
            text = t.get("text", "")
            meta = t.get("metadata", {})
            if meta.get("success") or "SUCCESS" in text:
                successes.append(t)
            else:
                failures.append(t)

        report.successes = len(successes)
        report.failures = len(failures)
        report.performance_score = len(successes) / max(1, report.tasks_analyzed)

        self._log.info(f"Found {report.tasks_analyzed} tasks: {report.successes} succeeded, {report.failures} failed")

        # Step 3: Pattern analysis
        self._log.plan("Identifying patterns...")
        patterns = self._analyze_patterns(successes, failures)
        report.patterns_found = patterns

        for p in patterns:
            self._log.info(f"Pattern: {p}")

        # Step 4: Generate strategies
        self._log.plan("Generating improvement strategies...")

        # Strategy: Error frequency analysis
        error_counts = Counter()
        for t in failures:
            text = t.get("text", "")
            # Extract error types
            for line in text.split("\n"):
                if "Error" in line or "error" in line:
                    error_type = line.strip()[:60]
                    if error_type:
                        error_counts[error_type] += 1

        # Create strategies for frequent errors
        for error, count in error_counts.most_common(5):
            if count >= 2:
                strategy_name = f"avoid_{hash(error) & 0xFFFFFF:06x}"
                if strategy_name not in self._strategies:
                    s = Strategy(
                        name=strategy_name,
                        category="prompt",
                        description=f"Avoid common error: {error[:50]}",
                        rule=f"When generating code, be aware this error occurs frequently: {error}. Proactively add guards against it.",
                        trigger="code_generation",
                        confidence=min(0.3 + count * 0.1, 0.9),
                        source_analysis=f"Seen {count} times in failure history",
                    )
                    self._save_strategy(s)
                    report.strategies_created += 1
                    self._log.fix(f"New strategy: {s.description}")

        # Strategy: Success pattern extraction
        success_keywords = Counter()
        for t in successes:
            text = t.get("text", "").lower()
            for word in ["autofix", "model", "rewrite", "iteration", "sandbox"]:
                if word in text:
                    success_keywords[word] += 1

        if success_keywords:
            best_method = success_keywords.most_common(1)[0]
            s_name = f"prefer_{best_method[0]}"
            if s_name not in self._strategies:
                s = Strategy(
                    name=s_name,
                    category="workflow",
                    description=f"Prefer {best_method[0]} (worked {best_method[1]} times)",
                    rule=f"The method '{best_method[0]}' has been successful {best_method[1]} times. Prioritize this approach.",
                    trigger="task_planning",
                    confidence=min(0.4 + best_method[1] * 0.1, 0.95),
                    source_analysis=f"Most successful method across {len(successes)} successes",
                )
                self._save_strategy(s)
                report.strategies_created += 1

        # Strategy: Iteration analysis (are we wasting iterations?)
        iteration_counts = []
        for t in successes:
            text = t.get("text", "")
            for line in text.split("\n"):
                if "Iterations:" in line or "iterations:" in line:
                    try:
                        count = int(line.split(":")[-1].strip())
                        iteration_counts.append(count)
                    except ValueError:
                        pass

        if iteration_counts:
            avg_iterations = sum(iteration_counts) / len(iteration_counts)
            if avg_iterations > 4:
                s = Strategy(
                    name="reduce_iterations",
                    category="retry",
                    description=f"Tasks averaging {avg_iterations:.1f} iterations -- generate better initial code",
                    rule="Focus on generating more complete initial code. Include all imports, handle edge cases, and validate inputs in the first generation.",
                    trigger="code_generation",
                    confidence=0.6,
                    source_analysis=f"Average iterations: {avg_iterations:.1f} across {len(iteration_counts)} tasks",
                )
                if "reduce_iterations" in self._strategies:
                    existing = self._strategies["reduce_iterations"]
                    existing.source_analysis = s.source_analysis
                    self._save_strategy(existing)
                    report.strategies_updated += 1
                else:
                    self._save_strategy(s)
                    report.strategies_created += 1

        # Strategy: Model call optimization
        model_counts = []
        for t in task_results:
            text = t.get("text", "")
            for line in text.split("\n"):
                if "Model calls:" in line or "model calls:" in line:
                    try:
                        count = int(line.split(":")[-1].strip())
                        model_counts.append(count)
                    except ValueError:
                        pass

        if model_counts:
            avg_model = sum(model_counts) / len(model_counts)
            if avg_model > 3:
                report.recommendations.append(
                    f"Averaging {avg_model:.1f} model calls per task. "
                    f"Consider expanding auto-fix rules to reduce model dependency."
                )

        # Step 5: Generate recommendations
        if report.performance_score < 0.5:
            report.recommendations.append(
                f"Success rate is {report.performance_score:.0%}. "
                f"Consider: loading a model, simplifying tasks, or running 'hail demo' to verify setup."
            )
        if report.failures > report.successes:
            report.recommendations.append(
                "More failures than successes. Review error patterns and ensure dependencies are installed."
            )
        if len(self._strategies) > 0:
            report.recommendations.append(
                f"{len(self._strategies)} strategies active. These will be applied to future tasks automatically."
            )

        # Step 6: Skill quality audit
        skills = self.node.memory.skills.list_all()
        low_reliability = [s for s in skills if s.reliability < 0.3 and (s.success_count + s.fail_count) >= 3]
        if low_reliability:
            report.recommendations.append(
                f"{len(low_reliability)} skills have low reliability. Consider removing them with 'hail skills prune'."
            )

        self._log.ok(
            f"Evolution complete: {report.strategies_created} new strategies, "
            f"{report.strategies_updated} updated"
        )

        return report

    # ── Pattern Analysis ───────────────────────────────────

    def _analyze_patterns(self, successes: list, failures: list) -> list[str]:
        patterns = []

        # Time-based patterns
        if successes:
            patterns.append(f"Success rate: {len(successes)}/{len(successes)+len(failures)} ({len(successes)/(len(successes)+len(failures)):.0%})")

        # Error clustering
        error_types = defaultdict(int)
        for f in failures:
            text = f.get("text", "")
            if "NameError" in text: error_types["NameError"] += 1
            if "ImportError" in text: error_types["ImportError"] += 1
            if "SyntaxError" in text: error_types["SyntaxError"] += 1
            if "TypeError" in text: error_types["TypeError"] += 1
            if "AttributeError" in text: error_types["AttributeError"] += 1
            if "IndexError" in text: error_types["IndexError"] += 1

        if error_types:
            top_error = max(error_types, key=error_types.get)
            patterns.append(f"Most common error: {top_error} ({error_types[top_error]} occurrences)")

        # Task type analysis
        task_types = defaultdict(lambda: {"success": 0, "fail": 0})
        for s in successes:
            meta = s.get("metadata", {})
            ttype = meta.get("type", meta.get("agent", "unknown"))
            task_types[ttype]["success"] += 1
        for f in failures:
            meta = f.get("metadata", {})
            ttype = meta.get("type", meta.get("agent", "unknown"))
            task_types[ttype]["fail"] += 1

        for ttype, counts in task_types.items():
            total = counts["success"] + counts["fail"]
            if total >= 2:
                rate = counts["success"] / total
                patterns.append(f"Task type '{ttype}': {rate:.0%} success rate ({total} tasks)")

        return patterns

    # ── Strategy Lookup (Called by Agents) ──────────────────

    def get_strategies(self, trigger: str) -> list[Strategy]:
        """Get applicable strategies for a given trigger context."""
        applicable = []
        for s in self._strategies.values():
            if s.trigger == trigger and s.effectiveness > 0.2:
                applicable.append(s)
        return sorted(applicable, key=lambda s: s.effectiveness, reverse=True)

    def get_prompt_additions(self, trigger: str = "code_generation") -> str:
        """Get extra prompt text from learned strategies."""
        strategies = self.get_strategies(trigger)
        if not strategies:
            return ""

        additions = ["LEARNED STRATEGIES (from past experience):"]
        for s in strategies[:3]:  # Max 3 to avoid prompt bloat
            additions.append(f"- {s.rule}")
        return "\n".join(additions)

    def record_strategy_outcome(self, strategy_name: str, helped: bool):
        """Record whether a strategy helped a task succeed."""
        s = self._strategies.get(strategy_name)
        if s:
            s.times_applied += 1
            if helped:
                s.times_helped += 1
            s.confidence = s.effectiveness
            self._save_strategy(s)

    # ── Performance Monitoring ─────────────────────────────

    def log_performance(self, task_type: str, duration: float, success: bool,
                        model_calls: int = 0, iterations: int = 0):
        """Record task performance for self-monitoring."""
        entry = {
            "timestamp": time.time(),
            "task_type": task_type,
            "duration": duration,
            "success": success,
            "model_calls": model_calls,
            "iterations": iterations,
        }
        self._perf_log.append(entry)

        # Auto-detect problems
        if len(self._perf_log) >= 5:
            recent = self._perf_log[-5:]
            recent_success = sum(1 for r in recent if r["success"])

            if recent_success <= 1:
                self._log.warn("Performance alert: 4/5 recent tasks failed. Consider running 'hail evolve'.")

            avg_duration = sum(r["duration"] for r in recent) / len(recent)
            if avg_duration > 60:
                self._log.warn(f"Performance alert: Average task time is {avg_duration:.0f}s. Tasks may be too complex.")

    def get_performance_summary(self) -> dict:
        """Get performance stats for self-monitoring."""
        if not self._perf_log:
            return {"total": 0, "success_rate": 0, "avg_duration": 0}

        total = len(self._perf_log)
        successes = sum(1 for p in self._perf_log if p["success"])
        avg_dur = sum(p["duration"] for p in self._perf_log) / total
        avg_model = sum(p["model_calls"] for p in self._perf_log) / total

        return {
            "total": total,
            "success_rate": round(successes / total, 2),
            "avg_duration": round(avg_dur, 1),
            "avg_model_calls": round(avg_model, 1),
            "strategies_active": len(self._strategies),
        }

    def list_strategies(self) -> list[Strategy]:
        return sorted(self._strategies.values(), key=lambda s: s.effectiveness, reverse=True)
