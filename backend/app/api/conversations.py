"""Conversation management endpoints (list / create / detail / rename / delete)."""

from fastapi import APIRouter, HTTPException, Response, status

from ..deps import CurrentUser, DbSession
from ..schemas import (
    ConversationCreate,
    ConversationDetail,
    ConversationList,
    ConversationRename,
    ConversationSummary,
)
from ..services import conversations as service

router = APIRouter(prefix="/api/conversations", tags=["conversations"])

NOT_FOUND = "会话不存在"


@router.get("", response_model=ConversationList)
async def list_conversations(current_user: CurrentUser, db: DbSession) -> ConversationList:
    items = await service.list_conversations(db, current_user.id)
    return ConversationList(items=items)


@router.post("", response_model=ConversationSummary, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: ConversationCreate, current_user: CurrentUser, db: DbSession
) -> ConversationSummary:
    cleaned = service.clean_title(payload.title)
    if cleaned is not None and len(cleaned) > 60:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="标题不能超过 60 个字符"
        )
    return await service.create_conversation(db, current_user.id, cleaned)


@router.get("/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(
    conversation_id: int, current_user: CurrentUser, db: DbSession
) -> ConversationDetail:
    detail = await service.get_conversation_detail(db, current_user.id, conversation_id)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND)
    return detail


@router.patch("/{conversation_id}", response_model=ConversationSummary)
async def rename_conversation(
    conversation_id: int,
    payload: ConversationRename,
    current_user: CurrentUser,
    db: DbSession,
) -> ConversationSummary:
    summary = await service.rename_conversation(
        db, current_user.id, conversation_id, payload.title
    )
    if summary is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND)
    return summary


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: int, current_user: CurrentUser, db: DbSession
) -> Response:
    deleted = await service.delete_conversation(db, current_user.id, conversation_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
