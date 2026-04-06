"""
HAIL Network Protocol

Simple JSON-over-TCP protocol for peer communication.
Message types: PING, PONG, TASK_REQUEST, TASK_RESULT, SYNC_MEMORY, NODE_INFO.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Optional


class MessageType(Enum):
    PING = "ping"
    PONG = "pong"
    NODE_INFO = "node_info"
    TASK_REQUEST = "task_request"
    TASK_RESULT = "task_result"
    SYNC_MEMORY = "sync_memory"
    CAPABILITY_QUERY = "capability_query"
    CAPABILITY_RESPONSE = "capability_response"
    SKILL_SHARE = "skill_share"
    SKILL_REQUEST = "skill_request"
    SKILL_RESPONSE = "skill_response"


@dataclass
class Message:
    msg_type: str
    sender_id: str
    payload: dict = field(default_factory=dict)
    msg_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: float = field(default_factory=time.time)
    reply_to: Optional[str] = None

    def serialize(self) -> bytes:
        data = asdict(self)
        raw = json.dumps(data).encode("utf-8")
        # Length-prefixed: 4-byte big-endian length + payload
        length = len(raw).to_bytes(4, "big")
        return length + raw

    @classmethod
    def deserialize(cls, data: bytes) -> "Message":
        raw = json.loads(data.decode("utf-8"))
        return cls(**raw)


@dataclass
class NodeCapabilities:
    """What a node can contribute to the network."""
    node_id: str
    tier: str
    ram_available_mb: int
    gpu_available: bool
    vram_available_mb: int
    loaded_model: Optional[str] = None
    max_concurrent_tasks: int = 1
    specializations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "NodeCapabilities":
        return cls(**d)


def create_ping(sender_id: str) -> Message:
    return Message(msg_type=MessageType.PING.value, sender_id=sender_id)


def create_pong(sender_id: str, reply_to: str) -> Message:
    return Message(
        msg_type=MessageType.PONG.value,
        sender_id=sender_id,
        reply_to=reply_to,
    )


def create_task_request(sender_id: str, task_description: str, requirements: dict = None) -> Message:
    return Message(
        msg_type=MessageType.TASK_REQUEST.value,
        sender_id=sender_id,
        payload={
            "task": task_description,
            "requirements": requirements or {},
        },
    )


def create_task_result(sender_id: str, reply_to: str, result: str, success: bool) -> Message:
    return Message(
        msg_type=MessageType.TASK_RESULT.value,
        sender_id=sender_id,
        reply_to=reply_to,
        payload={"result": result, "success": success},
    )
