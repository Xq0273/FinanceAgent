import asyncio
import json
from backend.core.logger import get_logger
import re
from typing import Any, AsyncGenerator, Optional, Union

from langchain_core.messages import BaseMessage
from langchain_core.runnables import RunnableConfig

from backend.core.exceptions import ModelLayerException
from backend.core.factory import get_chat_model

logger = get_logger(__name__)


def _truncate_context(messages: list, max_chars: int = 12000) -> list:
    total = sum(len(m.content) if hasattr(m, "content") and isinstance(m.content, str) else 0 for m in messages)
    if total <= max_chars:
        return messages
    truncated = []
    budget = max_chars
    for m in messages:
        content = m.content if hasattr(m, "content") and isinstance(m.content, str) else str(m)
        if len(content) > budget:
            half = budget // 2
            content = content[:half] + "\n...(截断)...\n" + content[-half:]
            budget = 0
        else:
            budget -= len(content)
        if hasattr(m, "content"):
            m.content = content
        truncated.append(m)
    logger.warning(f"[LLMSafety] 上下文截断: {total}→{max_chars} chars")
    return truncated


async def safe_llm_call(
    messages: Union[str, list[BaseMessage], list[dict]],
    model_name: str,
    base_url: str = "",
    api_key: Optional[str] = None,
    model_kwargs: Optional[dict] = None,
    output_schema: Optional[Any] = None,
    tools: Optional[list] = None,
    max_retries: int = 3,
    fallback_model_name: Optional[str] = None,
    fallback_base_url: Optional[str] = None,
    fallback_api_key: Optional[str] = None,
    cache_ttl: Optional[int] = None,
) -> Any:
    if isinstance(messages, str):
        from langchain_core.messages import HumanMessage
        messages = [HumanMessage(content=messages)]

    models_config = [
        (model_name, base_url, api_key),
    ]
    if fallback_model_name:
        models_config.append((fallback_model_name, fallback_base_url or base_url, fallback_api_key or api_key))

    last_error: Optional[str] = None
    last_detail: str = ""
    used_model = ""

    for attempt in range(max_retries):
        for m_name, m_url, m_key in models_config:
            used_model = m_name
            try:
                model = get_chat_model(m_name, m_url, m_key, **(model_kwargs or {}))

                if tools:
                    model_with_tools = model.bind_tools(tools)
                    result = await asyncio.wait_for(model_with_tools.ainvoke(messages), timeout=60)
                    return result

                if output_schema:
                    structured = model.with_structured_output(output_schema)
                    result = await asyncio.wait_for(structured.ainvoke(messages), timeout=60)
                    return result

                result = await asyncio.wait_for(model.ainvoke(messages), timeout=60)
                return result

            except asyncio.TimeoutError:
                last_error = "timeout"
                last_detail = f"第{attempt+1}次 模型={m_name} 超时"
                logger.warning(f"[LLMSafety] {last_detail}")
                continue

            except Exception as e:
                err_str = str(e).lower()
                if "rate" in err_str or "429" in err_str or "too many" in err_str:
                    last_error = "rate_limit"
                    last_detail = f"第{attempt+1}次 模型={m_name} 限流"
                    logger.warning(f"[LLMSafety] {last_detail}")
                    await asyncio.sleep(2 ** attempt)
                    continue
                if "token" in err_str and ("过长" in str(e) or "length" in err_str or "maximum" in err_str):
                    messages = _truncate_context(list(messages))
                    last_error = "token_overflow"
                    last_detail = f"第{attempt+1}次 模型={m_name} token超限，已截断"
                    logger.warning(f"[LLMSafety] {last_detail}")
                    continue
                if "safety" in err_str or "content_filter" in err_str or "不安全" in str(e):
                    raise ModelLayerException("content_safety", f"内容安全拦截: {e}", model_used=m_name, recoverable=False)
                last_error = "unknown"
                last_detail = f"第{attempt+1}次 模型={m_name}: {type(e).__name__}: {e}"
                logger.warning(f"[LLMSafety] {last_detail}")
                continue

        await asyncio.sleep(2 ** attempt)

    raise ModelLayerException(last_error or "exhausted", last_detail, model_used=used_model)


async def safe_llm_stream(
    messages: Union[str, list[BaseMessage], list[dict]],
    model_name: str,
    base_url: str = "",
    api_key: Optional[str] = None,
    model_kwargs: Optional[dict] = None,
    max_retries: int = 2,
    config: Optional[RunnableConfig] = None,
) -> str:
    if isinstance(messages, str):
        from langchain_core.messages import HumanMessage
        messages = [HumanMessage(content=messages)]

    last_error: Optional[str] = None
    for attempt in range(max_retries):
        try:
            model = get_chat_model(model_name, base_url, api_key, **(model_kwargs or {}))

            async def _collect():
                full: str = ""
                stream_args = (messages, config) if config is not None else (messages,)
                async for chunk in model.astream(*stream_args):
                    if chunk.content:
                        full += chunk.content
                return full

            return await asyncio.wait_for(_collect(), timeout=60)
        except asyncio.TimeoutError:
            last_error = f"stream_timeout_attempt_{attempt+1}"
            logger.warning(f"[LLMSafety-Stream] 超时 attempt={attempt+1} model={model_name}")
        except Exception as e:
            last_error = f"{type(e).__name__}: {e}"
            logger.warning(f"[LLMSafety-Stream] 异常 attempt={attempt+1} model={model_name}: {last_error}")
        if attempt < max_retries - 1:
            await asyncio.sleep(2 ** attempt)
    raise ModelLayerException("stream_exhausted", last_error or "unknown", model_used=model_name)
