"""OpenTrace FastAPI application entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import capture, health, session
from app.db.database import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    from app.config import ensure_vault_dirs

    init_db()
    ensure_vault_dirs()
    yield


app = FastAPI(
    title="OpenTrace Server",
    description="Browser research trace agent — local backend",
    version="0.2.0",
    lifespan=lifespan,
)

# Allow cross-origin requests from the browser extension
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(session.router)
app.include_router(capture.router)
