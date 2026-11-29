"""scripts/dev_stack.py: the pieces as unit tests, and (with --pg) the whole thing booted for real."""

import asyncio
import importlib.util
import os
import random
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest

from conftest import BACKEND_DIR, DEV_DATA

SCRIPT = BACKEND_DIR / "scripts" / "dev_stack.py"
spec = importlib.util.spec_from_file_location("dev_stack", SCRIPT)
dev_stack = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dev_stack)

SCRATCH = DEV_DATA / "pytest-devstack-unit"


@pytest.fixture
def scratch():
    shutil.rmtree(SCRATCH, ignore_errors=True)
    SCRATCH.mkdir(parents=True)
    yield SCRATCH
    shutil.rmtree(SCRATCH, ignore_errors=True)


# ------------------------------------------------------------ arguments and environment
def test_arguments_default_to_the_documented_values():
    args = dev_stack.parse_args([])
    assert (args.port, args.frontend_url, args.reset, args.seed) == (8000, None, False, False)
    assert args.data_dir == BACKEND_DIR / ".devdata" and args.host == "localhost"
    args = dev_stack.parse_args(["--port", "8123", "--data-dir", "x", "--frontend-url", "http://localhost:3100", "--reset", "--seed"])
    assert (args.port, args.data_dir, args.frontend_url, args.reset, args.seed) == (8123, Path("x"), "http://localhost:3100", True, True)


def test_the_environment_defaults_make_a_service_free_development_setup(scratch):
    env = dev_stack.env_defaults(8123, scratch)
    assert env["ENVIRONMENT"] == "development"
    assert env["REDIS_URL"] == "fakeredis://" and env["JOBS_INLINE"] == "true"
    assert env["DEV_OTP_CODE"] == "123456" and env["PAYMENTS_MODE"] == "mock"
    assert env["STORAGE_BACKEND"] == "local" and env["LOCAL_UPLOAD_DIR"] == str(scratch / "uploads")
    assert env["API_PUBLIC_URL"] == "http://localhost:8123"  # uploads URLs follow --port


def test_apply_env_keeps_what_is_already_set_but_always_uses_the_stacks_own_database(monkeypatch, scratch):
    for name in ("ENVIRONMENT", "DEV_OTP_CODE", "DATABASE_URL", "FRONTEND_URL", "OTP_SEND_LIMIT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DEV_OTP_CODE", "654321")  # chosen by the developer
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://prod.example/zoure")  # a stale shell variable
    dev_stack.apply_env(dev_stack.env_defaults(8000, scratch), "postgresql+asyncpg://postgres:@127.0.0.1:5555/zoure", None)
    assert os.environ["DEV_OTP_CODE"] == "654321" and os.environ["ENVIRONMENT"] == "development"
    assert os.environ["DATABASE_URL"] == "postgresql+asyncpg://postgres:@127.0.0.1:5555/zoure"
    assert os.environ["FRONTEND_URL"] == "http://localhost:3000" and os.environ["OTP_SEND_LIMIT"] == "1000"


def test_the_frontend_url_flag_beats_the_environment_which_beats_the_default(monkeypatch, scratch):
    defaults = dev_stack.env_defaults(8000, scratch)
    monkeypatch.setenv("FRONTEND_URL", "http://from-env:3000")
    dev_stack.apply_env(defaults, "postgresql+asyncpg://x/y", None)
    assert os.environ["FRONTEND_URL"] == "http://from-env:3000"
    dev_stack.apply_env(defaults, "postgresql+asyncpg://x/y", "http://localhost:3100,http://localhost:3200")
    assert os.environ["FRONTEND_URL"] == "http://localhost:3100,http://localhost:3200"


def test_a_busy_port_is_detected():
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        assert dev_stack.port_in_use("localhost", taken.getsockname()[1]) is True
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        free = probe.getsockname()[1]
    assert dev_stack.port_in_use("localhost", free) is False


# ------------------------------------------------------------ scheduler
async def test_the_scheduler_calls_every_job_on_its_own_interval():
    calls = {"fast": 0, "slow": 0}

    async def fast(ctx):
        calls["fast"] += 1

    async def slow(ctx):
        calls["slow"] += 1

    task = asyncio.create_task(dev_stack.run_scheduler([(fast, 0.05), (slow, 0.3)], first_delay=0))
    await asyncio.sleep(0.5)
    task.cancel()
    assert calls["fast"] >= 4 and 1 <= calls["slow"] <= 3 and calls["fast"] > calls["slow"]


async def test_a_failing_job_is_retried_and_does_not_stop_the_others():
    calls = {"bad": 0, "good": 0}

    async def bad(ctx):
        calls["bad"] += 1
        raise RuntimeError("boom")

    async def good(ctx):
        calls["good"] += 1

    task = asyncio.create_task(dev_stack.run_scheduler([(bad, 0.05), (good, 0.05)], first_delay=0))
    await asyncio.sleep(0.4)
    task.cancel()
    assert calls["bad"] >= 3 and calls["good"] >= 3


async def test_the_scheduler_passes_the_arq_style_context_and_copes_with_no_jobs():
    seen = []

    async def job(ctx):
        seen.append(ctx)

    task = asyncio.create_task(dev_stack.run_scheduler([(job, 10)], first_delay=0))
    await asyncio.sleep(0.1)
    task.cancel()
    assert seen == [{}]
    await asyncio.wait_for(dev_stack.run_scheduler([]), timeout=1)  # returns at once


# ------------------------------------------------------------ seeding and reset
def write_seed(root: Path, body: str) -> None:
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    (root / "scripts" / "seed.py").write_text(body)


def test_seed_runs_only_when_the_script_exists_and_there_are_no_listings(scratch, monkeypatch, capsys):
    monkeypatch.setattr(dev_stack, "BACKEND_DIR", scratch)
    listings = {"n": 0}

    async def fake_count(uri):
        return listings["n"]

    monkeypatch.setattr(dev_stack, "count_listings", fake_count)
    marker = scratch / "seeded.txt"

    dev_stack.maybe_seed("postgresql://unused")  # no seed.py yet
    assert "does not exist yet" in capsys.readouterr().out and not marker.exists()

    write_seed(scratch, f"import os, pathlib; pathlib.Path(r'{marker}').write_text(os.environ.get('MARKER', 'ran'))")
    listings["n"] = 3
    dev_stack.maybe_seed("postgresql://unused")  # listings exist already
    assert "already has listings" in capsys.readouterr().out and not marker.exists()

    listings["n"] = 0
    monkeypatch.setenv("MARKER", "with-the-stacks-environment")
    dev_stack.maybe_seed("postgresql://unused")
    assert marker.read_text() == "with-the-stacks-environment"  # the script inherits the environment (DATABASE_URL...)


def test_a_failing_seed_script_is_reported_but_does_not_stop_the_stack(scratch, monkeypatch, capsys):
    monkeypatch.setattr(dev_stack, "BACKEND_DIR", scratch)

    async def no_listings(uri):
        return 0

    monkeypatch.setattr(dev_stack, "count_listings", no_listings)
    write_seed(scratch, "raise SystemExit(3)")
    dev_stack.maybe_seed("postgresql://unused")
    assert "seed.py failed (exit code 3)" in capsys.readouterr().out


def test_reset_removes_the_database_and_uploads_but_nothing_else(scratch):
    (scratch / "pg").mkdir()
    (scratch / "pg" / "PG_VERSION").write_text("16")
    (scratch / "uploads" / "public").mkdir(parents=True)
    (scratch / "uploads" / "public" / "a.webp").write_bytes(b"x")
    (scratch / "pytest-pg").mkdir()  # somebody else's data in the same folder
    dev_stack.reset_data(scratch)
    assert not (scratch / "pg").exists() and not (scratch / "uploads").exists()
    assert (scratch / "pytest-pg").exists()


# ------------------------------------------------------------ the real thing
class Stack:
    """The dev stack as a subprocess; output is collected in a thread."""

    def __init__(self, port: int, data_dir: Path, *extra: str):
        self.lines: list[str] = []
        env = {k: v for k, v in os.environ.items() if k not in ("ENVIRONMENT", "DEV_OTP_CODE", "REDIS_URL", "FRONTEND_URL")}
        kwargs = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" else {}
        self.proc = subprocess.Popen(
            [sys.executable, str(SCRIPT), "--port", str(port), "--data-dir", str(data_dir), *extra],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, cwd=Path.home(), **kwargs,
        )
        threading.Thread(target=lambda: [self.lines.append(line.rstrip()) for line in self.proc.stdout], daemon=True).start()

    def wait_ready(self, timeout: float = 240) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if any(line.startswith("ZOURE API ready on") for line in self.lines):
                return
            assert self.proc.poll() is None, "dev stack exited early:\n" + "\n".join(self.lines)
            time.sleep(0.3)
        raise AssertionError("dev stack did not become ready:\n" + "\n".join(self.lines))

    def stop(self) -> int:
        self.proc.send_signal(signal.CTRL_BREAK_EVENT if sys.platform == "win32" else signal.SIGTERM)
        return self.proc.wait(timeout=60)

    def kill(self) -> None:
        if self.proc.poll() is None:
            self.proc.kill()


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def sign_in(base: str, phone: str) -> dict:
    api = f"{base}/api/v1"
    assert httpx.post(f"{api}/auth/otp/request", json={"channel": "phone", "identifier": phone}).status_code == 200
    r = httpx.post(f"{api}/auth/otp/verify", json={"channel": "phone", "identifier": phone, "code": "123456", "name": "Dev"})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.pg_only
def test_the_stack_boots_serves_keeps_its_data_and_shuts_down_cleanly():
    from pgserver.utils import PostmasterInfo

    data_dir = DEV_DATA / "pytest-devstack"
    phone = f"98{random.randint(10_000_000, 99_999_999)}"  # fresh number: the data directory is reused between runs
    port = free_port()
    base = f"http://localhost:{port}"
    stack = Stack(port, data_dir, "--frontend-url", "http://localhost:3100")
    try:
        stack.wait_ready()
        assert httpx.get(f"{base}/healthz").json() == {"status": "ok"}
        assert httpx.get(f"{base}/docs").status_code == 200
        first = sign_in(base, phone)
        assert first["user"]["phone"] == f"+977{phone}" and first["user"]["name"] == "Dev"
        r = httpx.options(f"{base}/api/v1/auth/otp/request", headers={"Origin": "http://localhost:3100", "Access-Control-Request-Method": "POST"})
        assert r.headers["access-control-allow-origin"] == "http://localhost:3100"
        assert stack.stop() == 0, "\n".join(stack.lines)
        assert "Application shutdown complete" in "\n".join(stack.lines)
        info = PostmasterInfo.read_from_pgdata(data_dir / "pg")
        assert info is None or not info.is_running()  # PostgreSQL stopped with it

        # Starting again keeps the database: the same person signs back in to the same account.
        stack = Stack(port, data_dir, "--frontend-url", "http://localhost:3100")
        stack.wait_ready()
        assert sign_in(base, phone)["user"]["id"] == first["user"]["id"]
        assert stack.stop() == 0
    finally:
        stack.kill()
