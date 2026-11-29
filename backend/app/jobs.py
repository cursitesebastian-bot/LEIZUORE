"""Background jobs (ARQ). Every job opens its own DB session and is safe to retry.

Production:  arq app.jobs.WorkerSettings
Local:       scripts/dev_stack.py runs the same CRON_JOBS list in a tiny asyncio scheduler and runs
             enqueued jobs inline (REDIS_URL=fakeredis:// / JOBS_INLINE=true), so no worker is needed.

Adding a job
- Scheduled: write `async def my_job(ctx) -> ...` and append `(my_job, seconds)` to CRON_JOBS. The ARQ
  worker and the dev stack both read that list, so production and local agree.
- On demand: write the function with `ctx` first, add it to WorkerSettings.functions, and call
  `await queue.enqueue("my_job", arg)`.
"""

import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC

import structlog
from arq.connections import RedisSettings
from arq.cron import CronJob, cron

from app.config import get_settings
from app.db import get_sessionmaker
from app.models import User
from app.services import messaging

log = structlog.get_logger()

JobFn = Callable[[dict], Awaitable[object]]

# (job function, run every N seconds). Empty until the booking, payment and listing jobs land.
CRON_JOBS: list[tuple[JobFn, int]] = []

# Daily jobs run at 02:00 Asia/Kathmandu = 20:15 UTC in the ARQ worker.
DAILY_AT_UTC = (20, 15)


async def notify_user(ctx, user_id: str, subject: str, body: str) -> None:
    async with get_sessionmaker()() as session:
        user = await session.get(User, uuid.UUID(user_id))
    if user:
        await messaging.send_to_user(user.phone, user.email, subject, body)


def cron_fields(interval_seconds: int) -> dict:
    """ARQ cron fields (UTC) for 'every N seconds'. Only intervals that tile a minute, an hour or a day evenly."""
    n = interval_seconds
    if n <= 0:
        raise ValueError(f"Cron interval must be positive, got {n}s")
    if n < 60 and 60 % n == 0:
        return {"second": set(range(0, 60, n))}
    if n % 60 == 0 and n < 3600 and 3600 % n == 0:
        return {"minute": set(range(0, 60, n // 60)), "second": 0}
    if n % 3600 == 0 and n < 86400 and 86400 % n == 0:
        return {"hour": set(range(0, 24, n // 3600)), "minute": 0, "second": 0}
    if n == 86400:
        return {"hour": DAILY_AT_UTC[0], "minute": DAILY_AT_UTC[1], "second": 0}
    raise ValueError(f"Cron interval of {n}s does not divide a minute, hour or day evenly")


def build_cron_jobs(entries: list[tuple[JobFn, int]]) -> list[CronJob]:
    return [cron(fn, name=fn.__name__, **cron_fields(seconds)) for fn, seconds in entries]


def _redis_settings() -> RedisSettings:
    url = get_settings().redis_url
    return RedisSettings() if url.startswith("fakeredis:") else RedisSettings.from_dsn(url)


async def startup(ctx) -> None:
    get_settings().validate_production()


class WorkerSettings:
    functions = [notify_user]
    cron_jobs = build_cron_jobs(CRON_JOBS)
    redis_settings = _redis_settings()
    on_startup = startup
    timezone = UTC
