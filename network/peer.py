"""
Peer-to-Peer Network Layer

Enables HAIL nodes to discover each other and collaborate.
Uses simple TCP connections with JSON protocol.
Supports mDNS discovery on local networks.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Optional, TYPE_CHECKING

from hail.network.protocol import (
    Message, MessageType, NodeCapabilities,
    create_ping, create_pong, create_task_request, create_task_result,
)

if TYPE_CHECKING:
    from hail.core.node import Node

logger = logging.getLogger(__name__)


@dataclass
class PeerInfo:
    node_id: str
    host: str
    port: int
    capabilities: Optional[NodeCapabilities] = None
    last_seen: float = field(default_factory=time.time)
    latency_ms: float = 0.0

    @property
    def is_stale(self) -> bool:
        return time.time() - self.last_seen > 120  # 2 minutes


class PeerNetwork:
    """
    Manages peer discovery and communication.

    On start:
      1. Listen for incoming connections
      2. Discover peers via mDNS or static list
      3. Exchange capabilities
    """

    def __init__(self, node: "Node"):
        self.node = node
        self._peers: dict[str, PeerInfo] = {}
        self._server: Optional[asyncio.Server] = None
        self._running = False
        self._port = node.config.network.listen_port

    @property
    def peer_count(self) -> int:
        return len([p for p in self._peers.values() if not p.is_stale])

    async def start(self):
        """Start listening and discover peers."""
        self._running = True
        try:
            self._server = await asyncio.start_server(
                self._handle_connection, "0.0.0.0", self._port,
            )
            logger.info(f"Network listening on port {self._port}")
        except OSError as e:
            logger.warning(f"Could not start network listener: {e}")
            return

        # Discover peers
        asyncio.ensure_future(self._discovery_loop())
        asyncio.ensure_future(self._heartbeat_loop())

    async def stop(self):
        self._running = False
        if self._server:
            self._server.close()
            await self._server.wait_closed()

    async def _handle_connection(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        """Handle an incoming peer connection."""
        try:
            # Read length prefix
            length_bytes = await asyncio.wait_for(reader.readexactly(4), timeout=10)
            length = int.from_bytes(length_bytes, "big")
            if length > 1_000_000:  # 1MB max message
                writer.close()
                return

            data = await asyncio.wait_for(reader.readexactly(length), timeout=30)
            msg = Message.deserialize(data)

            response = await self._process_message(msg)
            if response:
                writer.write(response.serialize())
                await writer.drain()
        except Exception as e:
            logger.debug(f"Connection error: {e}")
        finally:
            writer.close()

    async def _process_message(self, msg: Message) -> Optional[Message]:
        if msg.msg_type == MessageType.PING.value:
            return create_pong(self.node.node_id, msg.msg_id)

        elif msg.msg_type == MessageType.NODE_INFO.value:
            caps = NodeCapabilities.from_dict(msg.payload)
            self._peers[msg.sender_id] = PeerInfo(
                node_id=msg.sender_id,
                host=msg.payload.get("host", "unknown"),
                port=msg.payload.get("port", self._port),
                capabilities=caps,
            )
            # Reply with our info
            return Message(
                msg_type=MessageType.NODE_INFO.value,
                sender_id=self.node.node_id,
                reply_to=msg.msg_id,
                payload=self._our_capabilities().to_dict(),
            )

        elif msg.msg_type == MessageType.TASK_REQUEST.value:
            # Execute task from peer
            result = await self._handle_remote_task(msg)
            return create_task_result(
                self.node.node_id, msg.msg_id,
                result=result, success=True,
            )

        elif msg.msg_type == MessageType.SKILL_SHARE.value:
            # Receive a shared skill from a peer
            from hail.memory.skills import Skill
            try:
                skill = Skill.from_dict(msg.payload)
                # Only accept skills with decent reliability
                if skill.reliability >= 0.5:
                    existing = self.node.memory.skills.get(skill.name)
                    if not existing or existing.reliability < skill.reliability:
                        self.node.memory.skills.save(skill)
                        logger.info(f"Received skill from peer: {skill.name}")
            except Exception as e:
                logger.debug(f"Failed to import shared skill: {e}")
            return None

        elif msg.msg_type == MessageType.SKILL_REQUEST.value:
            query = msg.payload.get("query", "")
            results = self.node.memory.skills.search(query, limit=1)
            skill_data = results[0].to_dict() if results else None
            return Message(
                msg_type=MessageType.SKILL_RESPONSE.value,
                sender_id=self.node.node_id,
                reply_to=msg.msg_id,
                payload={"skill": skill_data},
            )

        elif msg.msg_type == MessageType.CAPABILITY_QUERY.value:
            return Message(
                msg_type=MessageType.CAPABILITY_RESPONSE.value,
                sender_id=self.node.node_id,
                reply_to=msg.msg_id,
                payload=self._our_capabilities().to_dict(),
            )

        return None

    async def _handle_remote_task(self, msg: Message) -> str:
        """Execute a task requested by a peer."""
        task_desc = msg.payload.get("task", "")
        try:
            result = await self.node.execute(task_desc)
            return result
        except Exception as e:
            return f"Remote execution failed: {e}"

    def _our_capabilities(self) -> NodeCapabilities:
        profile = self.node.profile
        model = self.node.intelligence.current_model if self.node._intelligence else None
        return NodeCapabilities(
            node_id=self.node.node_id,
            tier=profile.tier.name,
            ram_available_mb=profile.ram_available_mb,
            gpu_available=profile.gpu_available,
            vram_available_mb=profile.total_vram_mb,
            loaded_model=model,
            max_concurrent_tasks=self.node.scheduler.max_concurrent,
        )

    async def send_to_peer(self, peer_id: str, msg: Message) -> Optional[Message]:
        """Send a message to a specific peer and get the response."""
        peer = self._peers.get(peer_id)
        if not peer or peer.is_stale:
            return None

        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(peer.host, peer.port), timeout=5
            )
            writer.write(msg.serialize())
            await writer.drain()

            # Read response
            length_bytes = await asyncio.wait_for(reader.readexactly(4), timeout=30)
            length = int.from_bytes(length_bytes, "big")
            data = await asyncio.wait_for(reader.readexactly(length), timeout=30)
            response = Message.deserialize(data)

            writer.close()
            peer.last_seen = time.time()
            return response
        except Exception as e:
            logger.debug(f"Failed to reach peer {peer_id}: {e}")
            return None

    async def delegate_task(self, task_description: str, prefer_gpu: bool = False) -> Optional[str]:
        """Find a capable peer and delegate a task to it."""
        best_peer = None
        best_score = -1

        for peer in self._peers.values():
            if peer.is_stale or not peer.capabilities:
                continue
            score = 0
            if prefer_gpu and peer.capabilities.gpu_available:
                score += 10
            score += peer.capabilities.ram_available_mb / 1024
            if score > best_score:
                best_score = score
                best_peer = peer

        if not best_peer:
            return None

        msg = create_task_request(self.node.node_id, task_description)
        response = await self.send_to_peer(best_peer.node_id, msg)
        if response and response.payload.get("success"):
            return response.payload.get("result")
        return None

    async def _discovery_loop(self):
        """Periodically discover new peers."""
        while self._running:
            # Try static bootstrap peers
            for addr in self.node.config.network.bootstrap_peers:
                try:
                    host, port = addr.rsplit(":", 1)
                    port = int(port)
                    await self._probe_peer(host, port)
                except (ValueError, Exception) as e:
                    logger.debug(f"Discovery probe failed for {addr}: {e}")
            await asyncio.sleep(30)

    async def _probe_peer(self, host: str, port: int):
        """Probe a potential peer."""
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(host, port), timeout=5
            )
            msg = Message(
                msg_type=MessageType.NODE_INFO.value,
                sender_id=self.node.node_id,
                payload={
                    **self._our_capabilities().to_dict(),
                    "host": "0.0.0.0",
                    "port": self._port,
                },
            )
            writer.write(msg.serialize())
            await writer.drain()

            length_bytes = await asyncio.wait_for(reader.readexactly(4), timeout=10)
            length = int.from_bytes(length_bytes, "big")
            data = await asyncio.wait_for(reader.readexactly(length), timeout=10)
            response = Message.deserialize(data)

            if response.msg_type == MessageType.NODE_INFO.value:
                caps = NodeCapabilities.from_dict(response.payload)
                self._peers[response.sender_id] = PeerInfo(
                    node_id=response.sender_id,
                    host=host,
                    port=port,
                    capabilities=caps,
                )
                logger.info(f"Discovered peer: {response.sender_id} at {host}:{port}")

            writer.close()
        except Exception:
            pass

    async def _heartbeat_loop(self):
        """Ping peers periodically to check liveness."""
        while self._running:
            stale = [pid for pid, p in self._peers.items() if p.is_stale]
            for pid in stale:
                del self._peers[pid]

            for peer_id, peer in list(self._peers.items()):
                start = time.time()
                response = await self.send_to_peer(
                    peer_id, create_ping(self.node.node_id)
                )
                if response:
                    peer.latency_ms = (time.time() - start) * 1000
                    peer.last_seen = time.time()

            await asyncio.sleep(60)

    # ── Skill Sharing ──────────────────────────────────────

    async def share_skill(self, skill_name: str):
        """Share a local skill with all connected peers."""
        skill = self.node.memory.skills.get(skill_name)
        if not skill:
            return

        msg = Message(
            msg_type=MessageType.SKILL_SHARE.value,
            sender_id=self.node.node_id,
            payload=skill.to_dict(),
        )

        for peer_id in list(self._peers.keys()):
            await self.send_to_peer(peer_id, msg)

    async def request_skill(self, query: str) -> Optional[dict]:
        """Ask peers for a skill matching a query."""
        msg = Message(
            msg_type=MessageType.SKILL_REQUEST.value,
            sender_id=self.node.node_id,
            payload={"query": query},
        )

        for peer_id, peer in list(self._peers.items()):
            if peer.is_stale:
                continue
            response = await self.send_to_peer(peer_id, msg)
            if response and response.payload.get("skill"):
                return response.payload["skill"]
        return None

    def list_peers(self) -> list[dict]:
        return [
            {
                "node_id": p.node_id,
                "host": p.host,
                "port": p.port,
                "tier": p.capabilities.tier if p.capabilities else "unknown",
                "latency_ms": round(p.latency_ms, 1),
                "stale": p.is_stale,
            }
            for p in self._peers.values()
        ]
