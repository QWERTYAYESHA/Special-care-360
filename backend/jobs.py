"""Background jobs: missed-dose checks, panic delivery retries, panic emails,
appointment reminders and progress-video retention.

They run in exactly one place in production: the worker (`worker.py`). The API
runs them too unless RUN_BACKGROUND_JOBS=false, so a single local process
(./run.sh) keeps working. Every job is idempotent — notification ids are
deterministic, panic delivery is transactional, emails take a lease, reminders
are de-duplicated through `appointmentReminders` — so an overlap while
switching over sends nothing twice.

Each loop records its last successful run; `status()` reports a job as stale
when it has not succeeded for three of its intervals, which `/health` on the
worker turns into a 503 for the uptime check.
"""
import asyncio
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

from appointment_reminders import send_appointment_reminders
from firebase_admin_init import is_placeholder_mode
from medication_monitor import check_missed_medication_doses
from panic_delivery import process_pending_alerts, process_pending_emails

logger = logging.getLogger(__name__)


def _purge_expired_clips():
    from routers import progress_videos
    return progress_videos.purge_expired_clips()


def _interval(name, default, minimum):
    return max(minimum, int(os.getenv(name, str(default))))


# name -> (function, seconds between runs, message logged when it returns a count)
JOBS = {
    "medication_monitor": (check_missed_medication_doses,
                           _interval("MEDICATION_MONITOR_INTERVAL_SECONDS", 60, 30), None),
    "panic_delivery": (process_pending_alerts, 2, None),
    "panic_email": (process_pending_emails, 5, None),
    "appointment_reminders": (send_appointment_reminders,
                              _interval("APPOINTMENT_REMINDER_INTERVAL_SECONDS", 300, 60), "Sent %d appointment reminders"),
    "progress_video_retention": (_purge_expired_clips, 24 * 60 * 60, "Purged %d expired progress videos"),
}

_last_success: dict[str, float] = {}
_started_at: float | None = None


def enabled_in_api() -> bool:
    return os.getenv("RUN_BACKGROUND_JOBS", "true").strip().lower() not in ("false", "0", "no")


async def _loop(name, executor):
    function, interval, message = JOBS[name]
    while True:
        try:
            result = await asyncio.get_running_loop().run_in_executor(executor, function)
            _last_success[name] = time.monotonic()
            if message and result:
                logger.info(message, result)
        except Exception:
            logger.exception("Background job %s failed; will retry", name)
        await asyncio.sleep(interval)


def start():
    """Start every job on its own thread pool. Returns a stop coroutine function."""
    global _started_at
    # Safety scans have capacity independent of request/AI/authentication work.
    executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="safety")
    tasks = []
    if is_placeholder_mode():
        logger.warning("Background jobs are disabled in placeholder Firestore mode.")
    else:
        ZoneInfo("Asia/Karachi")  # Fail startup on missing timezone data, not silently disable safety scans.
        _started_at = time.monotonic()
        tasks = [asyncio.create_task(_loop(name, executor), name=name) for name in JOBS]
        logger.info("Background jobs started: %s", ", ".join(JOBS))

    async def stop():
        for task in tasks:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        executor.shutdown(wait=False, cancel_futures=True)

    return stop


def status(now=None):
    """Per-job health: seconds since the last success, and whether that is too long."""
    now = now or time.monotonic()
    if _started_at is None:
        return {"running": False, "jobs": {}}
    jobs = {}
    for name, (_, interval, _) in JOBS.items():
        last = _last_success.get(name)
        since = now - (last if last is not None else _started_at)
        # A job gets three intervals (at least two minutes) before it counts as stalled.
        jobs[name] = {"secondsSinceSuccess": round(since), "stale": since > max(3 * interval, 120)}
    return {"running": True, "jobs": jobs}
