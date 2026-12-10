from sqlmodel import SQLModel, Field, DateTime
from uuid import UUID, uuid4
from datetime import datetime, timezone, timedelta
from enum import Enum
from typing import Optional

class FileStatus(str, Enum):
    PENDING = "pending"
    USED = "used"

class FileType(str, Enum):
    IMAGE = "image"

class UploadedFile(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)

    cloudinary_public_id: str

    uploader_id: UUID = Field(foreign_key="user.id")

    type: FileType = Field(default=FileType.IMAGE)

    url: str = Field(nullable=False)

    status: FileStatus = Field(default=FileStatus.PENDING)

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_type=DateTime(timezone=True),  
    )