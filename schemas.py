from datetime import datetime
from typing import Any, ConfigDict

from pydantic import BaseModel


class CurrentTaskResponse(BaseModel):
    has_active_task: bool
    id: int | None = None
    target: str | None = None
    count: int | None = None
    detail: str | None = None
    platform: str | None = None
    task_type: str | None = None
    status: str | None = None


class AccountResponse(BaseModel):
    id: int
    platform: str
    username: str | None = None
    email_id: int | None = None
    cookies: dict[str, Any] | list[Any] | None = None
    user_agent: str | None = None
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)