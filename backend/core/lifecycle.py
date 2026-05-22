import asyncio
from backend.core.logger import get_logger
from enum import Enum

logger = get_logger(__name__)


class DegradationLevel(int, Enum):
    NONE = 0
    PARTIAL = 1
    DEGRADED = 2
    UNAVAILABLE = 3


class BackgroundTaskManager:
    def __init__(self):
        self._tasks: set[asyncio.Task] = set()

    def run(self, coro) -> asyncio.Task:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def drain(self, timeout: int = 10):
        if self._tasks:
            done, pending = await asyncio.wait(
                self._tasks, timeout=timeout, return_when=asyncio.FIRST_COMPLETED
            )
            for task in pending:
                task.cancel()


