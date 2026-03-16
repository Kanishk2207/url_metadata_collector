"""Async task queue backed by ``asyncio.Queue`` and ``create_task`` workers."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

from app.core.logging import get_logger

logger = get_logger(__name__)


class AsyncTaskQueue:
    """In-process async task queue implementing ``TaskQueueProtocol``.

    * Uses ``asyncio.Queue`` for ordered, bounded task delivery.
    * Spawns *N* worker coroutines via ``asyncio.create_task``.
    * De-duplicates in-flight URLs with an internal ``set`` + ``asyncio.Lock``.
    * Supports graceful shutdown: drains the queue, then cancels workers.
    """

    def __init__(self, max_size: int = 1000) -> None:
        self._queue: asyncio.Queue[str] = asyncio.Queue(maxsize=max_size)
        self._in_progress: set[str] = set()
        self._lock = asyncio.Lock()
        self._workers: list[asyncio.Task[None]] = []
        self._handler: Callable[[str], Awaitable[None]] | None = None

    async def enqueue(self, url: str) -> bool:
        async with self._lock:
            if url in self._in_progress:
                logger.debug("URL already in-flight, skipping: %s", url)
                return False
            self._in_progress.add(url)

        await self._queue.put(url)
        logger.info("Enqueued URL for background fetch: %s", url)
        return True

    async def start(
        self,
        num_workers: int,
        handler: Callable[[str], Awaitable[None]],
    ) -> None:
        self._handler = handler
        for i in range(num_workers):
            task = asyncio.create_task(self._worker(i))
            self._workers.append(task)
        logger.info("Started %d background workers", num_workers)

    async def shutdown(self) -> None:
        logger.info("Shutting down task queue — draining remaining items…")
        await self._queue.join()

        for task in self._workers:
            task.cancel()

        results = await asyncio.gather(*self._workers, return_exceptions=True)
        for r in results:
            if isinstance(r, Exception) and not isinstance(r, asyncio.CancelledError):
                logger.error("Worker raised during shutdown: %s", r)

        self._workers.clear()
        logger.info("Task queue shut down cleanly")

    @property
    def pending_count(self) -> int:
        return self._queue.qsize()

    async def _worker(self, worker_id: int) -> None:
        logger.debug("Worker-%d started", worker_id)
        while True:
            url = await self._queue.get()
            try:
                if self._handler is not None:
                    await self._handler(url)
            except Exception:
                logger.exception("Worker-%d failed processing %s", worker_id, url)
            finally:
                async with self._lock:
                    self._in_progress.discard(url)
                self._queue.task_done()
