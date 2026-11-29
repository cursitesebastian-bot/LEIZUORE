"""Background job dispatch.

Jobs are plain async functions in app/jobs.py, run by an ARQ worker
(`arq app.jobs.WorkerSettings`). In tests, with JOBS_INLINE=true, and with
REDIS_URL=fakeredis:// (no worker could share that store) they run immediately
in-process, so local development needs no worker.
"""

import structlog
from arq import create_pool
from arq.connections import ArqRedis, RedisSettings

from app.config import get_settings

log = structlog.get_logger()
_pool: ArqRedis | None = None


def _inline() -> bool:
    s = get_settings()
    return s.environment == "test" or s.jobs_inline or s.redis_url.startswith("fakeredis:")


async def enqueue(job: str, *args) -> None:
    if _inline():
        from app import jobs

        await getattr(jobs, job)({}, *args)
        return
    global _pool
    if _pool is None:
        _pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
    await _pool.enqueue_job(job, *args)
