from pathlib import Path

from pydantic import Field
from typing import Optional, Annotated, List
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
ENV_PATH = ROOT_DIR / ".env"


class Settings(BaseSettings):

    base_url: Annotated[str, Field(default="https://dashscope.aliyuncs.com/compatible-mode/v1", description="Dashscope Base URL")]

    visual_enhance_enabled: Annotated[bool, Field(default=False, description="是否启用视觉增强")]
    vision_model_name: Annotated[str, Field(default="qwen3-vl-plus-2025-12-19", description="视觉模型名称")]

    # Qwen 模型配置
    qwen_api_key: Annotated[Optional[str], Field(default=None, description="通义千问API Key")]

    # OpenAI 模型配置
    openai_api_key: Annotated[Optional[str], Field(default=None, description="OpenAI API Key")]
    openai_base_url: Annotated[str, Field(default="https://api.openai.com/v1", description="OpenAI Base URL")]

    # ZhiPu 模型配置
    zhipu_api_key: Annotated[Optional[str], Field(default=None, description="zhipu API Key")]
    zhipu_base_url: Annotated[str, Field(default="https://api.openai.com/v1", description="zhipu Base URL")]

    # 解析与切分配置
    chunk_size: Annotated[int, Field(default=350, description="文本切分块大小")]
    chunk_overlap: Annotated[int, Field(default=50, description="切分块重叠长度")]
    buffer_flush_threshold: Annotated[Optional[int], Field(default=400, description="缓冲区刷新阈值")]

    # Embedding 向量模型配置
    embed_provider: Annotated[str, Field(default="local", description="Embedding 提供商: local/openai/zhipu/dashscope")]
    embed_model_name: Annotated[str, Field(default="BAAI/bge-large-zh-v1.5", description="Embedding模型名称")]
    max_length: Annotated[Optional[int], Field(default=512, description="向量模型最大输入序列长度")]
    embed_batch_size: Annotated[Optional[int], Field(default=5, description="批量嵌入大小")]
    embed_dimension: Annotated[Optional[int], Field(default=1024, description="嵌入向量的维度")]

    # Elasticsearch 数据库配置
    es_url: Annotated[str, Field(default="http://localhost:9200", description="ES连接地址")]
    es_index_name: Annotated[str, Field(default="byd_2025_report", description="ES索引名称")]
    es_user: Annotated[Optional[str], Field(default="", description="ES用户名")]
    es_password: Annotated[Optional[str], Field(default="", description="ES密码")]
    vector_dims: Annotated[int, Field(default=1024, description="数据库存储维度(BGE=1024, OpenAI=1536)")]

    # 召回配置
    retrieval_top_k: Annotated[int, Field(default=5, description="双路召回返回的TopK数量")]

    # 重排配置
    rerank_top_n: Annotated[int, Field(default=3, description="重排召回数量")]
    rerank_threshold: Annotated[float, Field(default=0.3, description="截断阈值")]
    rerank_model_name: Annotated[str, Field(default="qwen3-vl-rerank", description="Rerank模型名称")]  # BAAI/bge-reranker-base
    rerank_provider: Annotated[str, Field(default="dashscope", description="Rerank模型提供商: local/zhipu/dashscope")]

    # 生成配置
    llm_model_name: Annotated[str, Field(default="qwen3.5-flash-2026-02-23", description="生成模型名称")]
    llm_api_key: Annotated[Optional[str], Field(default=None, description="生成模型的Key")]
    llm_base_url: Annotated[
        str, Field(default="https://dashscope.aliyuncs.com/compatible-mode/v1", description="生成模型的url")]

    # Redis 缓存配置
    redis_url: Annotated[str, Field(default="redis://localhost:6379/0", description="Redis连接URL")]

    # 监督者智能体模型配置
    supervisor_model_name: Annotated[str, Field(default="qwen3-max-2026-01-23", description="模型名称")]
    supervisor_temperature: Annotated[Optional[float], Field(default=0.2, description="温度")]
    supervisor_max_retries: Annotated[Optional[int], Field(default=2, description="最大重试次数")]

    # 深度检索智能体模型配置
    research_model_name: Annotated[str, Field(default="qwen3.5-flash-2026-02-23", description="模型名称")]
    research_temperature: Annotated[Optional[float], Field(default=0.01, description="温度")]
    research_max_retries: Annotated[Optional[int], Field(default=2, description="最大重试次数")]

    fast_chat_model_name: Annotated[str, Field(default="qwen3.5-flash-2026-02-23", description="直接回答节点模型名称")]

    # 分析节点模型配置
    analysis_model_name: Annotated[str, Field(default="kimi-k2.5", description="分析节点模型名称")]

    # 验证节点模型配置
    verification_model_name: Annotated[str, Field(default="glm-5", description="验证节点模型名称")]

    # L1缓存配置
    cache_mode: Annotated[str, Field(default="hash", description="缓存模式：hash/semantic")]
    l1_cache_ttl: Annotated[int, Field(default=3600, description="会话过期时间")]

    # 长期记忆偏好模型
    preference_model_name: Annotated[str, Field(default="qwen3.5-flash-2026-02-23", description="偏好模型名称")]
    preference_extraction_enabled: Annotated[bool, Field(default=True, description="是否启用偏好提取")]
    max_preferences: Annotated[int, Field(default=20, description="单个类别最大偏好条目数")]

    # 短期记忆
    max_recent_turns: Annotated[int, Field(default=6, description="保留最近N轮完整对话")]
    summary_threshold: Annotated[int, Field(default=10, description="超过此轮触发摘要")]
    summary_model: Annotated[str, Field(default="qwen3.5-35b-a3b", description="摘要模型名称")]
    session_ttl: Annotated[int, Field(default=86400, description="会话过期时间(秒)，默认24小时")]

    # 文件存储配置
    upload_dir: Annotated[Path, Field(default=ROOT_DIR / "data" / "uploads", description="文件上传目录")]

    keyword_filter_enabled: Annotated[bool, Field(default=False, description="是否启用关键词过滤")]

    cors_origins: Annotated[List[str], Field(default=["*"], description="允许的CORS源列表")]

    model_config = SettingsConfigDict(env_file=str(ENV_PATH), env_file_encoding="utf-8", extra="ignore")


# 实例化全局单例
settings = Settings()
