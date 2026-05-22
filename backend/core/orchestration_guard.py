from backend.core.logger import get_logger
from dataclasses import dataclass
from typing import Optional

logger = get_logger(__name__)


@dataclass
class GuardResult:
    action: str  # "continue" | "force_terminate"
    reason: str = ""
    fallback_route: Optional[str] = None


class OrchestrationGuard:
    def __init__(self, max_steps: int = 20, max_no_progress: int = 3):
        self.max_steps = max_steps
        self.max_no_progress = max_no_progress

    def check(self, state: dict) -> GuardResult:
        step_count = state.get("step_count", 0)
        no_progress_count = state.get("no_progress_count", 0)
        replan_count = state.get("replan_count", 0)

        if step_count >= self.max_steps:
            logger.warning(f"[Guard] 步数超限 {step_count}/{self.max_steps}")
            return GuardResult(
                action="force_terminate",
                reason=f"步数超限（{step_count}/{self.max_steps}）",
                fallback_route="answer_agent",
            )

        if no_progress_count >= self.max_no_progress:
            logger.warning(f"[Guard] 连续无进展 {no_progress_count}/{self.max_no_progress}")
            return GuardResult(
                action="force_terminate",
                reason=f"连续{self.max_no_progress}步无有效进展",
                fallback_route="answer_agent",
            )

        if replan_count > 8:
            logger.warning(f"[Guard] 重规划超限 {replan_count}/8")
            return GuardResult(
                action="force_terminate",
                reason="重规划次数超限",
                fallback_route="answer_agent",
            )

        return GuardResult(action="continue")

