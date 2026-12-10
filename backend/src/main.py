import logging
from fastapi import FastAPI
from src.api import health
from src.api.main import api_router
from src.core.config import settings
from fastapi.middleware.cors import CORSMiddleware
from src.core.socket import sio_app
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from contextlib import asynccontextmanager
from src import crud
from src.core.cloudinary import delete_orphan_files
from src.core.db import engine
from src.core.observability import ObservabilityMiddleware, setup_logging
from sqlmodel import Session

setup_logging()
logger = logging.getLogger(__name__)

def cleanup_pending_files():
    with Session(engine) as session:
        public_ids = crud.get_pending_file_ids(session=session)
        deleted = delete_orphan_files(public_ids)
        crud.delete_pending_files(session=session, public_ids=deleted)

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting scheduler")
    scheduler = BackgroundScheduler()
    trigger = CronTrigger(hour=0, minute=0)
    scheduler.add_job(cleanup_pending_files, trigger)
    scheduler.start()
    yield
    logger.info("Shutting down scheduler")
    scheduler.shutdown()

app = FastAPI(title=settings.PROJECT_NAME, lifespan=lifespan)
app.mount('/socket.io', app=sio_app)  

if settings.all_cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.all_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# Added last so it wraps every other middleware
app.add_middleware(ObservabilityMiddleware)

app.include_router(health.router)
app.include_router(api_router, prefix=settings.API_V1_STR)