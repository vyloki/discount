# File: scrapers/flipkart_minutes.py
# Location: discount_hunter/scrapers/flipkart_minutes.py
"""
Flipkart Minutes Scraper
Extracts live hyperlocal quick-commerce deals from Flipkart Minutes
(flipkart.com/flipkart-minutes-store & marketplace=HYPERLOCAL)
for the configured pincode & coordinates (default Hyderabad 500084).
"""

import logging
import os
import random
import re
import time
from urllib.parse import quote_plus

from dotenv import load_dotenv

from core.browser import chromium_launch_options
from core.cookie_manager import get_cookie

load_dotenv()
logger = logging.getLogger(__name__)

FLIPKART_COOKIE = os.getenv("FLIPKART_COOKIE", "").strip()
LAT = os.getenv("LAT", "17.4699").strip() or "17.4699"
LNG = os.getenv("LNG", "78.3578").strip() or "78.3578"
PINCODE = os.getenv("PINCODE", "500084").strip() or "500084"

BASE_URL = "https://www.flipkart.com"
MINUTES_URL = f"{BASE_URL}/flipkart-minutes-store"

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# High-density hyperlocal search categories confirmed on Flipkart Minutes
CATEGORIES = [
    ("Fresh Vegetables", "vegetables"),
    ("Fresh Fruits", "fruits"),
    ("Dairy, Bread & Eggs", "milk"),
    ("Atta, Rice & Dal", "atta"),
    ("Cooking Oil & Ghee", "oil"),
    ("Snacks & Chips", "chips"),
    ("Cold Drinks & Juices", "juice"),
    ("Cleaning & Detergent", "detergent"),
    ("Chocolates & Biscuits", "chocolate"),
]


def _parse_cookie_header(cookie_str: str) -> list[dict]:
    """Converts a raw HTTP Cookie header string into Playwright cookie dicts."""
    cookies: list[dict] = []
    for part in cookie_str.split(";"):
        part = part.strip()
        if "=" not in part:
            continue
        name, value = part.split("=", 1)
        name = name.strip()
        if not name:
            continue
        cookies.append({
            "name": name,
            "value": value.strip(),
            "domain": ".flipkart.com",
            "path": "/",
        })
    return cookies


def _resolve_image_url(raw_url: str) -> str:
    """Fills Flipkart's dynamic image template placeholders."""
    if not raw_url:
        return ""
    return (
        raw_url
        .replace("{@width}", "400")
        .replace("{@height}", "400")
        .replace("{@quality}", "80")
    )


def parse_product(raw: dict) -> dict | None:
    """
    Converts a raw Flipkart Minutes product (either PRODUCT_SUMMARY_EXTENDED JSON
    or a flat product dict) into standard Discount Hunter format.
    """
    try:
        # Unwrap nested PRODUCT_SUMMARY_EXTENDED payload if present
        info = raw
        if isinstance(raw.get("productInfo"), dict):
            info = raw["productInfo"].get("value") or raw["productInfo"]
        elif isinstance(raw.get("value"), dict) and "pricing" in raw["value"]:
            info = raw["value"]

        # Name
        titles = info.get("titles")
        if isinstance(titles, dict):
            title = (titles.get("title") or "").strip()
            subtitle = (titles.get("subtitle") or "").strip()
            name = f"{title} ({subtitle})" if title and subtitle else title
        else:
            name = (
                info.get("name")
                or info.get("display_name")
                or info.get("title")
                or ""
            ).strip()

        if not name:
            return None

        # Stock & availability checks
        avail = info.get("availability")
        if isinstance(avail, dict):
            display_state = str(avail.get("displayState", "")).upper()
            intent = str(avail.get("intent", "")).lower()
            msg_intent = str(avail.get("MessageIntent", "")).lower()
            if display_state in ("OUT_OF_STOCK", "UNAVAILABLE", "SOLD_OUT", "NOT_SERVICEABLE"):
                return None
            if intent == "negative" or msg_intent == "negative":
                return None

        buyability = info.get("buyability")
        if isinstance(buyability, dict) and str(buyability.get("intent", "")).lower() == "negative":
            return None

        if info.get("in_stock") is False or info.get("is_available") is False:
            return None
        if info.get("is_out_of_stock") is True or info.get("out_of_stock") is True:
            return None

        inv = info.get("inventory")
        if inv is not None and isinstance(inv, (int, float)) and inv <= 0:
            return None

        # Pricing extraction
        mrp = 0.0
        price = 0.0
        pricing = info.get("pricing")

        if isinstance(pricing, dict):
            final_price = pricing.get("finalPrice")
            if isinstance(final_price, dict):
                price = float(final_price.get("value") or final_price.get("decimalValue") or 0)

            for p_entry in pricing.get("prices", []) or []:
                p_type = str(p_entry.get("priceType", "")).upper()
                val = float(p_entry.get("value") or p_entry.get("decimalValue") or 0)
                if p_type == "MRP" and val > 0:
                    mrp = val
                elif p_type in ("FSP", "SELLING_PRICE") and val > 0 and price <= 0:
                    price = val

            # Fallback if mrp was omitted but discountAmount is given
            if mrp <= 0 and price > 0:
                disc_amt = float(pricing.get("discountAmount") or 0)
                if disc_amt > 0:
                    mrp = price + disc_amt
        else:
            mrp = float(info.get("mrp") or 0)
            price = float(info.get("price") or info.get("selling_price") or 0)

        if mrp <= 0 or price <= 0 or price >= mrp:
            return None

        discount_pct = round(((mrp - price) / mrp) * 100, 2)

        # Product URL
        raw_url = (
            info.get("productUrl")
            or info.get("baseUrl")
            or raw.get("productInfo", {}).get("action", {}).get("url")
            or info.get("url")
            or ""
        )
        if not raw_url:
            item_id = str(info.get("id") or info.get("itemId") or "")
            slug = re.sub(r"[^a-z0-9\s-]", "", name.lower())
            slug = re.sub(r"\s+", "-", slug.strip())
            if item_id:
                raw_url = f"/{slug}/p/{item_id}?marketplace=HYPERLOCAL"
            else:
                raw_url = f"/search?q={quote_plus(name)}&marketplace=HYPERLOCAL"

        url = f"{BASE_URL}{raw_url}" if str(raw_url).startswith("/") else str(raw_url)
        if "marketplace=" not in url and "/p/" in url:
            sep = "&" if "?" in url else "?"
            url = f"{url}{sep}marketplace=HYPERLOCAL"

        # Image URL
        image_url = ""
        media = info.get("media")
        if isinstance(media, dict):
            images = media.get("images") or []
            if images and isinstance(images[0], dict):
                image_url = _resolve_image_url(images[0].get("url", ""))
        if not image_url:
            image_url = _resolve_image_url(str(info.get("image_url") or info.get("image") or ""))

        return {
            "name": name,
            "platform": "Flipkart Minutes",
            "mrp": mrp,
            "price": price,
            "discount_pct": discount_pct,
            "url": url,
            "image_url": image_url,
        }
    except (ValueError, TypeError, AttributeError):
        return None


def _extract_products_from_page_fetch(payload: dict) -> list[dict]:
    """Extracts raw product items from Flipkart's rome.api page/fetch JSON."""
    products: list[dict] = []
    slots = payload.get("RESPONSE", {}).get("slots", []) or []
    for slot in slots:
        widget = slot.get("widget") or {}
        w_data = widget.get("data") or {}
        if isinstance(w_data.get("products"), list):
            products.extend(w_data["products"])
    return products


def _get_cookie() -> str:
    return get_cookie("flipkart_minutes", fallback=FLIPKART_COOKIE)


def _launch_chrome_context(playwright):
    """Launches headless Chromium with Hyderabad geolocation and optional FLIPKART_COOKIE."""
    browser = playwright.chromium.launch(**chromium_launch_options())
    context = browser.new_context(
        user_agent=USER_AGENT,
        viewport={"width": 1280, "height": 800},
        geolocation={"latitude": float(LAT), "longitude": float(LNG)},
        permissions=["geolocation"],
    )
    # Block heavy media/font/image assets so page loads & location checks resolve faster
    context.route(
        "**/*",
        lambda route: route.abort()
        if route.request.resource_type in ("image", "media", "font")
        else route.continue_(),
    )
    cookie = _get_cookie()
    if cookie:
        cookies = _parse_cookie_header(cookie)
        if cookies:
            context.add_cookies(cookies)
    return browser, context


def _raise_if_store_closed(body_text: str, pincode: str) -> None:
    """Raise StoreClosedError if Flipkart Minutes reports the area/store is closed or unserviceable."""
    lower = (body_text or "").lower()
    if any(
        marker in lower
        for marker in (
            "not serviceable",
            "currently unavailable in your area",
            "store is closed",
            "closed for now",
            "opens at",
        )
    ):
        from core.service_hours import StoreClosedError

        logger.warning(f"[Flipkart Minutes] Location {pincode} reported closed/not serviceable.")
        raise StoreClosedError(f"Flipkart Minutes is currently closed/unserviceable for {pincode}.")


def _ensure_hyperlocal_location(page, pincode: str = PINCODE) -> bool:
    """
    Ensures Flipkart Minutes delivery location is bound to the configured pincode.
    If FLIPKART_COOKIE already provides an active serviceable location, skips UI selection.
    """
    page.goto(MINUTES_URL, wait_until="domcontentloaded", timeout=25000)
    # Wait for client hydration so location banner ("Location not set" / "Select delivery location") or store ETA renders
    for idx in range(10):
        body_text = page.inner_text("body")
        lower_text = body_text.lower()
        if (
            "are you a human" in lower_text
            or "recaptcha" in page.url.lower()
            or "location not set" in lower_text
            or page.get_by_text("Select delivery location").count() > 0
        ):
            break
        if idx >= 6 and ("minutes" in lower_text or "deliver" in lower_text):
            break
        page.wait_for_timeout(250)

    body_text = page.inner_text("body")
    if "are you a human" in body_text.lower() or "recaptcha" in page.url.lower():
        raise ValueError("Flipkart bot/CAPTCHA challenge encountered — refresh FLIPKART_COOKIE in .env from Chrome.")

    _raise_if_store_closed(body_text, pincode)

    if "Location not set" not in body_text and page.get_by_text("Select delivery location").count() == 0:
        return True

    select_btn = page.get_by_text("Select delivery location")
    if select_btn.count() == 0:
        return False

    select_btn.first.click()
    page.wait_for_timeout(1200)

    inp = page.locator("input").last
    inp.click()
    inp.type(str(pincode), delay=50)
    page.wait_for_timeout(2200)

    sugg = page.get_by_text(str(pincode))
    if sugg.count() == 0:
        return False
    sugg.first.click()
    page.wait_for_timeout(2000)

    confirm_btn = page.get_by_text("Confirm", exact=False)
    if confirm_btn.count() > 0:
        confirm_btn.first.click()
        page.wait_for_timeout(3000)

    updated_text = page.inner_text("body")
    _raise_if_store_closed(updated_text, pincode)

    return "Location not set" not in updated_text


def _parse_dom_price(text: str) -> float:
    cleaned = re.sub(r"[^\d.]", "", str(text or ""))
    try:
        return float(cleaned) if cleaned else 0.0
    except ValueError:
        return 0.0


def _extract_dom_products(page) -> list[dict]:
    """
    Fallback extractor when Flipkart Minutes renders HYPERLOCAL product tiles
    directly in the DOM without firing a client-side page/fetch XHR.
    """
    raw_cards = page.evaluate("""() => {
        const seen = new Set();
        const out = [];
        for (const a of document.querySelectorAll('a[href*="/p/"][href*="HYPERLOCAL"]')) {
            const href = a.getAttribute('href') || '';
            const pidMatch = href.match(/pid=([A-Z0-9]+)/);
            const pid = pidMatch ? pidMatch[1] : href;
            if (seen.has(pid)) continue;
            let box = a;
            for (let i = 0; i < 6 && box && box.parentElement; i++) {
                const txt = box.innerText || '';
                const imgs = box.querySelectorAll('img');
                if (txt.includes('₹') && imgs.length === 1 && box.querySelectorAll('a[href*="/p/"]').length <= 3) {
                    break;
                }
                box = box.parentElement;
            }
            if (!box) continue;
            seen.add(pid);
            const img = box.querySelector('img');
            const prices = Array.from(box.querySelectorAll('*'))
                .filter(el => el.children.length === 0 && /^₹\\s*[\\d,]+/.test((el.textContent || '').trim()))
                .map(el => ({
                    text: el.textContent.trim(),
                    strike: getComputedStyle(el).textDecorationLine.includes('line-through')
                }));
            out.push({
                pid,
                href,
                img: img ? (img.currentSrc || img.src || '') : '',
                lines: (box.innerText || '').split('\\n').map(s => s.trim()).filter(Boolean),
                prices
            });
        }
        return out;
    }""")

    noise = {"best seller", "off", "add", "ad", "xtrasaver", "super saver", "supersaver", "notify me"}
    items: list[dict] = []
    for card in raw_cards or []:
        lines = card.get("lines") or []
        joined_lower = " ".join(lines).lower()
        if any(oos in joined_lower for oos in ("out of stock", "currently unavailable", "sold out", "notify me")):
            continue

        # Parse MRP and selling price
        mrp = 0.0
        price = 0.0
        for p in card.get("prices") or []:
            val = _parse_dom_price(p.get("text", ""))
            if val <= 0:
                continue
            if p.get("strike"):
                mrp = val
            elif price <= 0:
                price = val

        if price <= 0:
            continue
        if mrp <= 0:
            mrp = price

        # Extract descriptive name (filter out discount %, ₹ prices, and noise badges)
        qty_pattern = re.compile(
            r"^\d+(?:[.\-]\d+)*(?:\s*[xX]\s*\d+(?:\.\d+)?)?\s*(?:g|gm|gms|kg|ml|l|ltr|pcs|pc|pack|packs|units|unit|s)\b\.?$",
            re.I,
        )
        name_parts: list[str] = []
        qty_parts: list[str] = []
        for line in lines:
            low = line.lower().strip()
            if low in noise:
                continue
            if re.fullmatch(r"\d+(?:\.\d+)?%", low) or low.startswith("₹"):
                continue
            if qty_pattern.fullmatch(line.strip()):
                qty_parts.append(line.strip())
            else:
                name_parts.append(line.strip())

        if not name_parts:
            continue
        base_name = max(name_parts, key=len)
        name = f"{base_name} ({qty_parts[0]})" if qty_parts else base_name

        items.append({
            "id": card.get("pid", ""),
            "name": name,
            "mrp": mrp,
            "price": price,
            "url": card.get("href", ""),
            "image_url": card.get("img", ""),
            "in_stock": True,
        })
    return items


def _fetch_hyperlocal_query(page, query: str, captured_payloads: list[dict]) -> list[dict]:
    """Navigates to Flipkart Minutes HYPERLOCAL search and collects raw product payloads."""
    captured_payloads.clear()
    search_url = f"{BASE_URL}/search?q={quote_plus(query)}&marketplace=HYPERLOCAL"
    page.goto(search_url, wait_until="domcontentloaded", timeout=25000)

    # Give client-side page/fetch XHR a short window to respond first (full structured JSON),
    # then fall back to DOM product tiles if the route was SSR-rendered.
    for idx in range(20):
        if any(_extract_products_from_page_fetch(p) for p in captured_payloads):
            break
        if idx >= 8 and page.locator('a[href*="/p/"][href*="HYPERLOCAL"]').count() > 0:
            break
        page.wait_for_timeout(150)

    raw_products: list[dict] = []
    for payload in captured_payloads:
        raw_products.extend(_extract_products_from_page_fetch(payload))

    if not raw_products:
        raw_products = _extract_dom_products(page)

    return raw_products


def validate_session() -> bool:
    """
    Validates Flipkart Minutes access for the configured pincode using Chrome + FLIPKART_COOKIE.
    Returns True if hyperlocal dark-store products load cleanly.
    """
    print(f"[Flipkart Minutes] Validating session for pincode {PINCODE}...")

    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as p:
            browser, context = _launch_chrome_context(p)
            try:
                page = context.new_page()
                page.set_default_timeout(8000)

                captured: list[dict] = []

                def on_resp(resp):
                    if "rome.api.flipkart.com/api/4/page/fetch" in resp.url:
                        try:
                            captured.append(resp.json())
                        except Exception:
                            pass

                page.on("response", on_resp)
                if not _ensure_hyperlocal_location(page, PINCODE):
                    print(f"[Flipkart Minutes] Could not bind location {PINCODE}.")
                    return False

                raw_items = _fetch_hyperlocal_query(page, "tomato", captured)
                if raw_items:
                    print(f"[Flipkart Minutes] Session VALID ✓ | {len(raw_items)} hyperlocal items retrieved for {PINCODE}")
                    return True

                print("[Flipkart Minutes] Location bound, but sample query returned 0 hyperlocal items.")
                return False
            finally:
                browser.close()
    except ValueError as e:
        print(f"[Flipkart Minutes] {e}")
        return False
    except Exception as e:
        print(f"[Flipkart Minutes] Validation error: {e}")
        return False


def scrape(threshold: int = 50) -> list[dict]:
    """
    Main Flipkart Minutes scraper entry point — called by main.py and backend/main.py.
    Returns list of verified deals meeting discount threshold.
    """
    from playwright.sync_api import sync_playwright
    from core.filter import filter_deals

    print(f"\n[Flipkart Minutes] ── Starting scrape (Pincode {PINCODE}) ──")
    all_products: list[dict] = []
    seen_ids: set[str] = set()

    with sync_playwright() as p:
        browser, context = _launch_chrome_context(p)
        try:
            page = context.new_page()
            page.set_default_timeout(8000)

            captured: list[dict] = []

            def on_resp(resp):
                if "rome.api.flipkart.com/api/4/page/fetch" in resp.url:
                    try:
                        captured.append(resp.json())
                    except Exception:
                        pass

            page.on("response", on_resp)

            if not _ensure_hyperlocal_location(page, PINCODE):
                raise ValueError(
                    f"Flipkart Minutes could not set location {PINCODE}. "
                    "Please update FLIPKART_COOKIE in .env from Chrome DevTools."
                )

            for cat_name, query in CATEGORIES:
                print(f"[Flipkart Minutes] Fetching: {cat_name} (q={query})")
                try:
                    raw_items = _fetch_hyperlocal_query(page, query, captured)
                    parsed_count = 0
                    for raw in raw_items:
                        info = raw.get("productInfo", {}).get("value") or raw
                        pid = str(info.get("id") or info.get("itemId") or "")
                        parsed = parse_product(raw)
                        if not parsed:
                            continue
                        dedup_key = pid or parsed["url"] or parsed["name"].lower()
                        if dedup_key not in seen_ids:
                            seen_ids.add(dedup_key)
                            all_products.append(parsed)
                            parsed_count += 1
                    print(f"[Flipkart Minutes]   {len(raw_items)} raw → {parsed_count} unique valid items")
                except Exception as cat_err:
                    logger.warning(f"[Flipkart Minutes] Error fetching {cat_name}: {cat_err}")

                time.sleep(random.uniform(0.15, 0.35))
        finally:
            browser.close()

    print(f"[Flipkart Minutes] Total unique products parsed: {len(all_products)}")
    deals = filter_deals(all_products, threshold)
    print(f"[Flipkart Minutes] Deals (>={threshold}%): {len(deals)}")
    return deals


def search_product(query: str, limit: int = 10) -> list[dict]:
    """
    Search Flipkart Minutes (HYPERLOCAL) for a product by name.
    Returns up to `limit` results including non-discounted items for price comparison.
    """
    from playwright.sync_api import sync_playwright

    print(f"[Flipkart Minutes Search] Searching for: {query}")
    results: list[dict] = []

    try:
        with sync_playwright() as p:
            browser, context = _launch_chrome_context(p)
            try:
                page = context.new_page()
                page.set_default_timeout(8000)

                captured: list[dict] = []

                def on_resp(resp):
                    if "rome.api.flipkart.com/api/4/page/fetch" in resp.url:
                        try:
                            captured.append(resp.json())
                        except Exception:
                            pass

                page.on("response", on_resp)
                if not _ensure_hyperlocal_location(page, PINCODE):
                    return results

                raw_items = _fetch_hyperlocal_query(page, query.strip(), captured)
                seen_ids: set[str] = set()
                for raw in raw_items:
                    info = raw.get("productInfo", {}).get("value") or raw
                    pid = str(info.get("id") or info.get("itemId") or "")
                    parsed = _parse_for_search(raw)
                    if not parsed:
                        continue
                    key = pid or parsed["url"]
                    if key in seen_ids:
                        continue
                    seen_ids.add(key)
                    results.append(parsed)
                    if len(results) >= limit:
                        break
            finally:
                browser.close()
    except Exception as e:
        print(f"[Flipkart Minutes Search] Error: {e}")

    print(f"[Flipkart Minutes Search] Found {len(results)} results")
    return results


def _parse_for_search(raw: dict) -> dict | None:
    """Parses a Flipkart Minutes product for search comparison, allowing 0% discount items."""
    parsed = parse_product(raw)
    if parsed:
        return parsed

    try:
        info = raw.get("productInfo", {}).get("value") or raw
        titles = info.get("titles") or {}
        title = (titles.get("title") or info.get("name") or "").strip()
        subtitle = (titles.get("subtitle") or "").strip()
        name = f"{title} ({subtitle})" if title and subtitle else title
        if not name:
            return None

        avail = info.get("availability") or {}
        if str(avail.get("displayState", "")).upper() in ("OUT_OF_STOCK", "UNAVAILABLE", "SOLD_OUT"):
            return None

        pricing = info.get("pricing") or {}
        price = float((pricing.get("finalPrice") or {}).get("value") or 0)
        mrp = price
        for p_entry in pricing.get("prices", []) or []:
            if str(p_entry.get("priceType", "")).upper() == "MRP":
                val = float(p_entry.get("value") or p_entry.get("decimalValue") or 0)
                if val >= price:
                    mrp = val

        if price <= 0:
            return None

        raw_url = info.get("productUrl") or info.get("baseUrl") or info.get("url") or ""
        url = f"{BASE_URL}{raw_url}" if str(raw_url).startswith("/") else str(raw_url)
        if url and "marketplace=" not in url and "/p/" in url:
            sep = "&" if "?" in url else "?"
            url = f"{url}{sep}marketplace=HYPERLOCAL"

        images = (info.get("media") or {}).get("images") or []
        image_url = _resolve_image_url(images[0].get("url", "")) if images else _resolve_image_url(str(info.get("image_url") or ""))

        return {
            "name": name,
            "platform": "Flipkart Minutes",
            "mrp": mrp,
            "price": price,
            "discount_pct": round(((mrp - price) / mrp) * 100, 2) if mrp > price else 0.0,
            "url": url,
            "image_url": image_url,
        }
    except Exception:
        return None


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "validate":
        ok = validate_session()
        print("\nResult:", "VALID ✓" if ok else "INVALID ✗")
        sys.exit(0)

    deals = scrape(threshold=25)
    print(f"\nFinal Results: {len(deals)} deals found on Flipkart Minutes")
    for d in deals[:5]:
        print(f" - {d['name']}: ₹{d['price']} (MRP ₹{d['mrp']}) -> {d['discount_pct']}% OFF")
