"""Streaming chat endpoint (SSE proxy to DeepSeek)."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from typing import Any

import anyio
from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from ..config import get_settings
from ..database import SessionLocal
from ..deps import CurrentUser, DbSession
from ..models import Conversation, Message, utcnow
from ..schemas import DEFAULT_TITLE, ChatRequest
from ..services import conversations as conv_service
from ..services.deepseek import (
    StreamAccumulator,
    UpstreamError,
    build_payload,
    stream_chat,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["chat"])

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def format_sse(event: str, data: dict[str, Any]) -> str:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\ndata: {payload}\n\n"


@router.post("/stream")
async def chat_stream(
    payload: ChatRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> StreamingResponse:
    settings = get_settings()
    if not settings.deepseek_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="服务端未配置 DEEPSEEK_API_KEY，请在 backend/.env 中配置后重启服务",
        )

    now = utcnow()
    if payload.conversation_id is not None:
        conversation = await conv_service.get_owned_conversation(
            db, current_user.id, payload.conversation_id
        )
        if conversation is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="会话不存在")
        if (
            conversation.title == DEFAULT_TITLE
            and await conv_service.count_messages(db, conversation.id) == 0
        ):
            conversation.title = conv_service.make_title(payload.content)
    else:
        conversation = Conversation(
            user_id=current_user.id,
            title=conv_service.make_title(payload.content),
            created_at=now,
            updated_at=now,
        )
        db.add(conversation)
        await db.flush()

    user_message = Message(
        conversation_id=conversation.id,
        role="user",
        content=payload.content,
        model=payload.model,
        thinking_enabled=payload.thinking,
        web_search_enabled=payload.web_search,
        status="completed",
        created_at=now,
    )
    assistant_message = Message(
        conversation_id=conversation.id,
        role="assistant",
        content="",
        model=payload.model,
        thinking_enabled=payload.thinking,
        web_search_enabled=payload.web_search,
        status="streaming",
        created_at=now,
    )
    db.add_all([user_message, assistant_message])
    conversation.updated_at = now
    await db.commit()
    await db.refresh(user_message)
    await db.refresh(assistant_message)
    await db.refresh(conversation)

    history = list(
        (
            await db.scalars(
                select(Message)
                .where(
                    Message.conversation_id == conversation.id,
                    Message.id != assistant_message.id,
                )
                .order_by(Message.id)
            )
        ).all()
    )
    upstream_payload = build_payload(
        model=payload.model,
        history=history,
        thinking=payload.thinking,
        web_search=payload.web_search,
    )
    meta = {
        "conversation_id": conversation.id,
        "title": conversation.title,
        "user_message_id": user_message.id,
        "assistant_message_id": assistant_message.id,
        "model": payload.model,
        "thinking": payload.thinking,
        "web_search": payload.web_search,
    }

    return StreamingResponse(
        _event_stream(meta, upstream_payload, assistant_message.id, conversation.id),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


async def _event_stream(
    meta: dict[str, Any],
    upstream_payload: dict[str, Any],
    assistant_id: int,
    conversation_id: int,
) -> AsyncIterator[str]:
    accumulator = StreamAccumulator()
    final_status = "completed"
    error_message: str | None = None

    yield format_sse("meta", meta)
    try:
        async for event_name, data in stream_chat(upstream_payload, accumulator):
            yield format_sse(event_name, data)
    except UpstreamError as exc:
        final_status = "error"
        error_message = exc.message
        yield format_sse("error", {"code": exc.code, "message": exc.message})
    except (asyncio.CancelledError, GeneratorExit):
        final_status = "stopped"
        raise
    except Exception:
        logger.exception("Unexpected error while streaming chat")
        final_status = "error"
        error_message = "服务端处理对话时发生异常，请稍后重试"
        yield format_sse("error", {"code": "internal_error", "message": error_message})
    finally:
        # Shielded so a client disconnect still persists partial output.
        with anyio.CancelScope(shield=True):
            try:
                await _finalize_assistant(
                    assistant_id, conversation_id, accumulator, final_status, error_message
                )
            except Exception:
                logger.exception("Failed to persist assistant message %s", assistant_id)

    if final_status == "completed":
        yield format_sse(
            "done",
            {
                "message_id": assistant_id,
                "status": "completed",
                "finish_reason": accumulator.finish_reason,
                "usage": accumulator.usage,
            },
        )


async def _finalize_assistant(
    assistant_id: int,
    conversation_id: int,
    accumulator: StreamAccumulator,
    final_status: str,
    error_message: str | None,
) -> None:
    async with SessionLocal() as session:
        message = await session.get(Message, assistant_id)
        if message is None:
            return
        message.content = accumulator.content
        message.reasoning_content = accumulator.reasoning or None
        message.sources = accumulator.sources or None
        message.annotations = accumulator.annotations
        message.server_tool_calls = accumulator.server_tool_calls
        message.status = final_status
        message.error_message = error_message[:500] if error_message else None
        conversation = await session.get(Conversation, conversation_id)
        if conversation is not None:
            conversation.updated_at = utcnow()
        await session.commit()
