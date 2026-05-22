import asyncio
from backend.core.logger import get_logger
from time import time
from typing import Any, Optional

from backend.core.events import ToolResult
from backend.core.exceptions import ToolException

logger = get_logger(__name__)


class CircuitBreaker:
    """滑动窗口熔断器：连续 N 次失败后冷却 M 秒"""

    def __init__(self, threshold: int = 3, window_seconds: int = 60, cooldown_seconds: int = 120):
        self.threshold = threshold
        self.window = window_seconds
        self.cooldown = cooldown_seconds
        self._failures: dict[str, list[float]] = {}
        self._open_until: dict[str, float] = {}

    def record_failure(self, tool_name: str):
        now = time()
        if tool_name not in self._failures:
            self._failures[tool_name] = []
        self._failures[tool_name].append(now)
        self._failures[tool_name] = [t for t in self._failures[tool_name] if now - t < self.window]
        if len(self._failures[tool_name]) >= self.threshold:
            self._open_until[tool_name] = now + self.cooldown
            logger.warning(f"[熔断] {tool_name} 进入冷却 {self.cooldown}s")

    def record_success(self, tool_name: str):
        self._failures.pop(tool_name, None)

    def is_open(self, tool_name: str) -> bool:
        now = time()
        opened = self._open_until.get(tool_name)
        if opened and now < opened:
            return True
        self._open_until.pop(tool_name, None)
        return False


_breaker = CircuitBreaker()


async def invoke_tool(tool_func, tool_name: str, kwargs: dict,
                      retries: int = 2, timeout: float = 60.0,
                      breaker: Optional[CircuitBreaker] = None) -> ToolResult:
    """统一工具调用入口：重试 + 超时 + 熔断"""
    cb = breaker or _breaker

    # 检查是否处于熔断状态
    if cb.is_open(tool_name):
        return ToolResult(success=False, error=f"工具 {tool_name} 已被熔断", retryable=False, tool_name=tool_name)

    for attempt in range(retries + 1):
        try:
            result = await asyncio.wait_for(
                tool_func.ainvoke(kwargs),
                timeout=timeout,
            )
            cb.record_success(tool_name)
            return ToolResult(success=True, data=result, tool_name=tool_name)

        except asyncio.TimeoutError:
            msg = f"{tool_name} 超时 (第{attempt + 1}次)"
            logger.warning(msg)
            if attempt < retries:
                await asyncio.sleep(2 ** attempt)
                continue
            cb.record_failure(tool_name)
            return ToolResult(success=False, error=msg, retryable=True, tool_name=tool_name)

        except Exception as e:
            msg = f"{tool_name} 异常: {type(e).__name__}"
            logger.warning(msg)
            is_rate = "rate" in str(e).lower()
            if is_rate and attempt < retries:
                await asyncio.sleep(2 ** attempt)
                continue
            cb.record_failure(tool_name)
            return ToolResult(success=False, error=msg, retryable=not is_rate, tool_name=tool_name)


async def invoke_tool_or_raise(tool_func, tool_name: str, kwargs: dict,
                                task_id: str = "unknown", retries: int = 2,
                                timeout: float = 60.0,
                                breaker: Optional[CircuitBreaker] = None) -> Any:
    """invoke_tool 的变体：重试耗尽后对不可恢复错误抛出 ToolException"""
    result = await invoke_tool(tool_func, tool_name, kwargs, retries=retries,
                                timeout=timeout, breaker=breaker)
    if result.success:
        return result.data

    if not result.retryable or result.error and "熔断" in result.error:
        raise ToolException(tool_name, task_id, "fatal",
                            result.error or f"{tool_name} 不可恢复错误", "abort")
    raise ToolException(tool_name, task_id, "exhausted",
                        result.error or f"{tool_name} 重试耗尽", "skip")
