# ── 工具层 ──

class ToolException(Exception):
    def __init__(self, tool_name: str, task_id: str, error_type: str,
                 detail: str, suggested_action: str = "retry"):
        self.tool_name = tool_name
        self.task_id = task_id
        self.error_type = error_type
        self.detail = detail
        self.suggested_action = suggested_action
        super().__init__(f"[{tool_name}] {detail}")

    def to_dict(self) -> dict:
        return {
            "tool_name": self.tool_name,
            "task_id": self.task_id,
            "error_type": self.error_type,
            "detail": self.detail,
            "suggested_action": self.suggested_action,
        }


# ── 模型层 ──

class ModelLayerException(Exception):
    def __init__(self, error_type: str, detail: str,
                 model_used: str = "", recoverable: bool = True):
        self.error_type = error_type
        self.detail = detail
        self.model_used = model_used
        self.recoverable = recoverable
        super().__init__(detail)

    def to_dict(self) -> dict:
        return {
            "error_type": self.error_type,
            "detail": self.detail,
            "model_used": self.model_used,
            "recoverable": self.recoverable,
        }
