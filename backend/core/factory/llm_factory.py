import logging
from typing import Dict, Any
from langchain_openai import ChatOpenAI
from langchain_community.chat_models import ChatTongyi
from backend.core.settings import settings

logger = logging.getLogger(__name__)


class ModelFactory:
    """LLM模型工厂"""

    # 缓存格式: { "模型名_参数字符串": model_instance }
    _base_models: Dict[str, Any] = {}

    @classmethod
    def _create_model(cls, model_name: str, **kwargs) -> Any:
        """
        创建最底层的模型实例
        """
        try:
            # 从 kwargs 提取独立的配置，如果没有则使用全局 fallback
            api_key = kwargs.pop("api_key", None)
            base_url = kwargs.pop("base_url", None)

            # if model_name.lower().startswith("qwen") or model_name.lower().startswith("kimi"):
            #
            #     return ChatTongyi(
            #         model_name=model_name,
            #         dashscope_api_key=api_key or settings.qwen_api_key,
            #         **kwargs
            #     )
            # else:
            #     return ChatOpenAI(
            #         models=model_name,
            #         api_key=api_key or settings.openai_api_key,
            #         base_url=base_url or settings.openai_base_url,
            #         **kwargs
            #     )

            return ChatOpenAI(
                model=model_name,
                api_key=api_key or settings.qwen_api_key,
                base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
                streaming=True,
                **kwargs
            )

        except Exception as e:
            logger.error(
                f"LLM模型创建失败 | 模型: {model_name} | 错误: {type(e).__name__}: {str(e)}"
            )
            raise RuntimeError(f"Model initialization failed: {e}")

    @classmethod
    def get_chat_model(cls, target_model: str, **kwargs) -> Any:
        """
        对外暴露的获取模型方法
        """
        kwargs_str = "_".join([f"{k}:{v}" for k, v in sorted(kwargs.items())])
        cache_key = f"{target_model}_{kwargs_str}" if kwargs_str else target_model

        if cache_key not in cls._base_models:
            cls._base_models[cache_key] = cls._create_model(target_model, **kwargs)
            logger.info(
                f"LLM模型已创建/缓存 | 模型: {target_model}"
            )

        return cls._base_models[cache_key]


# 定义全局函数，供各个 Node 直接调用
def get_chat_model(target_model: str, **kwargs):
    return ModelFactory.get_chat_model(target_model, **kwargs)
