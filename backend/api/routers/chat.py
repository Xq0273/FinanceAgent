from backend.core.logger import get_logger
import time

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from backend.api.deps import get_chat_service
from backend.api.schemas import ChatRequest, ApprovalRequest, ChatResponse
from backend.services.chat_service import ChatService
from backend.core.factory import get_redis

logger = get_logger(__name__)

router = APIRouter(prefix="/chat", tags=["智能对话"])

LOCK_PREFIX = "lock:session:"
LOCK_TTL = 120


async def acquire_session_lock(session_id: str) -> bool:
    """Redis SET NX 分布式锁"""
    redis = await get_redis()
    key = f"{LOCK_PREFIX}{session_id}"
    ok = await redis.set(key, str(time.time()), nx=True, ex=LOCK_TTL)
    return bool(ok)


async def release_session_lock(session_id: str):
    try:
        redis = await get_redis()
        await redis.delete(f"{LOCK_PREFIX}{session_id}")
    except Exception:
        pass


@router.post("/stream")
async def chat_stream_endpoint(
        request: ChatRequest,
        chat_service: ChatService = Depends(get_chat_service),
):
    session_id = request.session_id

    if not await acquire_session_lock(session_id):
        raise HTTPException(status_code=429, detail="该会话正在处理中，请等待完成。")

    async def locked_stream():
        try:
            async for chunk in chat_service.stream_chat(
                    query=request.query,
                    session_id=request.session_id,
                    user_id=request.user_id,
            ):
                yield chunk
        except Exception as e:
            logger.error(f"流式输出异常: {e}", exc_info=True)
            yield f"data: {{\"error\": \"{str(e)}\"}}\n\n"
        finally:
            await release_session_lock(session_id)

    return StreamingResponse(locked_stream(), media_type="text/event-stream")


@router.post("/sync", response_model=ChatResponse)
async def chat_sync_endpoint(
        request: ChatRequest,
        chat_service: ChatService = Depends(get_chat_service),
):
    return await chat_service.chat(
        query=request.query,
        session_id=request.session_id,
        user_id=request.user_id,
    )


@router.post("/approve")
async def chat_approve_endpoint(
        request: ApprovalRequest,
        chat_service: ChatService = Depends(get_chat_service),
):
    async def approve_stream():
        try:
            async for chunk in chat_service.approve_workflow(
                session_id=request.session_id,
                is_approved=request.is_approved,
                user_id=request.user_id,
                feedback=request.feedback,
            ):
                yield chunk
        except Exception as e:
            logger.error(f"审批流异常: {e}", exc_info=True)
            yield f"data: {{\"error\": \"审批异常: {type(e).__name__}\"}}\n\n"
            yield f"data: {{\"done\": True}}\n\n"

    return StreamingResponse(approve_stream(), media_type="text/event-stream")
