# File: bot/telegram_notifier.py
# Location: discount-hunter/bot/telegram_notifier.py
# Purpose: Sends formatted deal alerts to your Telegram chat.
#          Called by every scraper / scheduler when unique discounted products are found.

import asyncio
import concurrent.futures
import html
import logging
import os
from dotenv import load_dotenv
from telegram import Bot
from telegram.error import RetryAfter, TelegramError

from core.deal_tracker import deal_identity_key

load_dotenv()

# Prevent httpx INFO logs from printing Telegram bot token in API request URLs
logging.getLogger("httpx").setLevel(logging.WARNING)

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
PINCODE = os.getenv("PINCODE", "500084")


def _get_credentials() -> tuple[str, str, str]:
    """Resolve Telegram credentials and pincode, preferring current environment values."""
    token = (os.getenv("TELEGRAM_BOT_TOKEN") or BOT_TOKEN or "").strip()
    chat_id = (os.getenv("TELEGRAM_CHAT_ID") or CHAT_ID or "").strip()
    pincode = (os.getenv("PINCODE") or PINCODE or "500084").strip()
    return token, chat_id, pincode


def format_deal_message(product: dict) -> str:
    """
    Takes a product dictionary and returns a nicely formatted Telegram HTML message.
    Escapes dynamic text so characters like '&', '<', '>' do not break HTML parsing.
    """
    name = html.escape(str(product.get("name", "Unknown Product")), quote=False)
    platform = html.escape(str(product.get("platform", "Unknown")), quote=False)
    mrp = float(product.get("mrp", 0) or 0)
    price = float(product.get("price", 0) or 0)
    discount_pct = float(product.get("discount_pct", 0) or 0)
    raw_url = str(product.get("url") or "").strip()
    saved = mrp - price

    message = (
        f"🔥 <b>DEAL ALERT — {platform}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📦 <b>{name}</b>\n\n"
        f"💰 MRP: <s>₹{mrp:.0f}</s>\n"
        f"✅ Now: <b>₹{price:.0f}</b>\n"
        f"📉 Discount: <b>{discount_pct:.1f}% OFF</b>\n"
        f"💵 You save: ₹{saved:.0f}\n"
    )

    if raw_url:
        safe_url = html.escape(raw_url, quote=True)
        message += f"\n🔗 <a href='{safe_url}'>View Product</a>\n"

    message += "━━━━━━━━━━━━━━━━━━━━"
    return message


async def _send_html_message(
    bot: Bot,
    chat_id: str,
    text: str,
    *,
    disable_web_page_preview: bool = False,
) -> bool:
    """Send a Telegram HTML message with one RetryAfter flood-control retry."""
    for attempt in range(2):
        try:
            await bot.send_message(
                chat_id=chat_id,
                text=text,
                parse_mode="HTML",
                disable_web_page_preview=disable_web_page_preview,
            )
            return True
        except RetryAfter as exc:
            if attempt == 0:
                delay = min(float(exc.retry_after) + 0.5, 30.0)
                await asyncio.sleep(delay)
                continue
            print(f"[TELEGRAM ERROR] Rate limited: {exc}")
            return False
        except TelegramError as exc:
            print(f"[TELEGRAM ERROR] {exc}")
            return False
        except Exception as exc:
            print(f"[UNEXPECTED ERROR] {exc}")
            return False
    return False


async def send_alert_async(product: dict) -> bool:
    """Send a single deal alert asynchronously to Telegram."""
    token, chat_id, _ = _get_credentials()
    if not token:
        print("[ERROR] TELEGRAM_BOT_TOKEN not found in .env")
        return False
    if not chat_id:
        print("[ERROR] TELEGRAM_CHAT_ID not found in .env")
        return False

    bot = Bot(token=token)
    message = format_deal_message(product)
    sent = await _send_html_message(bot, chat_id, message, disable_web_page_preview=False)
    if sent:
        print(f"[TELEGRAM] Sent alert for: {product.get('name', '?')}")
    return sent


def _run_coroutine(coro):
    """Executes a coroutine safely whether or not an event loop is already running."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(asyncio.run, coro).result()
    return asyncio.run(coro)


def send_alert(product: dict) -> bool:
    """Synchronous wrapper for send_alert_async."""
    return _run_coroutine(send_alert_async(product))


async def send_summary_async(
    platform: str,
    count: int,
    threshold: int,
    *,
    total_active: int | None = None,
) -> bool:
    """Async function to send summary notification."""
    token, chat_id, pincode = _get_credentials()
    if not token or not chat_id:
        return False

    safe_platform = html.escape(str(platform), quote=False)
    safe_pincode = html.escape(str(pincode), quote=False)
    if total_active is not None and total_active > count:
        detail_line = (
            f"Found <b>{count}</b> new unique deals (out of {total_active} active) "
            f"with ≥{threshold}% discount\n"
        )
    else:
        detail_line = f"Found <b>{count}</b> products with ≥{threshold}% discount\n"

    message = (
        f"📊 <b>{safe_platform} Scan Done</b>\n"
        f"{detail_line}"
        f"Pincode: {safe_pincode}"
    )

    bot = Bot(token=token)
    return await _send_html_message(bot, chat_id, message, disable_web_page_preview=True)


def send_summary(
    platform: str,
    count: int,
    threshold: int,
    *,
    total_active: int | None = None,
) -> None:
    """Sends a summary message after each scraper run."""
    _run_coroutine(send_summary_async(platform, count, threshold, total_active=total_active))


async def send_unique_deals_batch_async(
    platform: str,
    unique_deals: list[dict],
    total_deals: int,
    threshold: int,
) -> tuple[int, set[str]]:
    """
    Send alerts only for unique/new deals and one summary when at least one deal was sent.
    Sends zero messages if unique_deals is empty.
    """
    if not unique_deals:
        return 0, set()

    token, chat_id, pincode = _get_credentials()
    if not token or not chat_id:
        if not token:
            print("[ERROR] TELEGRAM_BOT_TOKEN not found in .env")
        if not chat_id:
            print("[ERROR] TELEGRAM_CHAT_ID not found in .env")
        return 0, {deal_identity_key(deal) for deal in unique_deals}

    bot = Bot(token=token)
    sent_count = 0
    failed_keys: set[str] = set()

    for idx, deal in enumerate(unique_deals):
        message = format_deal_message(deal)
        ok = await _send_html_message(bot, chat_id, message, disable_web_page_preview=False)
        if ok:
            sent_count += 1
            print(f"[TELEGRAM] Sent unique alert for: {deal.get('name', '?')}")
        else:
            failed_keys.add(deal_identity_key(deal))
        if idx < len(unique_deals) - 1:
            await asyncio.sleep(0.1)

    if sent_count > 0:
        safe_platform = html.escape(str(platform), quote=False)
        safe_pincode = html.escape(str(pincode), quote=False)
        extra = f" (out of {total_deals} active)" if total_deals > sent_count else ""
        summary_msg = (
            f"📊 <b>{safe_platform} Scan Done</b>\n"
            f"Sent <b>{sent_count}</b> new unique deal{'s' if sent_count != 1 else ''}{extra} "
            f"with ≥{threshold}% discount\n"
            f"Pincode: {safe_pincode}"
        )
        await _send_html_message(bot, chat_id, summary_msg, disable_web_page_preview=True)

    return sent_count, failed_keys


def send_unique_deals_batch(
    platform: str,
    unique_deals: list[dict],
    total_deals: int,
    threshold: int,
) -> tuple[int, set[str]]:
    """Synchronous wrapper for send_unique_deals_batch_async."""
    return _run_coroutine(
        send_unique_deals_batch_async(platform, unique_deals, total_deals, threshold)
    )
