from sqlmodel import SQLModel
from uuid import UUID
from datetime import datetime
from typing import List, Optional
from src.utils import config
from .user import LastMessageSenderPublic
from .file import BaseFile
from src.models import User

class BaseMessage(SQLModel):
    content: Optional[str] = None
    image: Optional[BaseFile] = None

class DirectMessageCreate(BaseMessage):
    model_config = config

    recipient_id: UUID

class GroupMessageCreate(BaseMessage):
    model_config = config

    conversation_id: UUID

class MessagePublic(SQLModel):
    model_config = config

    id: UUID
    content: Optional[str] = None
    img_url: Optional[str] = None
    sender_id: UUID
    conversation_id: UUID
    created_at: datetime

class Message(SQLModel):
    message: str

class LastMessageDisplay(SQLModel):
    model_config = config

    id: UUID
    content: str
    created_at: datetime

class LastMessagePublic(SQLModel):
    @classmethod
    def from_last_message(cls, last_message: Message, sender: User) -> "LastMessagePublic":
        return cls(
            id=last_message.id,
            content=last_message.content,
            created_at=last_message.created_at,
            sender=LastMessageSenderPublic.from_last_message_sender(sender)
        )
    
    model_config = config

    id: UUID
    content: str
    created_at: datetime
    sender: LastMessageSenderPublic