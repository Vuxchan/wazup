"""Delete images that were uploaded but never sent. Run daily: python -m src.cleanup"""
import logging
from itertools import batched
from sqlmodel import Session
from src import crud
from src.core.cloudinary import delete_orphan_files
from src.core.db import engine
from src.core.observability import setup_logging

logger = logging.getLogger(__name__)

def cleanup_pending_files() -> None:
    with Session(engine) as session:
        # Cloudinary deletes at most 100 files per call
        for public_ids in batched(crud.get_pending_file_ids(session), 100):
            deleted = list(delete_orphan_files(list(public_ids)))
            crud.delete_pending_files(session, deleted)
            logger.info("Orphan images deleted", extra={"fields": {"count": len(deleted)}})

if __name__ == "__main__":
    setup_logging()
    cleanup_pending_files()
