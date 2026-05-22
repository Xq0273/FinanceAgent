from typing import Optional

from fastapi import HTTPException

from backend.core.harness import Harness
from backend.services.chat_service import ChatService

_harness: Optional[Harness] = None
_chat_service: Optional[ChatService] = None


async def init_harness():
    global _harness, _chat_service
    _harness = await Harness().start()
    _chat_service = ChatService(
        workflow=_harness.workflow,
        memory=_harness.resources.memory,
    )
    await _chat_service.initialize()


async def get_harness() -> Harness:
    global _harness
    if _harness is None:
        raise HTTPException(status_code=503, detail="系统正在预热中，请稍后...")
    return _harness


async def get_chat_service() -> ChatService:
    global _chat_service
    if _chat_service is None:
        raise HTTPException(status_code=503, detail="系统正在预热中，请稍后...")
    return _chat_service

