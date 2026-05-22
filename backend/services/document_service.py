import os
import uuid
import asyncio
from backend.core.logger import get_logger
import time
from typing import Optional, Dict, Any
from concurrent.futures import ThreadPoolExecutor

from backend.rag import DocumentIngestionPipeline
from backend.rag import IngestResult
from backend.api.schemas.document import DocumentStatus, DocumentIngestResult

logger = get_logger(__name__)

_ingest_tasks: Dict[str, Dict[str, Any]] = {}


class DocumentService:
    def __init__(self):
        self._pipeline: Optional[DocumentIngestionPipeline] = None
        self._executor = ThreadPoolExecutor(max_workers=2)

    def _get_pipeline(self) -> DocumentIngestionPipeline:
        if self._pipeline is None:
            self._pipeline = DocumentIngestionPipeline()
        return self._pipeline

    async def ingest_document(
            self,
            file_path: str,
            task_id: Optional[str] = None,
            index_name: Optional[str] = None
    ) -> DocumentIngestResult:

        task_id = task_id or str(uuid.uuid4())[:8]
        file_name = os.path.basename(file_path)

        _ingest_tasks[task_id] = {
            "status": DocumentStatus.PROCESSING,
            "stage": "init",
            "file_name": file_name,
            "start_time": time.time()
        }

        logger.info(
            f"开始导入文档 | 任务ID: {task_id} | 文件名: {file_name}"
        )

        if not os.path.exists(file_path):
            _ingest_tasks[task_id]["status"] = DocumentStatus.FAILED
            _ingest_tasks[task_id]["error"] = "文件不存在"
            logger.error(
                f"文档导入失败 | 任务ID: {task_id} | 文件不存在: {file_path}"
            )
            return DocumentIngestResult(
                task_id=task_id,
                file_name=file_name,
                index_name="",
                status=DocumentStatus.FAILED,
                error_message="文件不存在"
            )

        try:
            loop = asyncio.get_running_loop()
            pipeline = self._get_pipeline()

            _ingest_tasks[task_id]["stage"] = "processing"

            result: IngestResult = await loop.run_in_executor(
                self._executor,
                pipeline.run,
                file_path
            )

            if result and result.status == "SUCCESS":
                _ingest_tasks[task_id]["status"] = DocumentStatus.COMPLETED
                _ingest_tasks[task_id]["result"] = {
                    "inserted_count": result.inserted_count,
                    "index_name": result.index_name
                }

                logger.info(
                    f"文档导入完成 | 任务ID: {task_id} | 文件名: {file_name} | "
                    f"导入数量: {result.inserted_count} | 耗时: {result.duration_seconds}s"
                )

                return DocumentIngestResult(
                    task_id=task_id,
                    file_name=file_name,
                    index_name=result.index_name,
                    inserted_count=result.inserted_count,
                    duration_seconds=result.duration_seconds,
                    status=DocumentStatus.COMPLETED
                )
            else:
                raise Exception("处理失败，未返回有效结果")

        except Exception as e:
            _ingest_tasks[task_id]["status"] = DocumentStatus.FAILED
            _ingest_tasks[task_id]["error"] = str(e)

            logger.error(
                f"文档导入失败 | 任务ID: {task_id} | 文件名: {file_name} | 错误: {type(e).__name__}: {str(e)}",
                exc_info=True
            )

            return DocumentIngestResult(
                task_id=task_id,
                file_name=file_name,
                index_name="",
                status=DocumentStatus.FAILED,
                error_message=str(e)
            )

    def get_task_status(self, task_id: str) -> Optional[Dict[str, Any]]:
        return _ingest_tasks.get(task_id)

    def list_tasks(self) -> Dict[str, Dict[str, Any]]:
        return _ingest_tasks


_document_service: Optional[DocumentService] = None


def get_document_service() -> DocumentService:
    global _document_service
    if _document_service is None:
        _document_service = DocumentService()
    return _document_service
