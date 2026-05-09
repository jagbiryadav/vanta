from __future__ import annotations

import asyncio
import os

from assistant.utils.status import get_status


async def wait_for_push_to_talk() -> None:
    if os.name == "nt":
        await asyncio.to_thread(_wait_windows_ctrl_space_or_enter)
    else:
        await asyncio.to_thread(input, "Press Enter and speak...")


def _wait_windows_ctrl_space_or_enter() -> None:
    import msvcrt

    get_status().hint("Ctrl+Space / Enter - Speak")
    while True:
        key = msvcrt.getwch()
        if key in ("\r", "\n", "\x00"):
            return
