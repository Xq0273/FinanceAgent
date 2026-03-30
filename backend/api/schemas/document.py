from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
from enum import Enum


class DocumentStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class DocumentIngestRequest(BaseModel):
    file_path: str = Field(..., description="文档绝对路径")
    index_name: Optional[str] = Field(default=None, description="目标索引名称，默认使用配置")
    overwrite: bool = Field(default=False, description="是否覆盖已存在的文档")


class DocumentIngestResponse(BaseModel):
    task_id: str = Field(..., description="任务ID")
    file_name: str = Field(..., description="文件名")
    status: DocumentStatus = Field(..., description="处理状态")
    message: str = Field(default="", description="状态消息")


class DocumentIngestResult(BaseModel):
    task_id: str = Field(..., description="任务ID")
    file_name: str = Field(..., description="文件名")
    index_name: str = Field(..., description="索引名称")
    inserted_count: int = Field(default=0, description="插入的文档块数量")
    duration_seconds: float = Field(default=0.0, description="处理耗时(秒)")
    status: DocumentStatus = Field(..., description="处理状态")
    error_message: Optional[str] = Field(default=None, description="错误信息")


class DocumentInfo(BaseModel):
    file_name: str = Field(..., description="文件名")
    file_path: str = Field(..., description="文件路径")
    file_size: int = Field(..., description="文件大小(字节)")
    created_at: datetime = Field(..., description="创建时间")


class IngestProgress(BaseModel):
    task_id: str = Field(..., description="任务ID")
    stage: str = Field(..., description="当前阶段: parse/chunk/embed/ingest")
    stage_num: int = Field(..., description="当前阶段序号")
    total_stages: int = Field(default=4, description="总阶段数")
    progress_percent: float = Field(..., description="进度百分比")
    message: str = Field(default="", description="进度消息")


class BatchIngestRequest(BaseModel):
    file_paths: List[str] = Field(..., description="文档路径列表", min_length=1, max_length=10)
    index_name: Optional[str] = Field(default=None, description="目标索引名称")


class BatchIngestResponse(BaseModel):
    batch_id: str = Field(..., description="批次ID")
    total_files: int = Field(..., description="总文件数")
    task_ids: List[str] = Field(..., description="任务ID列表")
    status: DocumentStatus = Field(..., description="批次状态")