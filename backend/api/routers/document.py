import asyncio
import uuid
from pathlib import Path
from typing import List
from fastapi import APIRouter, HTTPException, UploadFile, File, Form

from backend.api.schemas.document import (
    DocumentIngestResponse,
    DocumentIngestResult,
    DocumentStatus,
    BatchIngestResponse
)
from backend.services.document_service import get_document_service
from backend.core.settings import settings

router = APIRouter(prefix="/document", tags=["文档处理"])

UPLOAD_DIR = settings.upload_dir
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}

_background_tasks: set[asyncio.Task] = set()


def _run_async(coro):
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    return task


@router.get("/status/{task_id}", response_model=DocumentIngestResult)
async def get_ingest_status(task_id: str):
    """任务状态查询"""
    doc_service = get_document_service()
    task_info = doc_service.get_task_status(task_id)

    if not task_info:
        raise HTTPException(status_code=404, detail=f"任务 {task_id} 不存在")

    result_data = task_info.get("result", {})

    return DocumentIngestResult(
        task_id=task_id,
        file_name=task_info.get("file_name", ""),
        index_name=result_data.get("index_name", ""),
        inserted_count=result_data.get("inserted_count", 0),
        duration_seconds=0.0,
        status=task_info.get("status", DocumentStatus.PENDING),
        error_message=task_info.get("error")
    )


@router.post("/upload_and_ingest", response_model=DocumentIngestResponse)
async def upload_and_ingest(
        file: UploadFile = File(...),
        index_name: str = Form("")
):
    """
    接收前端上传的文件，保存到本地后，丢入异步处理队列
    """
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"不支持的文件格式: {ext}")

    safe_filename = f"{uuid.uuid4().hex[:8]}_{file.filename}"
    save_path = UPLOAD_DIR / safe_filename

    try:
        def _write_file():
            with save_path.open("wb") as buffer:
                while content := file.file.read(1024 * 1024):
                    buffer.write(content)
        await asyncio.to_thread(_write_file)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"文件保存失败: {str(e)}")
    finally:
        await file.close()

    task_id = str(uuid.uuid4())[:8]
    doc_service = get_document_service()

    _run_async(
        doc_service.ingest_document(
            file_path=str(save_path.absolute()),
            task_id=task_id,
            index_name=index_name
        )
    )

    return DocumentIngestResponse(
        task_id=task_id,
        file_name=file.filename,
        status=DocumentStatus.PENDING,
        message="文件上传成功，已加入处理队列，请通过任务ID查询进度"
    )


@router.post("/upload_batch", response_model=BatchIngestResponse)
async def upload_batch_documents(
        files: List[UploadFile] = File(...),
        index_name: str = Form("")
):
    """
    批量上传文件并排队处理
    """
    batch_id = str(uuid.uuid4())[:8]
    doc_service = get_document_service()
    task_ids = []

    for file in files:
        ext = Path(file.filename).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            continue

        # 保存文件
        safe_filename = f"{uuid.uuid4().hex[:8]}_{file.filename}"
        save_path = UPLOAD_DIR / safe_filename

        try:
            def _write_file():
                with save_path.open("wb") as buffer:
                    while content := file.file.read(1024 * 1024):
                        buffer.write(content)
            await asyncio.to_thread(_write_file)
        except Exception as e:
            continue  # 保存失败跳过该文件
        finally:
            await file.close()

        # 添加到后台任务
        task_id = str(uuid.uuid4())[:8]
        task_ids.append(task_id)

        _run_async(
            doc_service.ingest_document(
                file_path=str(save_path.absolute()),
                task_id=task_id,
                index_name=index_name
            )
        )

    if not task_ids:
        raise HTTPException(status_code=400, detail="没有成功上传并创建任何有效任务")

    return BatchIngestResponse(
        batch_id=batch_id,
        total_files=len(files),
        task_ids=task_ids,
        status=DocumentStatus.PENDING
    )