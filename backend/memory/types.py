import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class MemoryItem(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    content: str
    importance: float = 0.5
    embedding: Optional[list[float]] = None
    last_accessed: datetime = Field(default_factory=datetime.now)

    def to_context(self) -> str:
        return self.content


class MemoryCandidate(BaseModel):
    content: str
    importance: float = 0.5
