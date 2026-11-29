"""Run the whole ZOURE backend locally with no external services (no Docker, no Redis, no Postgres install).

    backend\\.venv\\Scripts\\python.exe backend\\scripts\\dev_stack.py [--port 8000] [--data-dir backend\\.devdata]
        [--frontend-url http://localhost:3000] [--reset] [--seed]

What it does, in order
  1. starts an embedded PostgreSQL 16 (pgserver) with its files under --data-dir, creates the `zoure` database
  2. applies the Alembic migration
  3. sets development defaults (ENV_DEFAULTS below; anything already set in the environment wins)
  4. with --seed, runs scripts/seed.py once, only if it exists and the database has no listings yet
  5. starts a tiny scheduler that calls every function in app.jobs.CRON_JOBS (the ARQ worker runs the same list)
  6. serves the API with uvicorn in this same process, so the in-process fakeredis is shared by requests and jobs,
     and prints `ZOURE API ready on http://localhost:<port>/docs`

Local behaviour: any phone or email signs in with the code 123456 (DEV_OTP_CODE), payments use the mock provider,
uploads go to <data-dir>/uploads and are served at /uploads/public, and background jobs run inline.
Several copies can run side by side: give each its own --port and --data-dir. Ctrl+C stops everything.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
DB_NAME = "zoure"
DEFAULT_FRONTEND_URL = "http://localhost:3000"
DEV_OTP_CODE = "123456"

log = logging.getLogger("dev_stack")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="dev_stack.py", description="Run the ZOURE API with embedded PostgreSQL.")
    parser.add_argument("--port", type=int, default=8000, help="API port (default 8000)")
    parser.add_argument("--host", default="localhost", help="interface to listen on (default localhost: IPv4 and IPv6)")
    parser.add_argument(
        "--data-dir", type=Path, default=BACKEND_DIR / ".devdata", help="PostgreSQL data and uploads (default backend\\.devdata)"
    )
    parser.add_argument(
        "--frontend-url", default=None, help=f"allowed CORS origin(s), comma separated (default {DEFAULT_FRONTEND_URL})"
    )
    parser.add_argument("--reset", action="store_true", help="delete this stack's database and uploads first")
    parser.add_argument("--seed", action="store_true", help="run scripts/seed.py if the database has no listings")
    return parser.parse_args(argv)


# ----------------------------------------------------------------- environment
def env_defaults(port: int, data_dir: Path) -> dict[str, str]:
    """Development settings for the local stack. Variables already set in the environment are kept."""
    return {
        "ENVIRONMENT": "development",
        "REDIS_URL": "fakeredis://",
        "JOBS_INLINE": "true",
        "DEV_OTP_CODE": DEV_OTP_CODE,
        "PAYMENTS_MODE": "mock",
        "STORAGE_BACKEND": "local",
        "LOCAL_UPLOAD_DIR": str(data_dir / "uploads"),
        "API_PUBLIC_URL": f"http://localhost:{port}",
        # Nobody pays for these SMS, and every browser on this machine shares one IP address: do not lock
        # yourself out while testing sign-in. Export OTP_SEND_LIMIT=3 etc. to see the real limits.
        "OTP_SEND_LIMIT": "1000",
        "OTP_REQUEST_IP_LIMIT": "1000",
        "OTP_VERIFY_IP_LIMIT": "1000",
    }


def apply_env(defaults: dict[str, str], database_url: str, frontend_url: str | None) -> None:
    for name, value in defaults.items():
        os.environ.setdefault(name, value)
    # These two never come from a stale shell: the stack always uses its own database, and a --frontend-url
    # given on the command line beats an exported FRONTEND_URL.
    os.environ["DATABASE_URL"] = database_url
    os.environ["FRONTEND_URL"] = frontend_url or os.environ.get("FRONTEND_URL") or DEFAULT_FRONTEND_URL


# ----------------------------------------------------------------- PostgreSQL
def port_in_use(host: str, port: int) -> bool:
    address = "127.0.0.1" if host == "localhost" else host
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind((address, port))
        except OSError:
            return True
    return False


def _pgserver():
    try:
        import pgserver
    except ImportError:
        sys.exit(
            "pgserver is not installed. Run:\n"
            "  backend\\.venv\\Scripts\\python.exe -m pip install -e backend[devstack]"
        )
    return pgserver


def stop_stale_postgres(pgdata: Path) -> None:
    """A previous run that was killed leaves its PostgreSQL running; stop it so the files can be deleted."""
    from pgserver.utils import PostmasterInfo

    info = PostmasterInfo.read_from_pgdata(pgdata)
    if info is not None and info.is_running():
        _pgserver().pg_ctl(["-m", "fast", "-w", "stop"], pgdata=pgdata)


def reset_data(data_dir: Path) -> None:
    """Delete this stack's database and uploads (not the rest of the data directory)."""
    pgdata = data_dir / "pg"
    if pgdata.exists():
        stop_stale_postgres(pgdata)
        for attempt in range(5):  # Windows releases the files a moment after the server stops
            try:
                shutil.rmtree(pgdata)
                break
            except OSError:
                if attempt == 4:
                    raise
                time.sleep(0.5)
    shutil.rmtree(data_dir / "uploads", ignore_errors=True)


def start_postgres(data_dir: Path):
    pgserver = _pgserver()
    pgdata = data_dir / "pg"
    data_dir.mkdir(parents=True, exist_ok=True)
    if not (pgdata / "PG_VERSION").exists():
        print("Creating the embedded PostgreSQL database (first run in this folder, can take up to a minute)...", flush=True)
    return pgserver.get_server(pgdata, cleanup_mode="stop")


async def ensure_database(admin_uri: str) -> None:
    import asyncpg

    conn = await asyncpg.connect(admin_uri)
    try:
        if not await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", DB_NAME):
            await conn.execute(f'CREATE DATABASE "{DB_NAME}"')
    finally:
        await conn.close()


async def count_listings(uri: str) -> int:
    import asyncpg

    conn = await asyncpg.connect(uri)
    try:
        return await conn.fetchval("SELECT count(*) FROM listings")
    finally:
        await conn.close()


def maybe_seed(uri: str) -> None:
    seed = BACKEND_DIR / "scripts" / "seed.py"
    if not seed.exists():
        print("--seed: scripts/seed.py does not exist yet, nothing to seed.", flush=True)
        return
    if asyncio.run(count_listings(uri)):
        print("--seed: the database already has listings, not seeding again.", flush=True)
        return
    print("Seeding demo data (scripts/seed.py)...", flush=True)
    result = subprocess.run([sys.executable, str(seed)], cwd=BACKEND_DIR)  # inherits DATABASE_URL and the rest
    if result.returncode != 0:
        print(f"WARNING: seed.py failed (exit code {result.returncode}). Starting without demo data.", flush=True)


# ----------------------------------------------------------------- scheduler and server
JobFn = Callable[[dict], Awaitable[object]]


async def run_scheduler(jobs: list[tuple[JobFn, float]], *, first_delay: float = 3.0) -> None:
    """Call every (job, interval_seconds) forever: shortly after start, then every interval.

    The same list drives the ARQ worker in production. A failing run is logged and tried again next time.
    """

    async def run(job: JobFn, interval: float) -> None:
        await asyncio.sleep(min(first_delay, interval))
        while True:
            try:
                await job({})
            except Exception:
                log.exception("cron job %s failed", getattr(job, "__name__", job))
            await asyncio.sleep(interval)

    tasks = [asyncio.create_task(run(job, interval)) for job, interval in jobs]
    try:
        await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            task.cancel()


async def serve(host: str, port: int, jobs: list[tuple[JobFn, float]]) -> None:
    import uvicorn

    from app.main import app

    class DevServer(uvicorn.Server):
        @contextlib.contextmanager
        def capture_signals(self):
            """uvicorn's, minus re-raising the signal afterwards: Ctrl+C, Ctrl+Break and SIGTERM all end in a
            normal return, so main() always gets to stop PostgreSQL."""
            names = ("SIGINT", "SIGTERM", "SIGBREAK")  # SIGBREAK exists on Windows only
            handled = [getattr(signal, name) for name in names if hasattr(signal, name)]
            original = {sig: signal.signal(sig, self.handle_exit) for sig in handled}
            try:
                yield
            finally:
                for sig, handler in original.items():
                    signal.signal(sig, handler)

    server = DevServer(uvicorn.Config(app, host=host, port=port, log_level="info"))
    scheduler = asyncio.create_task(run_scheduler(jobs))
    serving = asyncio.create_task(server.serve())
    while not server.started and not serving.done():
        await asyncio.sleep(0.1)
    if server.started:
        print(f"ZOURE API ready on http://localhost:{port}/docs", flush=True)
    try:
        await serving
    finally:
        scheduler.cancel()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    data_dir = args.data_dir.expanduser().resolve()  # relative to where it was started, before the chdir
    sys.path.insert(0, str(BACKEND_DIR))
    os.chdir(BACKEND_DIR)  # so .env and relative paths behave the same wherever it is started from

    if port_in_use(args.host, args.port):
        print(f"Port {args.port} is already in use. Pick another one with --port.", file=sys.stderr)
        return 1
    if args.reset:
        reset_data(data_dir)

    server = start_postgres(data_dir)
    try:
        asyncio.run(ensure_database(server.get_uri()))
        plain_uri = server.get_uri(database=DB_NAME)
        database_url = plain_uri.replace("postgresql://", "postgresql+asyncpg://", 1)
        apply_env(env_defaults(args.port, data_dir), database_url, args.frontend_url)

        from app import migrations  # imported only now: settings are read when the app modules load

        print(f"Database: {database_url}", flush=True)
        print("Applying database migrations...", flush=True)
        migrations.upgrade(database_url)
        if args.seed:
            maybe_seed(plain_uri)

        from app.jobs import CRON_JOBS

        print(f"Sign in with any phone or email and the code {os.environ['DEV_OTP_CODE']}.", flush=True)
        asyncio.run(serve(args.host, args.port, CRON_JOBS))
    except KeyboardInterrupt:
        pass
    finally:
        server.cleanup()
    return 0


if __name__ == "__main__":
    sys.exit(main())
