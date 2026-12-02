# File: main.py  (FINAL VERSION)
# Location: discount-hunter/main.py

import argparse
import asyncio
import importlib
import logging
import os
from dotenv import load_dotenv
from bot.telegram_notifier import send_alert, send_summary

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
DISCOUNT_THRESHOLD = int((os.getenv("DISCOUNT_THRESHOLD") or "").strip() or "50")
INTERVAL_MINUTES = int((os.getenv("INTERVAL_MINUTES") or "").strip() or "30")

PLATFORMS = [
    ("bigbasket", "scrapers.bigbasket", "BigBasket"),
    ("zepto", "scrapers.zepto", "Zepto"),
    ("blinkit", "scrapers.blinkit", "Blinkit"),
    ("instamart", "scrapers.instamart", "Instamart"),
    ("amazon", "scrapers.amazon", "Amazon"),
    ("flipkart_minutes", "scrapers.flipkart_minutes", "Flipkart Minutes"),
]


def _run_platform(module_path: str, display_name: str) -> list[dict]:
    """Run one scraper module and dispatch Telegram alerts + summary."""
    scraper_mod = importlib.import_module(module_path)
    deals = scraper_mod.scrape(threshold=DISCOUNT_THRESHOLD)
    for deal in deals:
        send_alert(deal)
    send_summary(display_name, len(deals), DISCOUNT_THRESHOLD)
    return deals


def run_bigbasket():
    return len(_run_platform("scrapers.bigbasket", "BigBasket"))


def run_zepto():
    return len(_run_platform("scrapers.zepto", "Zepto"))


def run_blinkit():
    return len(_run_platform("scrapers.blinkit", "Blinkit"))


def run_instamart():
    return len(_run_platform("scrapers.instamart", "Instamart"))


def run_amazon():
    return len(_run_platform("scrapers.amazon", "Amazon"))


def run_flipkart_minutes():
    return len(_run_platform("scrapers.flipkart_minutes", "Flipkart Minutes"))


def _resolve_db_user_id() -> int | None:
    """Initialize DB schema/indexes and find target user ID for persisting scheduled deals."""
    from backend.database import close_db, init_db
    from backend.scraper_service import resolve_target_user_id

    async def _init_and_resolve() -> int | None:
        try:
            await init_db()
            return await resolve_target_user_id((os.getenv("SCRAPER_USER_EMAIL") or "").strip() or None)
        finally:
            await close_db()

    return asyncio.run(_init_and_resolve())


def _save_deals_sync(user_id: int, platform_key: str, deals: list[dict]) -> None:
    from backend.database import close_db
    from backend.scraper_service import save_scraped_deals

    async def _run() -> None:
        try:
            await save_scraped_deals(user_id, platform_key, deals, scan_type="scheduled")
        finally:
            await close_db()

    asyncio.run(_run())


def _record_error_sync(user_id: int, platform_key: str, exc: Exception) -> None:
    from backend.database import close_db
    from backend.scraper_service import record_scrape_error

    async def _run() -> None:
        try:
            await record_scrape_error(user_id, platform_key, exc, scan_type="scheduled")
        finally:
            await close_db()

    asyncio.run(_run())


def run_all(save_db: bool = False):
    """Runs all scrapers, sends Telegram alerts, and optionally syncs deals to the DB."""
    target_user_id = None
    if save_db:
        try:
            target_user_id = _resolve_db_user_id()
            if target_user_id is None:
                logging.info(
                    "No registered dashboard user in database yet — sending Telegram alerts only "
                    "(deals will sync automatically once you sign up on the dashboard)."
                )
        except Exception as db_init_err:
            logging.error(f"[DB Init] Could not initialize database: {db_init_err}")

    total = 0
    for key, module_path, name in PLATFORMS:
        try:
            deals = _run_platform(module_path, name)
            total += len(deals)
            if save_db and target_user_id is not None:
                _save_deals_sync(target_user_id, key, deals)
        except Exception as e:
            logging.error(f"[{name}] Scraper failed: {e}")
            if save_db and target_user_id is not None:
                try:
                    _record_error_sync(target_user_id, key, e)
                except Exception as db_err:
                    logging.error(f"[{name}] Failed to record error log in DB: {db_err}")
    logging.info(f"Cycle complete. Total deals: {total}")
    return total


def main():
    parser = argparse.ArgumentParser(description="Discount Hunter scheduled scraper runner")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single scrape cycle and exit (for cron / GitHub Actions)",
    )
    parser.add_argument(
        "--save-db",
        action="store_true",
        help="Persist scraped deals, scan history, and errors to DATABASE_URL",
    )
    args = parser.parse_args()

    save_db = args.save_db or (os.getenv("SAVE_TO_DB") or "").strip().lower() in ("1", "true", "yes")

    if args.once:
        run_all(save_db=save_db)
        return

    from core.scheduler import start_scheduler

    start_scheduler(
        jobs=[(lambda: run_all(save_db=save_db), "discount_hunter")],
        interval_minutes=INTERVAL_MINUTES,
    )


if __name__ == "__main__":
    main()