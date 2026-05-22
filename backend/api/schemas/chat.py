from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone


class ChatMessage(BaseModel):
    """单条聊天消息"""
    role: str = Field(description="消息角色: user/assistant/system")
    content: str = Field(description="消息内容")
    timestamp: Optional[datetime] = Field(default_factory=lambda: datetime.now(timezone.utc), description="时间戳")


class ChatRequest(BaseModel):
    """聊天请求模型"""
    query: str = Field(..., description="用户问题", min_length=1, max_length=2000)
    session_id: str = Field(default="default", description="会话ID")
    user_id: Optional[str] = Field(default=None, description="用户ID")
    stream: bool = Field(default=True, description="是否流式响应")


class ApprovalRequest(BaseModel):
    """人工审批请求模型"""
    session_id: str = Field(..., description="被挂起的会话ID（必须与提问时一致）")
    is_approved: bool = Field(default=True, description="是否同意放行生成最终研报 (True: 同意, False: 拒绝/取消)")
    user_id: Optional[str] = None
    feedback: str = Field(default="", description="驳回时提供的修改意见")


class ChatResponse(BaseModel):
    """同步聊天响应模型"""
    status: str = Field(description="状态码: completed(完成) / requires_approval(需审批挂起) / error(错误)")
    session_id: str = Field(description="会话ID")
    answer: Optional[str] = Field(default=None, description="最终交付的回答内容（completed时有值）")
    message: Optional[str] = Field(default=None, description="系统提示信息")
    draft_content: Optional[str] = Field(default=None, description="需要用户审批的研报草稿（requires_approval时有值）")
    sources: Optional[List[Dict[str, Any]]] = Field(default=None, description="参考来源")


class StreamChunk(BaseModel):
    """流式响应块 (前端约定解析结构)"""
    content: Optional[str] = Field(default=None, description="大管家输出的增量文字")
    agent_status: Optional[str] = Field(default=None, description="当前运行的智能体状态播报")
    status: Optional[str] = Field(default=None, description="触发断点时的状态 (如 requires_approval)")
    draft_content: Optional[str] = Field(default=None, description="触发断点时传给前端的草稿")
    done: bool = Field(default=False, description="是否结束")
    error: Optional[str] = Field(default=None, description="错误信息")


class ChatHistoryItem(BaseModel):
    """会话历史条目"""
    session_id: str
    query: str
    answer: str
    timestamp: datetime


class SessionInfo(BaseModel):
    """会话信息"""
    session_id: str
    user_id: Optional[str] = None
    message_count: int = 0
    created_at: datetime
    last_active_at: datetime
