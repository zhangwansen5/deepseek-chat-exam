"""Conversation persistence helpers."""

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Conversation, Message, utcnow
from ..schemas import DEFAULT_TITLE, ConversationDetail, ConversationSummary, MessageOut

AUTO_TITLE_MAX_LENGTH = 30


def make_title(content: str, max_len: int = AUTO_TITLE_MAX_LENGTH) -> str:
    """Build a short conversation title from the first user message."""
    text = " ".join(content.split())
    if not text:
        return DEFAULT_TITLE
    if len(text) <= max_len:
        return text
    return text[:max_len].rstrip() + "…"


def clean_title(title: str | None) -> str | None:
    """Normalize a user supplied title; ``None`` means "use default"."""
    if title is None:
        return None
    cleaned = " ".join(title.split())
    return cleaned or None


async def count_messages(db: AsyncSession, conversation_id: int) -> int:
    return int(
        await db.scalar(
            select(func.count(Message.id)).where(Message.conversation_id == conversation_id)
        )
        or 0
    )


def to_summary(conversation: Conversation, message_count: int) -> ConversationSummary:
    return ConversationSummary(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        message_count=message_count,
    )


async def list_conversations(db: AsyncSession, user_id: int) -> list[ConversationSummary]:
    stmt = (
        select(Conversation, func.count(Message.id))
        .outerjoin(Message, Message.conversation_id == Conversation.id)
        .where(Conversation.user_id == user_id)
        .group_by(Conversation.id)
        .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
    )
    rows = (await db.execute(stmt)).all()
    return [to_summary(conversation, int(count)) for conversation, count in rows]


async def get_owned_conversation(
    db: AsyncSession, user_id: int, conversation_id: int
) -> Conversation | None:
    return await db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id, Conversation.user_id == user_id
        )
    )


async def create_conversation(
    db: AsyncSession, user_id: int, title: str | None = None
) -> ConversationSummary:
    now = utcnow()
    conversation = Conversation(
        user_id=user_id,
        title=clean_title(title) or DEFAULT_TITLE,
        created_at=now,
        updated_at=now,
    )
    db.add(conversation)
    await db.commit()
    await db.refresh(conversation)
    return to_summary(conversation, 0)


async def get_conversation_detail(
    db: AsyncSession, user_id: int, conversation_id: int
) -> ConversationDetail | None:
    conversation = await get_owned_conversation(db, user_id, conversation_id)
    if conversation is None:
        return None
    messages = (
        await db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.id)
        )
    ).all()
    return ConversationDetail(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        messages=[MessageOut.model_validate(message) for message in messages],
    )


async def rename_conversation(
    db: AsyncSession, user_id: int, conversation_id: int, title: str
) -> ConversationSummary | None:
    conversation = await get_owned_conversation(db, user_id, conversation_id)
    if conversation is None:
        return None
    conversation.title = title
    await db.commit()
    await db.refresh(conversation)
    return to_summary(conversation, await count_messages(db, conversation.id))


async def delete_conversation(db: AsyncSession, user_id: int, conversation_id: int) -> bool:
    result = await db.execute(
        delete(Conversation).where(
            Conversation.id == conversation_id, Conversation.user_id == user_id
        )
    )
    await db.commit()
    return bool(result.rowcount)
