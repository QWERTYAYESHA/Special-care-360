"""Per-user rate limits for costly or abusable endpoints.

Usage:  current_user: dict = Depends(rate_limited("ai"))

Limits are counted in memory per server process (sliding windows), which is
enough to stop one account looping an endpoint. When the API runs as several
instances (Phase 4), each instance counts separately, so the effective limit
is multiplied by the instance count; move the counters to a shared store then.

Panic alerts are deliberately never rate limited.
"""
import os
import threading
import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException

from middleware.auth_middleware import get_current_user

# name -> (per minute, per day). Override with RATE_LIMIT_<NAME>=minute,day
DEFAULT_LIMITS = {
    "ai": (10, 100),            # Cohere calls: ABC analysis, IEP drafts, next goal, video summaries
    "upload": (10, 100),        # documents and progress videos
    "payment": (10, 50),        # Safepay checkout and confirmation
    "account": (20, 200),       # admin creating user accounts
}

_lock = threading.Lock()
_hits: dict[tuple[str, str], deque] = defaultdict(deque)


def limits_for(name: str) -> tuple[int, int]:
    raw = os.getenv(f"RATE_LIMIT_{name.upper()}", "")
    try:
        minute, day = (int(part) for part in raw.split(","))
        if minute > 0 and day > 0:
            return minute, day
    except ValueError:
        pass
    return DEFAULT_LIMITS[name]


def check(name: str, key: str, now: float | None = None) -> None:
    """Record one hit for key, or raise 429 if a window is full."""
    per_minute, per_day = limits_for(name)
    now = time.monotonic() if now is None else now
    with _lock:
        hits = _hits[(name, key)]
        while hits and now - hits[0] >= 86400:
            hits.popleft()
        recent = sum(1 for t in hits if now - t < 60)
        if recent >= per_minute:
            oldest_recent = next(t for t in hits if now - t < 60)
            retry = max(1, int(60 - (now - oldest_recent)) + 1)
            raise HTTPException(429, f"Too many requests. Try again in {retry} seconds.", headers={"Retry-After": str(retry)})
        if len(hits) >= per_day:
            retry = max(1, int(86400 - (now - hits[0])) + 1)
            raise HTTPException(429, "Daily limit reached for this feature. Try again tomorrow.", headers={"Retry-After": str(retry)})
        hits.append(now)


def reset() -> None:
    """Clear all counters (tests)."""
    with _lock:
        _hits.clear()


def rate_limited(name: str):
    if name not in DEFAULT_LIMITS:
        raise ValueError(f"Unknown rate limit {name!r}")

    async def dependency(current_user: dict = Depends(get_current_user)) -> dict:
        check(name, current_user["uid"])
        return current_user

    return dependency
