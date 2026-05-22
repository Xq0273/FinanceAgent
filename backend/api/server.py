import asyncio
import os
import sys
import time
import uuid
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from backend.api.deps import init_harness
from backend.core.exceptions import ToolException, ModelLayerException
from backend.core.logger import setup_logger, set_trace_id, get_trace_id, setup_file_handler
from backend.core.lifecycle import DegradationLevel
from backend.api.routers import chat, document

os.environ["TOKENIZERS_PARALLELISM"] = "false"
logger = setup_logger(name="backend")


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_file_handler("logs/finance_rag.log", use_json=False)
    logger.info("正在初始化 Harness (Redis/LLM/Embedding/Graph)...")
    await init_harness()
    logger.info("系统就绪")

    yield

    logger.info("服务关闭")
    from backend.api.deps import get_harness
    try:
        h = await get_harness()
        await h.shutdown()
    except Exception:
        pass


def create_app() -> FastAPI:
    app = FastAPI(
        title="Finance Agentic RAG API",
        description="企业级金融多智能体检索增强系统",
        version="2.0.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def add_process_time_header(request: Request, call_next):
        if request.url.path == "/health":
            return await call_next(request)

        trace_id = request.headers.get("X-Trace-Id", str(uuid.uuid4())[:8])
        set_trace_id(trace_id)

        start_time = time.time()
        logger.info(
            f"请求开始 | 方法: {request.method} | 路径: {request.url.path} | 客户端: {request.client.host if request.client else '未知'}"
        )

        # 降级检查
        try:
            from backend.api.deps import get_harness
            h = await get_harness()
            if h.degradation_level >= DegradationLevel.UNAVAILABLE:
                logger.warning(f"系统不可用，拒绝请求: {request.url.path}")
                return JSONResponse(status_code=503, content={
                    "code": 503, "message": "系统暂时不可用，请稍后重试",
                    "trace_id": trace_id,
                })
        except Exception:
            pass

        try:
            response = await asyncio.wait_for(call_next(request), timeout=120)
        except asyncio.TimeoutError:
            logger.error(f"全局超时 | 路径: {request.url.path} | 耗时超过120s")
            return JSONResponse(status_code=504, content={
                "code": 504, "message": "请求超时，系统繁忙请稍后重试", "trace_id": trace_id,
            })

        process_time = time.time() - start_time
        response.headers["X-Process-Time"] = f"{process_time:.4f}"
        response.headers["X-Trace-Id"] = trace_id

        if process_time > 3.0 and "stream" not in request.url.path:
            logger.warning(
                f"慢请求检测 | 方法: {request.method} | 路径: {request.url.path} | "
                f"状态码: {response.status_code} | 耗时: {round(process_time * 1000, 2)}ms"
            )
        else:
            logger.info(
                f"请求完成 | 方法: {request.method} | 路径: {request.url.path} | "
                f"状态码: {response.status_code} | 耗时: {round(process_time * 1000, 2)}ms"
            )

        return response

    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        trace_id = get_trace_id()

        if isinstance(exc, ToolException):
            logger.error(f"工具异常 | {exc.tool_name} | {exc.error_type}: {exc.detail}")
            status_code = 500
            message = f"数据服务异常: {exc.detail[:100]}"
        elif isinstance(exc, ModelLayerException):
            logger.error(f"模型异常 | {exc.error_type}: {exc.detail}")
            status_code = 502
            message = "AI 模型暂时不可用，请稍后重试"
        elif isinstance(exc, asyncio.TimeoutError):
            logger.error(f"超时异常 | 路径: {request.url.path}")
            status_code = 504
            message = "请求超时，系统繁忙请稍后重试"
        else:
            logger.error(
                f"未处理异常 | 方法: {request.method} | 路径: {request.url.path} | "
                f"错误类型: {type(exc).__name__} | 错误信息: {str(exc)}",
                exc_info=True
            )
            status_code = 500
            message = "服务器内部错误，请联系系统管理员"

        from backend.api.deps import _harness
        if _harness and _harness.degradation_level >= DegradationLevel.PARTIAL:
            status_code = 503
            message = "系统降级运行，部分功能不可用"

        return JSONResponse(
            status_code=status_code,
            content={"code": status_code, "message": message, "trace_id": trace_id}
        )

    @app.get("/health")
    async def health_check():
        from backend.api.deps import _harness
        if _harness is None:
            return {"status": "starting", "uptime_seconds": 0, "degradation_level": 0, "version": "1.0.0"}
        try:
            return {
                "status": "ok" if _harness.degradation_level < DegradationLevel.PARTIAL else "degraded",
                "uptime_seconds": round(_harness.uptime),
                "degradation_level": _harness.degradation_level,
                "version": "1.0.0",
            }
        except Exception:
            logger.error("健康检查失败", exc_info=True)
            return {"status": "ok", "uptime_seconds": 0, "degradation_level": 0, "version": "1.0.0"}

    app.include_router(chat.router, prefix="/api/v1")
    app.include_router(document.router, prefix="/api/v1")

    return app


app = create_app()
