# File: core/scheduler.py
# Location: discount-hunter/core/scheduler.py
# Purpose: Runs scraper functions at regular intervals using APScheduler.
#          This keeps the bot alive and checking for deals continuously.

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.interval import IntervalTrigger
import logging

# Set up logging so we can see scheduler activity in terminal / Railway logs
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)


def start_scheduler(jobs: list, interval_minutes: int = 30, jitter_seconds: int | None = None):
    """
    Starts the scheduler with the given jobs running every interval_minutes.

    Args:
        jobs             : List of (function, job_name) tuples to schedule
        interval_minutes : How often to run. Default 30 minutes.
        jitter_seconds   : Optional random jitter in seconds to avoid fixed-second spikes.

    The scheduler is blocking — it runs forever until you stop the process.
    On Railway/server: this means the process stays alive and keeps running.

    Usage in main.py:
        from core.scheduler import start_scheduler
        start_scheduler(
            jobs=[(run_all, "all_scrapers")],
            interval_minutes=30
        )
    """
    scheduler = BlockingScheduler(timezone="Asia/Kolkata")
    resolved_jitter = (60 if interval_minutes >= 5 else 0) if jitter_seconds is None else jitter_seconds

    for job_func, job_name in jobs:
        scheduler.add_job(
            job_func,
            trigger=IntervalTrigger(minutes=interval_minutes, jitter=resolved_jitter),
            id=job_name,
            name=job_name,
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=300,  # Allow up to 5 min delay without skipping
        )
        logger.info(f"Scheduled '{job_name}' every {interval_minutes} minutes (jitter={resolved_jitter}s)")

    logger.info("Scheduler started. Press Ctrl+C to stop.")

    try:
        # Run all jobs immediately on first start (don't wait for first interval)
        for job_func, job_name in jobs:
            logger.info(f"Running initial job: {job_name}")
            job_func()

        scheduler.start()

    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler stopped.")