"""
scraper_sse_stream.py — Real-Time Streaming Server-Sent Events (SSE) Bus.

Provides low-latency, event-driven pricing telemetry for algorithmic trading,
procurement desks, and live consumer price radar dashboards.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any, AsyncGenerator, Dict, Set

logger = logging.getLogger("pricehound.sse_stream")


class ScraperEventBus:
    """
    In-memory async broadcast event bus for streaming pricing and restock events.
    """

    def __init__(self):
        self._subscribers: Set[asyncio.Queue] = set()
        self._lock = asyncio.Lock()

    async def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        async with self._lock:
            self._subscribers.add(q)
        return q

    async def unsubscribe(self, q: asyncio.Queue) -> None:
        async with self._lock:
            self._subscribers.discard(q)

    async def publish(self, event_type: str, data: Dict[str, Any]) -> None:
        """
        Broadcasts an event to all connected SSE clients.
        """
        payload = {
            "event": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": data,
        }
        msg = f"event: {event_type}\ndata: {json.dumps(payload)}\n\n"

        async with self._lock:
            subs = list(self._subscribers)

        for q in subs:
            try:
                q.put_nowait(msg)
            except asyncio.QueueFull:
                # Discard slow consumers to avoid memory buildup
                pass

    async def event_generator(self, client_queue: asyncio.Queue) -> AsyncGenerator[str, None]:
        """
        Yields formatted SSE strings. Sends keep-alive heartbeats every 15 seconds.
        """
        try:
            # Initial connection confirmation
            yield f"event: connected\ndata: {json.dumps({'status': 'stream_active', 'timestamp': datetime.now(timezone.utc).isoformat()})}\n\n"
            while True:
                try:
                    msg = await asyncio.wait_for(client_queue.get(), timeout=15.0)
                    yield msg
                except asyncio.TimeoutError:
                    # Heartbeat comment to keep HTTP connection alive
                    yield ": ping\n\n"
        finally:
            await self.unsubscribe(client_queue)


scraper_event_bus = ScraperEventBus()
