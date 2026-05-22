import asyncio
import os
from backend.core.logger import get_logger
from typing import Any, List, Dict, Optional
from llama_index.core.embeddings import BaseEmbedding
from dotenv import load_dotenv
from pydantic import PrivateAttr
from backend.core.settings import settings
import threading

load_dotenv()
logger = get_logger(__name__)


class QwenVLCustomEmbedding(BaseEmbedding):
    """自定义 Qwen VL 多模态 Embedding"""
    _api_key: str = PrivateAttr()
    _model_name: str = PrivateAttr()

    def __init__(
            self,
            model_name: str = "qwen3-vl-embedding",
            api_key: str = "",
            **kwargs: Any
    ):
        kwargs.setdefault("embed_batch_size", 10)
        super().__init__(**kwargs)
        self._model_name = model_name
        self._api_key = api_key

    @classmethod
    def class_name(cls) -> str:
        return "QwenVLCustomEmbedding"

    def _get_query_embedding(self, query: str) -> List[float]:
        return self._get_text_embedding(query)

    def _get_text_embedding(self, text: str) -> List[float]:
        import dashscope
        inputs = [{"text": text}]

        resp = dashscope.MultiModalEmbedding.call(
            model=self._model_name,
            input=inputs,
            api_key=self._api_key
        )

        if resp.status_code == 200:
            return resp.output["embeddings"][0]["embedding"]
        else:
            raise ValueError(f"调用多模态 Embedding 失败: {resp.code} - {resp.message}")

    def _get_text_embedding_batch(self, texts: List[str]) -> List[List[float]]:
        import dashscope

        batch_inputs = [[{"text": t}] for t in texts]

        resp = dashscope.MultiModalEmbedding.call(
            model=self._model_name,
            input=batch_inputs,
            api_key=self._api_key,
        )

        if resp.status_code == 200:
            sorted_items = sorted(resp.output["embeddings"], key=lambda x: x["text_index"])
            return [item["embedding"] for item in sorted_items]
        else:
            raise ValueError(f"批量调用失败: {resp.code} - {resp.message}")

    async def _aget_query_embedding(self, query: str) -> List[float]:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._get_query_embedding, query)

    async def _aget_text_embedding(self, text: str) -> List[float]:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._get_text_embedding, text)


class EmbeddingFactory:
    """Embedding 向量模型单例工厂"""

    # 缓存格式: { "provider_modelName_参数字符串": embedding_instance }
    _embed_models: Dict[str, BaseEmbedding] = {}
    _lock: threading.Lock = threading.Lock()

    @classmethod
    def _create_model(cls, provider: str, target_model: str, **kwargs) -> BaseEmbedding:
        embed_batch_size = settings.embed_batch_size
        try:
            if provider == "local":
                from llama_index.embeddings.huggingface import HuggingFaceEmbedding
                max_length = settings.max_length

                return HuggingFaceEmbedding(
                    model_name=target_model,
                    max_length=max_length,
                    embed_batch_size=embed_batch_size,
                    query_instruction="为这个句子生成表示以用于检索相关文章："
                )

            elif provider == "openai":
                from llama_index.embeddings.openai import OpenAIEmbedding
                key = settings.openai_api_key or os.getenv("OPENAI_API_KEY")
                api_base = settings.openai_base_url

                if not key:
                    raise ValueError("使用 OpenAI Embedding 必须提供 api_key 或设置 OPENAI_API_KEY")

                return OpenAIEmbedding(
                    model_name=target_model,
                    api_key=key,
                    dimensions=kwargs.get("dimensions", None),
                    api_base=api_base,
                    embed_batch_size=embed_batch_size,
                )

            elif provider == "zhipu":
                from llama_index.embeddings.zhipuai import ZhipuAIEmbedding
                key = settings.zhipu_api_key or os.getenv("ZHIPUAI_API_KEY")

                if not key:
                    raise ValueError("使用 智谱 Embedding 必须设置 ZHIPUAI_API_KEY")

                return ZhipuAIEmbedding(
                    model=target_model,
                    api_key=key,
                    embed_batch_size=settings.embed_batch_size
                )

            elif provider in ("dashscope", "tongyi", "aliyun"):
                from llama_index.embeddings.dashscope import DashScopeEmbedding
                key = settings.qwen_api_key or os.getenv("DASHSCOPE_API_KEY")

                if not key:
                    raise ValueError("使用阿里通义 Embedding 必须设置 DASHSCOPE_API_KEY")

                if "vl" in target_model.lower() or "vision" in target_model.lower():
                    logger.info(f"初始化多模态 Embedding | 模型: {target_model}")
                    return QwenVLCustomEmbedding(
                        model_name=target_model,
                        api_key=key,
                        embed_batch_size=settings.embed_batch_size
                    )
                else:
                    return DashScopeEmbedding(
                        model=target_model,
                        api_key=key,
                        embed_batch_size=settings.embed_batch_size
                    )
            else:
                raise ValueError(f"不支持的 Embedding Provider: {provider}")

        except Exception as e:
            logger.error(f"Embedding模型创建失败 | 提供商: {provider} | 模型: {target_model} | 错误: {str(e)}")
            raise RuntimeError(f"Embedding initialization failed: {e}")

    @classmethod
    def get_embedding_model(cls, target_model: Optional[str] = None, provider: Optional[str] = None,
                            **kwargs) -> BaseEmbedding:
        """
        单例获取方法
        """
        active_provider = (provider or settings.embed_provider).lower()
        active_model = target_model or settings.embed_model_name

        # 构造唯一的 Cache Key，防止不同参数混用同一个实例
        kwargs_str = "_".join([f"{k}:{v}" for k, v in sorted(kwargs.items())])
        cache_key = f"{active_provider}_{active_model}_{kwargs_str}" if kwargs_str else f"{active_provider}_{active_model}"

        if cache_key not in cls._embed_models:
            with cls._lock:
                if cache_key not in cls._embed_models:
                    cls._embed_models[cache_key] = cls._create_model(active_provider, active_model, **kwargs)
                    logger.info(f"Embedding 模型已加载入缓存池 | Provider: {active_provider} | Model: {active_model}")

        return cls._embed_models[cache_key]


def get_embedding_model(target_model: Optional[str] = None, provider: Optional[str] = None, **kwargs) -> BaseEmbedding:
    """获取单例 Embedding 模型"""
    return EmbeddingFactory.get_embedding_model(target_model, provider, **kwargs)
