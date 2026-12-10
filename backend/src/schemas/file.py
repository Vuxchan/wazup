from sqlmodel import SQLModel
from uuid import UUID

class BaseFile(SQLModel):
    id: UUID
    url: str