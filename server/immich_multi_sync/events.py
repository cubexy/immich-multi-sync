import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager


class PendingIds(asyncio.Queue[int]):
    """Holds every id once, so a slow reader never falls behind."""

    def _init(self, maxsize: int):
        self._queue = {}

    def _put(self, item: int):
        self._queue[item] = None

    def _get(self) -> int:
        item = next(iter(self._queue))
        del self._queue[item]
        return item


class EventBus:
    def __init__(self):
        self._queues: set[PendingIds] = set()

    @asynccontextmanager
    async def subscribe(self) -> AsyncIterator[asyncio.Queue[int]]:
        queue = PendingIds()
        self._queues.add(queue)
        try:
            yield queue
        finally:
            self._queues.discard(queue)

    def publish(self, sync_id: int) -> None:
        for queue in self._queues:
            queue.put_nowait(sync_id)
