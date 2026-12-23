"""SQLAlchemy ORM models."""

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
)
from sqlalchemy.dialects.mysql import DATETIME as MYSQL_DATETIME
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

# MySQL LONGTEXT for long model output; plain TEXT on other dialects.
LongText = Text().with_variant(LONGTEXT(), "mysql")
# Microsecond precision on MySQL so ordering by timestamps is deterministic.
PreciseDateTime = DateTime().with_variant(MYSQL_DATETIME(fsp=6), "mysql")


def utcnow() -> datetime:
    """Naive UTC timestamp (MySQL DATETIME has no timezone)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(PreciseDateTime, nullable=False, default=utcnow)

    conversations: Mapped[list["Conversation"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        Index("ix_conversations_user_updated", "user_id", "updated_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(64), nullable=False, default="新对话")
    created_at: Mapped[datetime] = mapped_column(PreciseDateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(PreciseDateTime, nullable=False, default=utcnow)

    user: Mapped["User"] = relationship(back_populates="conversations")
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Message.id",
    )


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_messages_conversation_id_id", "conversation_id", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(LongText, nullable=False, default="")
    reasoning_content: Mapped[str | None] = mapped_column(LongText, nullable=True)
    model: Mapped[str | None] = mapped_column(String(32), nullable=True)
    thinking_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    web_search_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sources: Mapped[list | None] = mapped_column(JSON, nullable=True)
    annotations: Mapped[list | None] = mapped_column(JSON, nullable=True)
    server_tool_calls: Mapped[list | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="completed")
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(PreciseDateTime, nullable=False, default=utcnow)

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")
