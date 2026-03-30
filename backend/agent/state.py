import operator
from typing import Annotated, Sequence, TypedDict, Optional
from langchain_core.messages import BaseMessage


# 全局主图状态
class GlobalState(TypedDict):
    query: str
    user_id: Optional[str]

    messages: Annotated[Sequence[BaseMessage], operator.add]
    short_term_summary: Optional[str]
    long_term_preferences: Optional[str]
    current_task: str
    research_count: int

    next_node: str
    has_system_error: bool
    needs_human_approval: bool
    collected_data: str  # 存放 Data Research Agent 的检索数据
    final_report: str  # 存放 Writer Subgraph 最终交付的研报内容


class WriterSubgraphState(TypedDict):
    current_task: str
    collected_data: str

    draft: str  # 当前不断迭代的草稿
    feedback: str  # 审计员给出的打回理由
    revision_number: int  # 记录重试次数

    audit_warning: str
    has_system_error: bool  # 标记是否发生底层代码崩溃
    needs_human_approval: bool
