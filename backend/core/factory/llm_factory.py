from backend.core.logger import get_logger
from typing import Any, Optional

from langchain_openai import ChatOpenAI
from backend.core.settings import settings

logger = get_logger(__name__)


class ModelFactory:
    _base_models: dict[str, Any] = {}

    @classmethod
    def _create_model(cls, model_name: str, base_url: str = "", api_key: Optional[str] = None, **kwargs) -> Any:
        _base_url = base_url or settings.default_base_url or settings.llm_base_url
        _api_key = api_key or settings.llm_api_key
        if not _api_key:
            raise RuntimeError(f"LLM 创建失败 (模型={model_name}): 未配置 API Key")
        logger.info(f"LLM 创建: {model_name} | base_url={_base_url}")
        return ChatOpenAI(
            model=model_name,
            base_url=_base_url,
            api_key=_api_key,
            streaming=True,
            **kwargs
        )

    @classmethod
    def get_chat_model(cls, model_name: str, base_url: str = "", api_key: Optional[str] = None, **kwargs) -> Any:
        kwargs_str = "_".join(f"{k}:{v}" for k, v in sorted(kwargs.items()))
        cache_key = f"{model_name}_{base_url}_{kwargs_str}" if kwargs_str else f"{model_name}_{base_url}"
        if cache_key not in cls._base_models:
            cls._base_models[cache_key] = cls._create_model(model_name, base_url, api_key, **kwargs)
            logger.info(f"LLM 已创建: {model_name}")
        return cls._base_models[cache_key]


def get_chat_model(model_name: str, base_url: str = "", api_key: Optional[str] = None, **kwargs):
    return ModelFactory.get_chat_model(model_name, base_url, api_key, **kwargs)
