"""
Agent System — Task-Oriented Autonomous Agents

Agents implement the Plan → Execute → Verify → Refine loop.
Each agent type specializes in a domain (coding, optimization, learning).
The AgentPool coordinates multi-agent collaboration.
"""

from hail.agents.base import Agent, TaskGoal, AgentResult
from hail.agents.pool import AgentPool

__all__ = ["Agent", "TaskGoal", "AgentResult", "AgentPool"]
