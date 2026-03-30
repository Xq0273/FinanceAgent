import asyncio

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
import logging
from backend.api.schemas import ChatRequest, ApprovalRequest, ChatResponse
from backend.api.deps import get_chat_service
from backend.services.chat_service import ChatService
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["智能对话"])

SESSION_LOCKS = {}


def get_session_lock(session_id: str) -> asyncio.Lock:
    """获取指定会话的独立锁（如果不存在则动态创建）"""
    if session_id not in SESSION_LOCKS:
        SESSION_LOCKS[session_id] = asyncio.Lock()
    return SESSION_LOCKS[session_id]


@router.post("/stream")
async def chat_stream_endpoint(
        request: ChatRequest,
        chat_service: ChatService = Depends(get_chat_service)
):
    """
    流式对话接口
    """
    session_id = request.session_id
    lock = get_session_lock(session_id)
    if lock.locked():
        logger.warning(f"🛡️ [Session Lock] 拦截并发请求！会话 {session_id} 正在处理中。")
        raise HTTPException(
            status_code=429,
            detail="当前对话正在大脑飞速运转中，请等待回复完成后再发送新消息哦！"
        )

    async def locked_stream_generator():
        async with lock:
            try:
                async for chunk in chat_service.stream_chat(
                        query=request.query,
                        session_id=request.session_id,
                        user_id=request.user_id
                ):
                    yield chunk

            except Exception as e:
                logger.error(f"❌ 流式输出中断: {e}", exc_info=True)
                yield f"data: 系统遇到了点小问题: {str(e)}\n\n"

    return StreamingResponse(
        locked_stream_generator(),
        media_type="text/event-stream"
    )


@router.post("/sync", response_model=ChatResponse)
async def chat_sync_endpoint(
        request: ChatRequest,
        chat_service: ChatService = Depends(get_chat_service)
):
    """
    非流式同步对话接口
    """
    result = await chat_service.chat(
        query=request.query,
        session_id=request.session_id,
        user_id=request.user_id
    )
    return result


@router.post("/approve")
async def chat_approve_endpoint(
        request: ApprovalRequest,
        chat_service: ChatService = Depends(get_chat_service)
):
    """
    人机协作审批接口 (流式 SSE 输出)
    """
    generator = chat_service.approve_workflow(
        session_id=request.session_id,
        is_approved=request.is_approved,
        user_id=request.user_id
    )

    return StreamingResponse(generator, media_type="text/event-stream")
