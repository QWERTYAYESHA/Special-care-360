"""Background-job worker: runs `jobs.py` in one process, separate from the API.

    uvicorn worker:app --port 8080

Run exactly one copy (Cloud Run: min and max instances 1, CPU always
allocated). Set RUN_BACKGROUND_JOBS=false on the API so the jobs run only
here and the API can be scaled to several copies.

GET /health returns 503 when a job has not succeeded for three of its
intervals, for the uptime check.
"""
import logging
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import JSONResponse

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

from firebase_admin_init import init_firebase  # noqa: E402  (after load_dotenv)
import jobs  # noqa: E402

init_firebase()


@asynccontextmanager
async def lifespan(_app):
    stop = jobs.start()
    try:
        yield
    finally:
        await stop()


app = FastAPI(title="Special Care 360 worker", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


@app.get("/health")
async def health():
    state = jobs.status()
    healthy = state["running"] and not any(job["stale"] for job in state["jobs"].values())
    return JSONResponse({"status": "healthy" if healthy else "unhealthy", **state}, status_code=200 if healthy else 503)
