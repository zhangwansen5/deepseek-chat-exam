"""Pydantic request / response schemas."""

from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator


def _to_iso_utc(value: datetime) -> str:
    """Serialize a naive-UTC datetime stored in MySQL as ISO-8601 with ``Z``."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


UTCDateTime = Annotated[datetime, PlainSerializer(_to_iso_utc, return_type=str)]

USERNAME_PATTERN = r"^[A-Za-z0-9_\u4e00-\u9fa5]+$"
DEFAULT_TITLE = "新对话"


# --------------------------------------------------------------------------- auth
class RegisterRequest(BaseModel):
    username: str = Field(min_length=2, max_length=32)
    password: str = Field(min_length=6, max_length=64)

    @field_validator("username")
    @classmethod
    def _clean_username(cls, value: str) -> str:
        import re

        value = value.strip()
        if not (2 <= len(value) <= 32) or not re.fullmatch(USERNAME_PATTERN, value):
            raise ValueError("用户名需为 2-32 位字母、数字、下划线或中文")
        return value


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=64)

    @field_validator("username")
    @classmethod
    def _strip_username(cls, value: str) -> str:
        return value.strip()


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    created_at: UTCDateTime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ------------------------------------------------------------------- conversations
class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=60)


class ConversationRename(BaseModel):
    title: str = Field(min_length=1, max_length=60)

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("标题不能为空")
        return value


class ConversationSummary(BaseModel):
    id: int
    title: str
    created_at: UTCDateTime
    updated_at: UTCDateTime
    message_count: int = 0


class Source(BaseModel):
    url: str
    title: str | None = None
    site_name: str | None = None
    snippet: str | None = None
    published_at: str | None = None
    site_icon: str | None = None


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: Literal["user", "assistant"]
    content: str
    reasoning_content: str | None = None
    model: str | None = None
    thinking_enabled: bool = False
    web_search_enabled: bool = False
    sources: list[dict] | None = None
    annotations: list | None = None
    status: Literal["streaming", "completed", "stopped", "error"] = "completed"
    error_message: str | None = None
    created_at: UTCDateTime


class ConversationList(BaseModel):
    items: list[ConversationSummary]


class ConversationDetail(BaseModel):
    id: int
    title: str
    created_at: UTCDateTime
    updated_at: UTCDateTime
    messages: list[MessageOut]


# ---------------------------------------------------------------------------- chat
ModelId = Literal["deepseek-flash", "deepseek-v4-pro"]


class ChatRequest(BaseModel):
    conversation_id: int | None = None
    content: str = Field(min_length=1, max_length=8000)
    model: ModelId = "deepseek-flash"
    thinking: bool = False
    web_search: bool = False

    @field_validator("content")
    @classmethod
    def _clean_content(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("消息内容不能为空")
        return value
