from backend.core.logger import get_logger
import os
from typing import Dict, Any, Optional
from llama_index.core.postprocessor.types import BaseNodePostprocessor
from backend.core.settings import settings
import threading
logger = get_logger(__name__)


class RerankerFactory:
    """Reranker 重排模型单例工厂"""

    # 缓存格式: { "provider_modelName_topN_参数": reranker_instance }
    _reranker_models: Dict[str, BaseNodePostprocessor] = {}
    _lock = threading.Lock()

    @classmethod
    def _create_model(cls, provider: str, target_model: str, top_n: int, **kwargs) -> BaseNodePostprocessor:
        try:
            if provider == "local":
                from llama_index.postprocessor.flag_embedding_reranker import FlagEmbeddingReranker

                use_fp16 = kwargs.get("use_fp16", False)

                return FlagEmbeddingReranker(
                    model=target_model,
                    top_n=top_n,
                    use_fp16=use_fp16
                )

            elif provider in ("dashscope", "aliyun"):
                from llama_index.postprocessor.dashscope_rerank import DashScopeRerank

                key = kwargs.get("api_key") or settings.qwen_api_key or os.getenv("DASHSCOPE_API_KEY")

                if not key:
                    raise ValueError("使用阿里通义 Reranker 必须提供 api_key 或设置 DASHSCOPE_API_KEY 环境变量")

                return DashScopeRerank(
                    model=target_model,
                    top_n=top_n,
                    api_key=key
                )

            elif provider == "zhipu":
                raise NotImplementedError("智谱 Reranker 暂未实现，请使用 local 或 dashscope")

            else:
                raise ValueError(f"不支持的 Reranker Provider: {provider}")

        except Exception as e:
            logger.error(f"Reranker 模型创建失败 | 提供商: {provider} | 模型: {target_model} | 错误: {str(e)}")
            raise RuntimeError(f"Reranker initialization failed: {e}")

    @classmethod
    def get_reranker_model(
            cls,
            target_model: Optional[str] = None,
            provider: Optional[str] = None,
            top_n: Optional[int] = None,
            **kwargs
    ) -> BaseNodePostprocessor:
        """
        单例获取方法
        """
        active_provider = (provider or settings.rerank_provider).lower()
        active_model = target_model or settings.rerank_model_name
        active_top_n = top_n or settings.rerank_top_n

        kwargs_str = "_".join([f"{k}:{v}" for k, v in sorted(kwargs.items())])
        cache_key = f"{active_provider}_{active_model}_top{active_top_n}"
        if kwargs_str:
            cache_key += f"_{kwargs_str}"

        if cache_key not in cls._reranker_models:
            with cls._lock:
                if cache_key not in cls._reranker_models:
                    cls._reranker_models[cache_key] = cls._create_model(
                        provider=active_provider,
                        target_model=active_model,
                        top_n=active_top_n,
                        **kwargs
                    )
                    logger.info(
                        f"Reranker 模型已加载入缓存池 | Provider: {active_provider} | Model: {active_model} | TopN: {active_top_n}")

        return cls._reranker_models[cache_key]


def get_reranker_model(
        target_model: Optional[str] = None,
        provider: Optional[str] = None,
        top_n: Optional[int] = None,
        **kwargs
) -> BaseNodePostprocessor:
    """获取单例 Reranker 模型"""
    return RerankerFactory.get_reranker_model(target_model, provider, top_n, **kwargs)