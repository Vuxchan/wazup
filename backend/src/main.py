from fastapi import FastAPI
from src.api import health
from src.api.main import api_router
from src.core.config import settings
from fastapi.middleware.cors import CORSMiddleware
from src.core.socket import sio_app
from src.core.observability import ObservabilityMiddleware, setup_logging

setup_logging()

app = FastAPI(title=settings.PROJECT_NAME)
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