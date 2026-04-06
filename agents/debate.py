"""
Multi-Agent Debate System

Multiple agents propose solutions, then critique each other's work.
The best solution is selected through structured debate.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from hail.core.node import Node

logger = logging.getLogger(__name__)


@dataclass
class Proposal:
    agent_type: str
    solution: str
    confidence: float = 0.5
    critiques: list[str] = field(default_factory=list)
    score: float = 0.0


class DebateSystem:
    """
    Structured multi-agent debate for high-stakes decisions.

    Process:
      1. Each agent proposes a solution
      2. Each agent critiques other proposals
      3. Solutions are scored by combined confidence + critique survival
      4. Best solution wins
    """

    def __init__(self, node: "Node"):
        self.node = node

    async def debate(self, question: str, agent_types: list[str] = None) -> Proposal:
        """Run a debate and return the winning proposal."""
        if agent_types is None:
            agent_types = ["coder", "optimizer"]

        proposals = []

        # Phase 1: Generate proposals
        for atype in agent_types:
            proposal = await self._generate_proposal(atype, question)
            proposals.append(proposal)
            logger.info(f"[debate] {atype} proposes (confidence={proposal.confidence:.2f})")

        if len(proposals) < 2:
            return proposals[0] if proposals else Proposal(
                agent_type="none", solution="No proposals generated."
            )

        # Phase 2: Cross-critique
        for i, proposal in enumerate(proposals):
            for j, other in enumerate(proposals):
                if i == j:
                    continue
                critique = await self._critique(proposal, other)
                other.critiques.append(f"[{proposal.agent_type}]: {critique}")

        # Phase 3: Score
        for proposal in proposals:
            negative_critiques = sum(
                1 for c in proposal.critiques if any(
                    w in c.lower() for w in ["wrong", "error", "fail", "bad", "incorrect", "flaw"]
                )
            )
            # Score = confidence - penalty for negative critiques
            proposal.score = proposal.confidence - (negative_critiques * 0.15)

        # Phase 4: Select winner
        proposals.sort(key=lambda p: p.score, reverse=True)
        winner = proposals[0]
        logger.info(f"[debate] Winner: {winner.agent_type} (score={winner.score:.2f})")
        return winner

    async def _generate_proposal(self, agent_type: str, question: str) -> Proposal:
        prompt = (
            f"You are a {agent_type} agent. Propose a solution for:\n"
            f"{question}\n\n"
            f"Provide your solution and rate your confidence (0.0 to 1.0).\n"
            f"Format: CONFIDENCE: <number>\nSOLUTION: <your solution>"
        )
        response = self.node.intelligence.generate(prompt, max_new_tokens=512)

        # Parse confidence
        confidence = 0.5
        solution = response
        for line in response.split("\n"):
            if line.strip().upper().startswith("CONFIDENCE:"):
                try:
                    confidence = float(line.split(":", 1)[1].strip())
                    confidence = max(0.0, min(1.0, confidence))
                except (ValueError, IndexError):
                    pass
            elif line.strip().upper().startswith("SOLUTION:"):
                solution = line.split(":", 1)[1].strip()

        return Proposal(
            agent_type=agent_type,
            solution=solution,
            confidence=confidence,
        )

    async def _critique(self, critic: Proposal, target: Proposal) -> str:
        prompt = (
            f"You are a {critic.agent_type} reviewing a {target.agent_type}'s solution.\n"
            f"Solution: {target.solution[:500]}\n\n"
            f"Provide a brief critique (1-2 sentences). Note flaws or agree if correct."
        )
        return self.node.intelligence.generate(prompt, max_new_tokens=128)
