import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from firebase_admin_init import init_firebase
import jobs
from routers import auth, students, daily_care, abc_tracker, panic, ai_insights, teletherapy, regression, therapy_sessions, therapy_timeline, progress_videos, documents, payments, accounts, guardians, push_subscriptions, file_links
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

# Reject missing production credentials; local mocks require an explicit opt-in.
init_firebase()


@asynccontextmanager
async def lifespan(_app):
    # In production the worker (worker.py) runs the background jobs and the API
    # sets RUN_BACKGROUND_JOBS=false, so it can run as several copies.
    stop = jobs.start() if jobs.enabled_in_api() else None
    if stop is None:
        logger.info("Background jobs are off in this process (RUN_BACKGROUND_JOBS=false); the worker runs them.")
    try:
        yield
    finally:
        if stop:
            await stop()


app = FastAPI(
    title="Special Care 360 API",
    description="Special education care coordination platform",
    version="1.0.0",
    lifespan=lifespan,
)

# ── CORS ──────────────────────────────────────────────────────────────────────
# Set ALLOWED_ORIGINS in your .env file as a comma-separated list.
# Example: ALLOWED_ORIGINS=http://localhost:3000,https://yourapp.vercel.app
_raw_origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
ALLOWED_ORIGINS: list[str] = [o.strip() for o in _raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount all routers
app.include_router(auth.router)
app.include_router(students.router)
app.include_router(daily_care.router)
app.include_router(abc_tracker.router)
app.include_router(panic.router)
app.include_router(ai_insights.router)
app.include_router(teletherapy.router)
app.include_router(regression.router)
app.include_router(therapy_sessions.router)
app.include_router(therapy_timeline.router)
app.include_router(progress_videos.router)
app.include_router(documents.router)
app.include_router(payments.router)
app.include_router(accounts.router)
app.include_router(guardians.router)
app.include_router(push_subscriptions.router)
app.include_router(file_links.router)


@app.get("/")
async def root():
    return {
        "app": "Special Care 360 API",
        "status": "running",
        "version": "1.0.0",
        "docs": "/docs",
    }


@app.get("/health")
async def health():
    return {"status": "healthy"}
