from fastapi import APIRouter, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from fastapi.logger import logger
from sqlmodel import Session
from src.api.deps import SessionDep, CurrentUser
from typing import Any, Optional
from uuid import UUID
from src.models import UploadedFile
from src.models.uploaded_file import FileStatus
from src.schemas import BaseFile, DirectMessageCreate, MessagePublic, GroupMessageCreate, NewMessageUpdate
from src import crud
from src.core.socket import emit_new_message
from src.core.cloudinary import delete_by_public_id

router = APIRouter(tags=["message"], prefix="/messages")

def get_own_image(session: Session, image: Optional[BaseFile], user_id: UUID) -> Optional[UploadedFile]:
    if not image:
        return None

    file = crud.get_file(session, image.id)
    if not file:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")

    if file.uploader_id != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid image id")

    return file

async def discard_pending_image(session: Session, file: UploadedFile) -> None:
    # Drop the half-written message first: delete_file commits the session
    session.rollback()
    try:
        if file.status == FileStatus.PENDING:
            await run_in_threadpool(delete_by_public_id, file.cloudinary_public_id)
            crud.delete_file(session, file.id)
    except Exception:
        logger.exception("Failed to clean up an unsent image")

@router.post("/direct", status_code=status.HTTP_201_CREATED, response_model=MessagePublic) # optimized
async def send_direct_message(session: SessionDep, current_user: CurrentUser, data: DirectMessageCreate) -> Any:
    sender_id = current_user.id
    recipient_id = data.recipient_id
    content = data.content or ""
    file = get_own_image(session, data.image, sender_id)

    try:
        if sender_id == recipient_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Can't message yourself")

        if not content.strip() and not file:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No message content")

        if len(crud.check_friendships(session, sender_id, [recipient_id])) != 0:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"You are not friend of each other {recipient_id}")

        conversation = crud.get_direct_conversation_for_message(session, sender_id, recipient_id)

        message = crud.create_message(session, conversation, sender_id, content, file.url if file else None)

        if file:
            crud.update_file_status(session, file.id)

        crud.upd_conv_after_create_msg(session, conversation.id, message)
    except Exception:
        if file:
            await discard_pending_image(session, file)
        raise

    res = MessagePublic.model_validate(message)

    conversation_update = NewMessageUpdate.from_conversation_update(message, current_user)

    # Commit first: receivers may read the message back through another instance
    session.commit()

    await emit_new_message(conversation_update, res)

    return res

@router.post("/group", status_code=status.HTTP_201_CREATED, response_model=MessagePublic)
async def send_group_message(session: SessionDep, current_user: CurrentUser, data: GroupMessageCreate) -> Any:
    sender_id = current_user.id
    content = data.content or ""
    conversation_id = data.conversation_id
    file = get_own_image(session, data.image, sender_id)

    try:
        conversation = crud.get_conversation_by_id(session, conversation_id, True)
        if not conversation:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

        if not next(filter(lambda p: p.user_id == sender_id, conversation.participants), False):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a conversation member")

        if not content.strip() and not file:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No message content")

        message = crud.create_message(session, conversation, sender_id, content, file.url if file else None)

        if file:
            crud.update_file_status(session, file.id)

        crud.upd_conv_after_create_msg(session, conversation.id, message)
    except Exception:
        if file:
            await discard_pending_image(session, file)
        raise

    res = MessagePublic.model_validate(message)

    conversation_update = NewMessageUpdate.from_conversation_update(message, current_user)

    # Commit first: receivers may read the message back through another instance
    session.commit()

    await emit_new_message(conversation_update, res)

    return res
