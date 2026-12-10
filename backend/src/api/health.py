import logging

from fastapi import APIRouter, Response, status
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from src.core.db import engine

logger = logging.getLogger(__name__)

# For Kubernetes and Prometheus only: the public gateway must not route these paths
router = APIRouter(include_in_schema=False)


@router.get("/healthz")
async def healthz():
    # Liveness. No database here: a database outage must not restart every pod.
    return {"status": "ok"}


@router.get("/readyz")
def readyz(response: Response):
    # Readiness. On failure the pod stops receiving traffic but keeps running.
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        logger.warning("Readiness check failed: %s", error)
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "database unavailable"}
    return {"status": "ok"}


@router.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
