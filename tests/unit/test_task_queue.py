import asyncio

import pytest

from app.workers.base import TaskQueueProtocol
from app.workers.task_queue import AsyncTaskQueue


@pytest.mark.asyncio
class TestAsyncTaskQueue:
    async def test_satisfies_protocol(self) -> None:
        queue = AsyncTaskQueue(max_size=10)
        assert isinstance(queue, TaskQueueProtocol)

    async def test_enqueue_and_process(self) -> None:
        processed: list[str] = []

        async def handler(url: str) -> None:
            processed.append(url)

        queue = AsyncTaskQueue(max_size=10)
        await queue.start(num_workers=2, handler=handler)

        assert await queue.enqueue("https://example.com") is True
        assert await queue.enqueue("https://other.com") is True

        await queue.shutdown()
        assert sorted(processed) == [
            "https://example.com",
            "https://other.com",
        ]

    async def test_deduplication(self) -> None:
        call_count = 0
        proceed = asyncio.Event()

        async def slow_handler(url: str) -> None:
            nonlocal call_count
            call_count += 1
            await proceed.wait()

        queue = AsyncTaskQueue(max_size=10)
        await queue.start(num_workers=1, handler=slow_handler)

        assert await queue.enqueue("https://example.com") is True
        await asyncio.sleep(0.05)
        assert await queue.enqueue("https://example.com") is False

        proceed.set()
        await queue.shutdown()
        assert call_count == 1

    async def test_url_can_be_requeued_after_completion(self) -> None:
        processed: list[str] = []

        async def handler(url: str) -> None:
            processed.append(url)

        queue = AsyncTaskQueue(max_size=10)
        await queue.start(num_workers=1, handler=handler)

        await queue.enqueue("https://example.com")
        await asyncio.sleep(0.05)

        result = await queue.enqueue("https://example.com")
        assert result is True

        await queue.shutdown()
        assert len(processed) == 2

    async def test_handler_exception_does_not_crash_worker(self) -> None:
        call_count = 0

        async def flaky_handler(url: str) -> None:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise RuntimeError("boom")

        queue = AsyncTaskQueue(max_size=10)
        await queue.start(num_workers=1, handler=flaky_handler)

        await queue.enqueue("https://fail.com")
        await asyncio.sleep(0.05)
        await queue.enqueue("https://succeed.com")

        await queue.shutdown()
        assert call_count == 2

    async def test_pending_count(self) -> None:
        proceed = asyncio.Event()

        async def blocked_handler(url: str) -> None:
            await proceed.wait()

        queue = AsyncTaskQueue(max_size=10)
        await queue.start(num_workers=1, handler=blocked_handler)

        await queue.enqueue("https://a.com")
        await asyncio.sleep(0.05)
        await queue.enqueue("https://b.com")

        assert queue.pending_count >= 1

        proceed.set()
        await queue.shutdown()
