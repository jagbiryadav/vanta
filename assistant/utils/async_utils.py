from __future__ import annotations

import asyncio
from collections.abc import Awaitable


async def cancel_safely(task: asyncio.Task[object] | None) -> None:
    if task is None or task.done():
        return
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        return


async def wait_with_timeout(awaitable: Awaitable[object], timeout: float) -> object:
    return await asyncio.wait_for(awaitable, timeout=timeout)
