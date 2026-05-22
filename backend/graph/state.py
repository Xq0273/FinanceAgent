import operator
from typing import Annotated, Sequence, TypedDict
from langchain_core.messages import BaseMessage


class AgentState(TypedDict):
    # 输入
    user_query: str
    memory_context: str

    # 对话
    messages: Annotated[Sequence[BaseMessage], operator.add]

    # 路由控制（orchestrator/dispatcher 写入）
    next_action: str          # dispatch | monitor | answer | end

    # 任务规划与执行
    plan: list[dict]          # [TaskSpec] — 每个 task 同时包含规格和结果
    current_task: dict        # 当前正在执行的 TaskSpec（单任务兼容）
    current_tasks: list[dict] # 当前批次并行执行的任务列表

    # 执行控制
    step_count: int
    no_progress_count: int
    replan_count: int
    awaiting_user_response: bool

    # 检索与分析数据（子智能体写入，writer 读取）
    research_data: dict       # {company: {year: {metrics, chunks, sources}}}
    analysis_data: dict       # {company: {year: {metric: {value, ...}}}}

    # 产出
    report_draft: str
    final_output: str
    needs_human_review: bool

    # 审核（writer 人工审核环路）
    review_status: str        # "" | "pending" | "approved" | "rejected"
    review_comment: str       # 审核反馈（驳回时）
    draft_metadata: dict      # {title, sections, references, word_count, version}
    writer_attempt: int       # 当前重写次数（max 3）

    # 编排器内部追踪
    _prev_done_count: int        # 上一轮已完成任务数（检测无进展用）
