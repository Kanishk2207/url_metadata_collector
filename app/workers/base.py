"""Abstract interface for task queue backends.

The service layer depends only on ``TaskQueueProtocol``.  The current
implementation uses ``asyncio.Queue`` (see ``task_queue.py``).  To migrate
to Celery, Dramatiq, or any other broker, implement a new class satisfying
this protocol and swap it in the lifespan wiring — no service-layer changes
required.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Protocol, runtime_checkable


@runtime_checkable
class TaskQueueProtocol(Protocol):
    """Minimal contract every task-queue backend must satisfy."""

    async def enqueue(self, url: str) -> bool:
        """Submit *url* for background processing.

        Returns ``True`` if the URL was newly enqueued, ``False`` if it
        was already in-flight (de-duplication).
        """
        ...

    async def start(
        self,
        num_workers: int,
        handler: Callable[[str], Awaitable[None]],
    ) -> None:
        """Spin up worker consumers.  Called once during app startup."""
        ...

    async def shutdown(self) -> None:
        """Gracefully drain pending work and stop workers."""
        ...

    @property
    def pending_count(self) -> int:
        """Number of items waiting in the queue (approximate)."""
        ...
