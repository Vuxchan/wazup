from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlmodel import Session, delete, select

from src import cleanup
from src.core.db import engine
from src.models import UploadedFile


def test_only_old_pending_images_are_deleted(new_user, monkeypatch):
    user_id = UUID(new_user().user_id)
    now = datetime.now(timezone.utc)

    def add(session, status, age):
        public_id = uuid4().hex
        session.add(UploadedFile(cloudinary_public_id=public_id, uploader_id=user_id, url="https://x", status=status, created_at=now - age))
        return public_id

    with Session(engine) as session:
        session.exec(delete(UploadedFile))
        orphans = {add(session, "pending", timedelta(days=1)) for _ in range(150)}
        kept = {add(session, "used", timedelta(days=1)), add(session, "pending", timedelta(minutes=5))}
        session.commit()

    calls = []
    monkeypatch.setattr(cleanup, "delete_orphan_files", lambda ids: calls.append(ids) or ids)
    cleanup.cleanup_pending_files()

    assert [len(ids) for ids in calls] == [100, 50]
    assert {i for ids in calls for i in ids} == orphans
    with Session(engine) as session:
        assert set(session.exec(select(UploadedFile.cloudinary_public_id))) == kept

    cleanup.cleanup_pending_files()  # nothing left: Cloudinary must not be called
    assert len(calls) == 2
