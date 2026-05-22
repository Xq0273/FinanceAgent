from backend.core.logger import get_logger
import time
from collections import defaultdict
from typing import Optional

logger = get_logger(__name__)


class MetricsCollector:
    def __init__(self):
        self._counters: dict[str, int] = defaultdict(int)
        self._latencies: dict[str, list[float]] = defaultdict(list)
        self._start_time = time.time()

    def inc(self, metric: str, value: int = 1):
        self._counters[metric] += value

    def record_latency(self, metric: str, seconds: float):
        self._latencies[metric].append(seconds)
        if len(self._latencies[metric]) > 1000:
            self._latencies[metric] = self._latencies[metric][-1000:]

    def get_count(self, metric: str) -> int:
        return self._counters.get(metric, 0)

    def p95_latency(self, metric: str) -> Optional[float]:
        vals = sorted(self._latencies.get(metric, []))
        if not vals:
            return None
        idx = int(len(vals) * 0.95)
        return vals[min(idx, len(vals) - 1)]

    def get_rate(self, numerator: str, denominator: str) -> Optional[float]:
        d = self._counters.get(denominator, 0)
        if d == 0:
            return None
        return self._counters.get(numerator, 0) / d

    def report(self) -> dict:
        uptime = time.time() - self._start_time
        tool_total = self.get_count("tool.total")
        tool_fail = self.get_count("tool.failure")
        tool_success_rate = (tool_total - tool_fail) / tool_total if tool_total else 1.0
        llm_p95 = self.p95_latency("llm.invoke")
        step_limit = self.get_count("orchestration.step_limit")
        step_total = max(self.get_count("orchestration.step"), 1)
        return {
            "uptime_seconds": round(uptime),
            "tool_calls": tool_total,
            "tool_failures": tool_fail,
            "tool_success_rate": round(tool_success_rate, 4),
            "llm_p95_latency": round(llm_p95, 3) if llm_p95 else None,
            "step_limit_rate": round(step_limit / step_total, 4),
        }


_collector = MetricsCollector()


def get_metrics() -> MetricsCollector:
    return _collector


# ── 快捷函数 ──

def record_tool_call(success: bool):
    _collector.inc("tool.total")
    if not success:
        _collector.inc("tool.failure")


def record_llm_call(duration: float):
    _collector.record_latency("llm.invoke", duration)
    _collector.inc("llm.total")


def record_step():
    _collector.inc("orchestration.step")


def record_step_limit():
    _collector.inc("orchestration.step_limit")


def record_rejection():
    _collector.inc("review.rejected")


def record_approval():
    _collector.inc("review.approved")
