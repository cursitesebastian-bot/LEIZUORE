import uuid

import pytest

from app.jobs import CRON_JOBS, DAILY_AT_UTC, WorkerSettings, build_cron_jobs, cron_fields, notify_user
from app.queue import enqueue
from app.services.messaging import console


@pytest.mark.parametrize(
    "seconds, fields",
    [
        (10, {"second": {0, 10, 20, 30, 40, 50}}),
        (60, {"minute": set(range(60)), "second": 0}),  # every minute
        (300, {"minute": set(range(0, 60, 5)), "second": 0}),  # every 5 minutes
        (1800, {"minute": {0, 30}, "second": 0}),
        (3600, {"hour": set(range(24)), "minute": 0, "second": 0}),  # hourly
        (6 * 3600, {"hour": {0, 6, 12, 18}, "minute": 0, "second": 0}),
        (86400, {"hour": 20, "minute": 15, "second": 0}),  # daily at 02:00 Asia/Kathmandu
    ],
)
def test_intervals_become_arq_cron_fields(seconds, fields):
    assert cron_fields(seconds) == fields


def test_the_daily_job_runs_at_2am_in_kathmandu():
    from datetime import datetime, timezone

    from app.utils import NPT

    hour, minute = DAILY_AT_UTC
    assert datetime(2027, 1, 1, hour, minute, tzinfo=timezone.utc).astimezone(NPT).strftime("%H:%M") == "02:00"


@pytest.mark.parametrize("seconds", [0, -60, 7, 45, 90, 420, 5400, 172800])
def test_intervals_that_do_not_tile_a_minute_hour_or_day_are_refused_loudly(seconds):
    with pytest.raises(ValueError):
        cron_fields(seconds)


def test_build_cron_jobs_names_each_job_after_its_function():
    async def expire_holds(ctx):
        return 0

    async def settle_bookings(ctx):
        return 0

    jobs = build_cron_jobs([(expire_holds, 60), (settle_bookings, 3600)])
    assert [j.name for j in jobs] == ["expire_holds", "settle_bookings"]
    assert jobs[0].coroutine is expire_holds and jobs[0].second == 0 and jobs[0].minute == set(range(60))
    assert jobs[1].hour == set(range(24)) and jobs[1].minute == 0


def test_the_arq_worker_runs_exactly_the_cron_jobs_list():
    # scripts/dev_stack.py reads the same CRON_JOBS list, so production and local development agree.
    assert [j.name for j in WorkerSettings.cron_jobs] == [fn.__name__ for fn, _ in CRON_JOBS]
    assert [j.coroutine for j in WorkerSettings.cron_jobs] == [fn for fn, _ in CRON_JOBS]
    for fn, seconds in CRON_JOBS:
        cron_fields(seconds)  # a bad interval is caught here as well as at import
    assert notify_user in WorkerSettings.functions


async def test_enqueued_jobs_run_inline_in_tests(mk):
    console.outbox.clear()
    user = await mk.user(phone="+9779841234567")
    await enqueue("notify_user", str(user.id), "Booking confirmed", "See you Friday")
    assert [(m.channel, m.to) for m in console.outbox] == [("sms", "+9779841234567")]
    assert console.outbox[0].body == "Booking confirmed: See you Friday"


async def test_notify_user_ignores_unknown_users_and_falls_back_to_email(mk):
    console.outbox.clear()
    await enqueue("notify_user", str(uuid.uuid4()), "Hello", "Nobody home")
    assert console.outbox == []
    await enqueue("notify_user", str((await mk.user(email="a@example.com")).id), "Hello", "Body")
    assert [(m.channel, m.to, m.subject) for m in console.outbox] == [("email", "a@example.com", "Hello")]
