"""Shared scraper execution and deal/history/error persistence helpers."""

import asyncio
import importlib
from typing import Optional

from core.cookie_manager import classify_cookie_error, get_cookie

from .database import get_store
from .routes.deals_routes import classify_deal

SUPPORTED_SCRAPERS = {
    "bigbasket": "scrapers.bigbasket",
    "zepto": "scrapers.zepto",
    "blinkit": "scrapers.blinkit",
    "instamart": "scrapers.instamart",
    "amazon": "scrapers.amazon",
    "flipkart_minutes": "scrapers.flipkart_minutes",
}

PLATFORM_ALIASES = {
    "flipkart-minutes": "flipkart_minutes",
    "flipkart minutes": "flipkart_minutes",
    "flipkart": "flipkart_minutes",
    "amazon_fresh": "amazon",
    "amazon-fresh": "amazon",
    "amazon fresh": "amazon",
}

_VALID_DEAL_FIELDS = {
    "name",
    "platform",
    "mrp",
    "price",
    "discount_pct",
    "url",
    "image_url",
    "category",
}


def normalize_scraper_key(platform: str) -> str:
    """Normalize display/slug platform names to scraper module keys."""
    key = platform.strip().lower()
    return PLATFORM_ALIASES.get(key, key)


def _prepare_deal_rows(
    deals: list[dict],
    user_id: int,
) -> tuple[list[dict], set[str], set[str]]:
    """Filter raw scraper dicts to valid Deal payloads and collect lookup keys."""
    cleaned_list: list[dict] = []
    urls_to_check: set[str] = set()
    names_to_check: set[str] = set()

    for deal_data in deals:
        cleaned_data = {k: v for k, v in deal_data.items() if k in _VALID_DEAL_FIELDS}
        cleaned_data["user_id"] = user_id
        cleaned_data["is_active"] = True
        cleaned_data["category"] = classify_deal(cleaned_data.get("name", ""))
        cleaned_list.append(cleaned_data)
        if cleaned_data.get("url"):
            urls_to_check.add(cleaned_data["url"])
        if cleaned_data.get("name"):
            names_to_check.add(cleaned_data["name"])

    return cleaned_list, urls_to_check, names_to_check


async def _upsert_deals_and_complete_scan(
    user_id: int,
    normalized_platform: str,
    deals: list[dict],
    scan_id: int | None = None,
    scan_type: str = "manual",
) -> int:
    """Batch-upsert deals for a user and mark the corresponding ScanHistory completed."""
    cleaned_list, urls_to_check, names_to_check = _prepare_deal_rows(deals, user_id)
    return await get_store().upsert_deals_and_complete_scan(
        user_id=user_id,
        normalized_platform=normalized_platform,
        cleaned_list=cleaned_list,
        urls_to_check=urls_to_check,
        names_to_check=names_to_check,
        scan_id=scan_id,
        scan_type=scan_type,
    )


async def _record_failed_scan(
    user_id: int,
    normalized_platform: str,
    exc: Exception,
    scan_id: int | None = None,
    scan_type: str = "manual",
) -> None:
    """Record a failed ScanHistory entry and ErrorLog entry."""
    await get_store().record_failed_scan(
        user_id=user_id,
        normalized_platform=normalized_platform,
        error_type=type(exc).__name__,
        error_message=str(exc),
        solution="Verify platform cookies/credentials in .env and network connection",
        scan_id=scan_id,
        scan_type=scan_type,
    )


async def resolve_target_user_id(user_email: str | None = None) -> int | None:
    """Resolve the user ID to attach scheduled deals to, or None if no user exists yet."""
    return await get_store().resolve_target_user_id(user_email=user_email)


async def save_scraped_deals(
    user_id: int,
    platform: str,
    deals: list[dict],
    scan_type: str = "scheduled",
) -> int:
    """Persist pre-scraped deals for a user without re-running the scraper."""
    normalized = normalize_scraper_key(platform)
    return await _upsert_deals_and_complete_scan(
        user_id=user_id,
        normalized_platform=normalized,
        deals=deals,
        scan_id=None,
        scan_type=scan_type,
    )


async def record_scrape_error(
    user_id: int,
    platform: str,
    exc: Exception,
    scan_type: str = "scheduled",
) -> None:
    """Persist a scraper failure from CLI/scheduled runs."""
    normalized = normalize_scraper_key(platform)
    await _record_failed_scan(
        user_id=user_id,
        normalized_platform=normalized,
        exc=exc,
        scan_id=None,
        scan_type=scan_type,
    )


async def run_and_save_platform(
    platform: str,
    scrape_threshold: int,
    current_user,
    max_discount: Optional[int] = None,
    scan_type: str = "manual",
) -> dict:
    """Run a single scraper in a worker thread, upsert deals, and update scan/error logs."""
    normalized = normalize_scraper_key(platform)
    module_path = SUPPORTED_SCRAPERS.get(normalized)
    store = get_store()

    scan_id = await store.create_running_scan(
        user_id=current_user.id,
        platform=normalized,
        scan_type=scan_type,
    )

    if not module_path:
        await store.mark_scan_failed(scan_id=scan_id, error_message="Unknown platform")
        return {
            "platform": platform,
            "error": "Unknown platform",
            "success": False,
            "unknown": True,
        }

    try:
        scraper_mod = importlib.import_module(module_path)
        deals = await asyncio.to_thread(scraper_mod.scrape, threshold=scrape_threshold)
        if max_discount is not None:
            deals = [
                deal_data
                for deal_data in deals
                if float(deal_data.get("discount_pct", 0)) <= max_discount
            ]

        saved_count = await _upsert_deals_and_complete_scan(
            user_id=current_user.id,
            normalized_platform=normalized,
            deals=deals,
            scan_id=scan_id,
            scan_type=scan_type,
        )

        if get_cookie(normalized):
            await store.mark_platform_session_status(
                platform=normalized,
                status="valid",
                error=None,
            )

        return {
            "platform": normalized,
            "deals_found": saved_count,
            "total_scraped": len(deals),
            "success": True,
        }
    except Exception as exc:
        if classify_cookie_error(exc):
            await store.mark_platform_session_status(
                platform=normalized,
                status="expired",
                error=str(exc),
            )
        await _record_failed_scan(
            user_id=current_user.id,
            normalized_platform=normalized,
            exc=exc,
            scan_id=scan_id,
            scan_type=scan_type,
        )
        return {"platform": normalized, "error": str(exc), "success": False}
