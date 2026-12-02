# File: bot/telegram_notifier.py
# Location: discount-hunter/bot/telegram_notifier.py
# Purpose: Sends formatted deal alerts to your Telegram chat.
#          Called by every scraper when a discounted product is found.

import asyncio
import os
from dotenv import load_dotenv
from telegram import Bot
import concurrent.futures
from telegram.error import TelegramError

# Load environment variables from .env file
# This reads TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID into os.environ
load_dotenv()

# Read values from environment. These are set in .env
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
PINCODE = os.getenv("PINCODE", "500084")


def format_deal_message(product: dict) -> str:
    """
    Takes a product dictionary and returns a nicely formatted Telegram message.

    Expected product dict keys:
        name        (str)  : Product name, e.g. "Amul Butter 500g"
        platform    (str)  : Source app, e.g. "BigBasket"
        mrp         (float): Original price, e.g. 280.0
        price       (float): Discounted price, e.g. 120.0
        discount_pct(float): Discount percentage, e.g. 57.14
        url         (str)  : Product URL (optional, use "" if not available)
        image_url   (str)  : Product image URL (optional)

    Returns:
        A string with Telegram HTML formatting tags.

    Why HTML formatting?
        Telegram bots support HTML tags like <b>, <i>, <code>.
        We use parse_mode="HTML" when sending so these render properly.
    """
    name = product.get("name", "Unknown Product")
    platform = product.get("platform", "Unknown")
    mrp = product.get("mrp", 0)
    price = product.get("price", 0)
    discount_pct = product.get("discount_pct", 0)
    url = product.get("url", "")
    saved = mrp - price

    # Build the message string using f-string
    message = (
        f"🔥 <b>DEAL ALERT — {platform}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📦 <b>{name}</b>\n\n"
        f"💰 MRP: <s>₹{mrp:.0f}</s>\n"
        f"✅ Now: <b>₹{price:.0f}</b>\n"
        f"📉 Discount: <b>{discount_pct:.1f}% OFF</b>\n"
        f"💵 You save: ₹{saved:.0f}\n"
    )

    # Only add URL line if a URL was provided
    if url:
        message += f"\n🔗 <a href='{url}'>View Product</a>\n"

    message += "━━━━━━━━━━━━━━━━━━━━"
    return message


async def send_alert_async(product: dict) -> bool:
    """
    Async function that actually sends the message to Telegram.

    Args:
        product: dict with product details (see format_deal_message)

    Returns:
        True if message sent successfully, False if failed

    Why async?
        python-telegram-bot v20+ is fully async. Using async here
        avoids blocking the main thread while waiting for Telegram's API.
    """
    # Check if token and chat_id are loaded
    if not BOT_TOKEN:
        print("[ERROR] TELEGRAM_BOT_TOKEN not found in .env")
        return False
    if not CHAT_ID:
        print("[ERROR] TELEGRAM_CHAT_ID not found in .env")
        return False

    try:
        # Create a Bot instance using the token
        bot = Bot(token=BOT_TOKEN)

        # Format the message
        message = format_deal_message(product)

        # Send it. parse_mode="HTML" enables <b>, <s>, <a> tags
        await bot.send_message(
            chat_id=CHAT_ID,
            text=message,
            parse_mode="HTML",
            disable_web_page_preview=False  # Shows link preview if URL present
        )

        print(f"[TELEGRAM] Sent alert for: {product.get('name', '?')}")
        return True

    except TelegramError as e:
        # Telegram-specific errors (wrong token, chat not found, etc.)
        print(f"[TELEGRAM ERROR] {e}")
        return False
    except Exception as e:
        # Any other unexpected error
        print(f"[UNEXPECTED ERROR] {e}")
        return False


def _run_coroutine(coro):
    """Executes a coroutine safely whether or not an event loop is already running."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(asyncio.run, coro).result()
    else:
        return asyncio.run(coro)


def send_alert(product: dict) -> bool:
    """
    Synchronous wrapper for send_alert_async.
    Safe to call from sync code and inside async threads.
    """
    return _run_coroutine(send_alert_async(product))


async def send_summary_async(platform: str, count: int, threshold: int) -> bool:
    """Async function to send summary notification."""
    if not BOT_TOKEN or not CHAT_ID:
        return False

    message = (
        f"📊 <b>{platform} Scan Done</b>\n"
        f"Found <b>{count}</b> products with ≥{threshold}% discount\n"
        f"Pincode: {PINCODE}"
    )

    try:
        bot = Bot(token=BOT_TOKEN)
        await bot.send_message(chat_id=CHAT_ID, text=message, parse_mode="HTML")
        return True
    except Exception as e:
        print(f"[TELEGRAM ERROR] {e}")
        return False


def send_summary(platform: str, count: int, threshold: int) -> None:
    """
    Sends a summary message after each scraper run.
    Useful for knowing the bot is alive even when no deals found.
    """
    _run_coroutine(send_summary_async(platform, count, threshold))