from typing import Optional
from backend.agent.graph import get_workflow
from backend.services.chat_service import ChatService
from langgraph.checkpoint.memory import MemorySaver
from fastapi import HTTPException

# _workflow_app: Optional[ChatService] = None


# async def get_chat_service() -> ChatService:
#     """获取 ChatService 依赖"""
#     global _workflow_app
#     if _workflow_app is None:
#         checkpointer = MemorySaver()
#         # 构建工作流
#         workflow = await get_workflow(checkpointer=checkpointer)
#         # 创建 ChatService
#         _workflow_app = ChatService(workflow)
#     return _workflow_app


_chat_service: Optional[ChatService] = None


async def init_chat_service():
    """在系统启动时被强制调用，执行加载"""
    global _chat_service
    checkpointer = MemorySaver()
    workflow = await get_workflow(checkpointer=checkpointer)
    _chat_service = ChatService(workflow)
    await _chat_service.initialize()


async def get_chat_service() -> ChatService:
    """供路由使用，直接返回已加载好的实例"""
    global _chat_service
    if _chat_service is None:
        raise HTTPException(status_code=503, detail="系统模型正在预热中，请稍后再试...")
    return _chat_service
