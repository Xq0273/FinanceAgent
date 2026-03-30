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
from backend.api.deps import init_chat_service
from backend.core.logger import setup_logger, set_trace_id, get_trace_id
from backend.api.routers import chat, document
from backend.core.factory import get_redis, RedisClient
from backend.core.mcp import aget_cached_mcp_tools, close_mcp_client

os.environ["TOKENIZERS_PARALLELISM"] = "false"
logger = setup_logger(name="backend")


# 定义生命周期管理 (Lifespan)
@asynccontextmanager
async def lifespan(app: FastAPI):
    """生命周期管理器"""
    logger.info("🔔 服务启动")
    await get_redis()
    logger.info("🚀 正在预热外部 MCP 工具库...")
    tools = await aget_cached_mcp_tools()
    logger.info(f"✅ MCP 加载完毕，当前挂载 {len(tools)} 个动态工具。")
    logger.info("⏳ 正在进行系统全局预热 (加载 Embedding/Rerank 大模型、编译计算图)...")
    await init_chat_service()
    logger.info("✅ 系统全局预热完成！大模型已就位！")

    yield

    logger.info("🔔 服务关闭")
    await RedisClient.close()
    await close_mcp_client()


# 定义应用工厂函数
def create_app() -> FastAPI:
    """组装并返回 FastAPI 实例"""

    # 实例化 FastAPI 应用
    app = FastAPI(
        title="Finance Agentic RAG API",
        description="企业级金融多智能体检索增强系统",
        version="1.0.0",
        docs_url="/api/docs",  # 自定义 Swagger UI 接口文档路径
        openapi_url="/api/openapi.json",
        lifespan=lifespan  # 挂载生命周期
    )

    # 配置跨域中间件 (CORS)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def add_process_time_header(request: Request, call_next):
        trace_id = request.headers.get("X-Trace-Id", str(uuid.uuid4())[:8])
        set_trace_id(trace_id)

        start_time = time.time()
        logger.info(
            f"请求开始 | 方法: {request.method} | 路径: {request.url.path} | 客户端: {request.client.host if request.client else '未知'}"
        )

        response = await call_next(request)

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
        logger.error(
            f"未处理异常 | 方法: {request.method} | 路径: {request.url.path} | "
            f"错误类型: {type(exc).__name__} | 错误信息: {str(exc)}",
            exc_info=True
        )
        return JSONResponse(
            status_code=500,
            content={
                "code": 500,
                "message": "服务器内部错误，请联系系统管理员",
                "trace_id": get_trace_id()
            }
        )

    # 挂载业务路由
    app.include_router(chat.router, prefix="/api/v1")
    app.include_router(document.router, prefix="/api/v1")

    return app


app = create_app()
