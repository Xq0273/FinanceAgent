from pathlib import Path

from pydantic import Field
from typing import Optional, Annotated, List
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
ENV_PATH = ROOT_DIR / ".env"


class Settings(BaseSettings):
    default_base_url: Annotated[str, Field(default="https://token-plan-cn.xiaomimimo.com/v1",description="默认模型 base_url，各角色 *base_url 为空时使用此值，此值也空则使用 llm_base_url")]

    visual_enhance_enabled: Annotated[bool, Field(default=False, description="是否启用视觉增强")]

    # Qwen 模型配置（供 embedding / rerank 等使用）
    qwen_api_key: Annotated[Optional[str], Field(default=None, description="通义千问API Key")]
    # OpenAI 模型配置（供 embedding 使用）
    openai_api_key: Annotated[Optional[str], Field(default=None, description="OpenAI API Key")]
    openai_base_url: Annotated[str, Field(default="https://api.openai.com/v1", description="OpenAI Base URL")]
    # ZhiPu 模型配置（供 embedding / rerank 使用）
    zhipu_api_key: Annotated[Optional[str], Field(default=None, description="zhipu API Key")]
    zhipu_base_url: Annotated[str, Field(default="https://api.openai.com/v1", description="zhipu Base URL")]

    # Vision 模型配置
    vision_model_name: Annotated[str, Field(default="qwen3-vl-plus-2025-12-19", description="视觉模型名称")]
    vision_base_url: Annotated[str, Field(default="", description="Vision节点模型base_url，空则使用llm_base_url")]
    vision_api_key: Annotated[Optional[str], Field(default=None, description="Vision节点模型API Key，空则使用llm_api_key")]

    # 分析节点模型（新图架构）
    analyst_model_name: Annotated[str, Field(default="mimo-v2.5-pro", description="Analyst节点模型名称")]
    analyst_base_url: Annotated[str, Field(default="", description="Analyst节点模型base_url，空则使用llm_base_url")]
    analyst_api_key: Annotated[Optional[str], Field(default=None, description="Analyst节点模型API Key，空则使用llm_api_key")]

    # 解析与切分配置
    chunk_size: Annotated[int, Field(default=350, description="文本切分块大小")]
    chunk_overlap: Annotated[int, Field(default=50, description="切分块重叠长度")]
    buffer_flush_threshold: Annotated[Optional[int], Field(default=400, description="缓冲区刷新阈值")]

    # Embedding 向量模型配置
    embed_provider: Annotated[str, Field(default="local", description="Embedding 提供商: local/openai/zhipu/dashscope")]
    embed_model_name: Annotated[str, Field(default="BAAI/bge-large-zh-v1.5", description="Embedding模型名称")]# BAAI/bge-large-zh-v1.5
    max_length: Annotated[Optional[int], Field(default=512, description="向量模型最大输入序列长度")]
    embed_batch_size: Annotated[Optional[int], Field(default=5, description="批量嵌入大小")]
    embed_dimension: Annotated[Optional[int], Field(default=1024, description="嵌入向量的维度")]

    # Milvus 向量数据库配置
    milvus_host: Annotated[str, Field(default="localhost", description="Milvus地址")]
    milvus_port: Annotated[str, Field(default="19530", description="Milvus端口")]
    milvus_collection_name: Annotated[str, Field(default="financial_reports", description="Milvus集合名称")]
    vector_dims: Annotated[int, Field(default=1024, description="向量维度(BGE=1024, OpenAI=1536)")]

    # 召回配置
    retrieval_top_k: Annotated[int, Field(default=5, description="双路召回返回的TopK数量")]

    # 重排配置
    rerank_top_n: Annotated[int, Field(default=3, description="重排召回数量")]
    rerank_threshold: Annotated[float, Field(default=0.1, description="截断阈值")]
    rerank_model_name: Annotated[str, Field(default="BAAI/bge-reranker-base", description="Rerank模型名称")]  # BAAI/bge-reranker-base
    rerank_provider: Annotated[str, Field(default="local", description="Rerank模型提供商: local/zhipu/dashscope")]
    rerank_device: Annotated[str, Field(default="auto", description="Rerank设备: cuda/cpu/auto（仅控制use_fp16)")]

    # 生成配置
    llm_model_name: Annotated[str, Field(default="qwen3.5-flash-2026-02-23", description="生成模型名称")]
    llm_api_key: Annotated[Optional[str], Field(default=None, description="生成模型的Key")]
    llm_base_url: Annotated[
        str, Field(default="https://dashscope.aliyuncs.com/compatible-mode/v1", description="生成模型的url")]

    # Router 模型配置（新图架构）
    router_model_name: Annotated[str, Field(default="mimo-v2.5-pro", description="Router节点模型名称（轻量分类用）")]
    router_base_url: Annotated[str, Field(default="", description="Router节点模型base_url，空则使用llm_base_url")]
    router_api_key: Annotated[Optional[str], Field(default=None, description="Router节点模型API Key，空则使用llm_api_key")]

    # Writer 模型配置（新图架构）
    writer_model_name: Annotated[str, Field(default="mimo-v2.5-pro", description="Writer节点模型名称")]
    writer_base_url: Annotated[str, Field(default="", description="Writer节点模型base_url，空则使用llm_base_url")]
    writer_api_key: Annotated[Optional[str], Field(default=None, description="Writer节点模型API Key，空则使用llm_api_key")]

    # Answer Agent 模型配置
    answer_model_name: Annotated[str, Field(default="mimo-v2.5-pro", description="Answer Agent节点模型名称")]
    answer_base_url: Annotated[str, Field(default="", description="Answer Agent模型base_url，空则使用llm_base_url")]
    answer_api_key: Annotated[Optional[str], Field(default=None, description="Answer Agent模型API Key，空则使用llm_api_key")]

    # Redis 缓存配置
    redis_url: Annotated[str, Field(default="redis://localhost:6379/0", description="Redis连接URL")]

    # L1缓存配置
    cache_mode: Annotated[str, Field(default="hash", description="缓存模式：hash/semantic")]
    l1_cache_ttl: Annotated[int, Field(default=3600, description="会话过期时间")]

    # 记忆系统配置
    memory_top_k: Annotated[int, Field(default=3, description="记忆检索返回条数")]
    memory_importance_threshold: Annotated[float, Field(default=0.2, description="记忆保留最低重要性")]
    memory_max_per_user: Annotated[int, Field(default=500, description="单用户最大记忆数")]
    memory_extraction_model: Annotated[str, Field(default="mimo-v2.5-pro", description="记忆提取模型（轻量）")]
    memory_extraction_base_url: Annotated[str, Field(default="", description="记忆提取模型base_url，空则使用llm_base_url")]
    memory_extraction_api_key: Annotated[Optional[str], Field(default=None, description="记忆提取模型API Key，空则使用llm_api_key")]

    # 短期记忆（会话级 Redis）
    session_ttl: Annotated[int, Field(default=3600, description="短期记忆过期时间(秒)")]
    summary_threshold: Annotated[int, Field(default=10, description="超过此消息数触发摘要压缩")]
    max_recent_turns: Annotated[int, Field(default=5, description="压缩后保留最近几轮对话")]
    summary_model: Annotated[str, Field(default="mimo-v2.5-pro", description="会话摘要模型")]

    # 文件存储配置
    upload_dir: Annotated[Path, Field(default=ROOT_DIR / "data" / "uploads", description="文件上传目录")]

    keyword_filter_enabled: Annotated[bool, Field(default=False, description="是否启用关键词过滤")]

    cors_origins: Annotated[List[str], Field(default=["*"], description="允许的CORS源列表")]

    model_config = SettingsConfigDict(env_file=str(ENV_PATH), env_file_encoding="utf-8", extra="ignore")


# 实例化全局单例
settings = Settings()
