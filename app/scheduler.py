# app/scheduler.py
from __future__ import annotations
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.storage import load_fixtures, save_picks
from app.analysis.simple_model import analyze_fixtures, pick_top_safe

log = logging.getLogger("safepicks.scheduler")

TZ = ZoneInfo("Africa/Johannesburg")   # SAST (UTC+2, no DST)

_scheduler: AsyncIOScheduler | None = None


async def _run_pipeline_for(date_str: str) -> dict:
    """Load fixtures, run deep analysis, save top-5 picks, return summary."""
    fixtures = load_fixtures(date_str) or []
    if not fixtures:
        log.warning("No fixtures found for %s — nothing to analyze", date_str)
        summary = {"ok": True, "date": date_str, "saved": 0, "reason": "no-fixtures"}
        save_picks(date_str, [])  # keep file consistent (empty list)
        return summary

    candidates = analyze_fixtures(fixtures, date_str=date_str)
    top5 = pick_top_safe(candidates, k=5)
    save_picks(date_str, top5)

    log.info("Saved %d picks for %s", len(top5), date_str)
    return {"ok": True, "date": date_str, "saved": len(top5)}


async def run_daily_job() -> dict:
    """Entry point called by APScheduler each morning 09:00 SAST."""
    now_za = datetime.now(TZ)
    date_str = now_za.strftime("%Y-%m-%d")
    log.info("Daily job starting for %s (SAST)", date_str)
    return await _run_pipeline_for(date_str)


async def run_for_tomorrow_if_needed() -> dict:
    """Optional helper that prepares tomorrow's picks (not required)."""
    tomorrow_za = (datetime.now(TZ) + timedelta(days=1)).strftime("%Y-%m-%d")
    log.info("Optional precompute for %s (tomorrow)", tomorrow_za)
    return await _run_pipeline_for(tomorrow_za)


def attach(app):
    """
    Call this from FastAPI startup to create the scheduler,
    and on shutdown to stop it cleanly.
    """
    global _scheduler
    if _scheduler:
        return _scheduler

    sched = AsyncIOScheduler(timezone=TZ)
    # Every day at 09:00 SAST
    sched.add_job(run_daily_job, CronTrigger(hour=9, minute=0, second=0, timezone=TZ), id="daily-0900")
    # (Optional) warm-up for tomorrow at 23:30
    # sched.add_job(run_for_tomorrow_if_needed, CronTrigger(hour=23, minute=30, timezone=TZ), id="prep-2330")

    _scheduler = sched
    return sched


async def start():
    if _scheduler and not _scheduler.running:
        log.info("Starting APScheduler (SAST 09:00 daily)")
        _scheduler.start()


async def shutdown():
    if _scheduler and _scheduler.running:
        log.info("Stopping APScheduler")
        _scheduler.shutdown(wait=False)
