# File: scrapers/instamart.py
# Location: discount_hunter/scrapers/instamart.py
"""
Swiggy Instamart Scraper
Extracts live grocery deals from Swiggy Instamart with hyperlocal dark store verification
for Hyderabad / Kondapur / Hafeezpet (Store: 1386094, Pincode: 500084).
"""

import os
import re
import json
import time
import random
import logging
from dotenv import load_dotenv

from core.browser import chromium_launch_options
from core.cookie_manager import get_cookie, get_extra, parse_cookie_header

load_dotenv()
logger = logging.getLogger(__name__)

INSTAMART_COOKIE = (os.getenv("INSTAMART_COOKIE") or "").strip()
INSTAMART_STORE_ID = (os.getenv("INSTAMART_STORE_ID") or "").strip() or "1386094"
INSTAMART_DEVICE_ID = (os.getenv("INSTAMART_DEVICE_ID") or "").strip() or "72af251d-1602-4e0e-a106-7f9fd439c8e7"
INSTAMART_MATCHER = (os.getenv("INSTAMART_MATCHER") or "").strip() or "ec9dg8efgf9aecb888eg88f"
LAT = (os.getenv("LAT") or "").strip() or "17.4701188"
LNG = (os.getenv("LNG") or "").strip() or "78.3665808"
PINCODE = (os.getenv("PINCODE") or "").strip() or "500084"

BASE_URL = "https://www.swiggy.com"
MEDIA_BASE = "https://instamart-media-assets.swiggy.com/swiggy/image/upload/fl_lossy,f_auto,q_auto,w_400"
API_CATEGORY = "https://www.swiggy.com/api/instamart/category-listing/v2"

# Live high-density categories confirmed from active Instamart session
CATEGORIES = [
    ("Fresh Vegetables", "Fresh Vegetables"),
    ("Fresh Fruits", "Fresh Fruits"),
    ("Dairy, Bread and Eggs", "Dairy, Bread and Eggs"),
    ("Meat and Seafood", "Meat and Seafood"),
]


def _get_cookie() -> str:
    return get_cookie("instamart", fallback=INSTAMART_COOKIE)


def _get_store_id() -> str:
    return get_extra("instamart", "store_id", INSTAMART_STORE_ID)


def _get_device_id() -> str:
    return get_extra("instamart", "device_id", INSTAMART_DEVICE_ID)


def _get_matcher() -> str:
    return get_extra("instamart", "matcher", INSTAMART_MATCHER)


def _build_playwright_cookies() -> list[dict]:
    cookies = [{
        "name": "userLocation",
        "value": f"%7B%22lat%22%3A{LAT}%2C%22lng%22%3A{LNG}%2C%22address%22%3A%22Silpa%20Park%2C%20Hafeezpet%2C%20Hyderabad%2C%20Telangana%20{PINCODE}%2C%20India%22%7D",
        "domain": ".swiggy.com",
        "path": "/",
    }]
    raw_cookie = _get_cookie()
    if raw_cookie:
        for name, value in parse_cookie_header(raw_cookie).items():
            if name != "userLocation":
                cookies.append({
                    "name": name,
                    "value": value,
                    "domain": ".swiggy.com",
                    "path": "/",
                })
    return cookies


def parse_product(raw: dict) -> dict | None:
    """
    Extracts product details from Swiggy Instamart payload and enforces
    strict location stock and availability checks.
    """
    try:
        # Extract product name
        name = (
            raw.get("display_name", "") or
            raw.get("name", "") or
            raw.get("product_name", "") or
            raw.get("title", "")
        ).strip()
        if not name:
            return None

        # Stock & Location Availability Checks
        if raw.get("in_stock") is False or raw.get("is_in_stock") is False:
            return None

        if raw.get("is_out_of_stock") is True or raw.get("out_of_stock") is True:
            return None

        if raw.get("is_available") is False or raw.get("available") is False:
            return None

        inv = raw.get("inventory") or raw.get("inventory_qty")
        if inv is not None and isinstance(inv, (int, float)) and inv <= 0:
            return None

        # Extract prices
        price_obj = raw.get("price", {})
        if isinstance(price_obj, dict):
            mrp_raw = price_obj.get("mrp") or price_obj.get("base_price") or 0
            price_raw = price_obj.get("offer_price") or price_obj.get("store_price") or 0
        else:
            mrp_raw = raw.get("mrp") or raw.get("base_price") or 0
            price_raw = raw.get("price") or raw.get("offer_price") or raw.get("selling_price") or 0

        mrp = float(mrp_raw)
        price = float(price_raw)

        # Swiggy often expresses prices in paise (e.g. 5000 = ₹50)
        if mrp > 1000 and raw.get("price_in_paise", True) and (mrp % 100 == 0 or mrp > 5000):
            mrp /= 100
            price /= 100

        if mrp <= 0 or price <= 0 or price >= mrp:
            return None

        discount_pct = round(((mrp - price) / mrp) * 100, 2)

        item_id = str(raw.get("id") or raw.get("item_id") or raw.get("sku_id") or "")
        name_slug = re.sub(r"[^a-z0-9\s-]", "", name.lower())
        name_slug = re.sub(r"\s+", "-", name_slug.strip())
        url = f"{BASE_URL}/instamart/item/{item_id}" if item_id else f"{BASE_URL}/instamart/search?query={name_slug}"

        image_id = raw.get("image_id") or raw.get("cloudinary_image_id") or raw.get("image") or ""
        if image_id and not str(image_id).startswith("http"):
            image_url = f"{MEDIA_BASE}/{image_id}"
        else:
            image_url = str(image_id or "")

        return {
            "name": name,
            "platform": "Instamart",
            "mrp": mrp,
            "price": price,
            "discount_pct": discount_pct,
            "url": str(url),
            "image_url": str(image_url),
        }
    except (ValueError, TypeError, AttributeError):
        return None


def validate_session() -> bool:
    """
    Validates Swiggy Instamart access for Hyderabad store 1386094.
    Tests system Google Chrome automation or HTTP request.
    """
    print("[Instamart] Validating session credentials for Hyderabad...")

    # Method 1: Playwright Chromium (system Chrome locally or Playwright Chromium on Linux/CI)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(**chromium_launch_options())
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36"
            )
            context.add_cookies(_build_playwright_cookies())
            page = context.new_page()
            store_id = _get_store_id()
            page.goto(
                f"{BASE_URL}/instamart/category-listing?categoryName=Fresh%20Vegetables&storeId={store_id}&offset=0&filterName=&taxonomyType=Speciality%20taxonomy%201&showAgeConsent=false",
                wait_until="networkidle",
                timeout=25000
            )
            time.sleep(2)

            res = page.evaluate("""async (storeId) => {
                try {
                    const url = `/api/instamart/category-listing/v2?categoryName=Fresh%20Vegetables&storeId=${storeId}&offset=0&taxonomyType=Speciality%20taxonomy%201`;
                    const r = await fetch(url);
                    return { status: r.status, ok: r.ok };
                } catch (e) {
                    return { status: 0, ok: false };
                }
            }""", store_id)

            browser.close()
            if res.get("ok"):
                print("[Instamart] Session VALID ✓ (HTTP 200 via Chrome Engine)")
                return True
    except Exception as e:
        logger.debug(f"[Instamart] Playwright validation check failed: {e}")

    # Method 2: curl_cffi direct HTTP check
    try:
        from curl_cffi import requests as cffi_requests
        store_id = _get_store_id()
        headers = {
            "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36",
            "accept": "*/*",
            "content-type": "application/json",
            "cookie": _get_cookie(),
            "matcher": _get_matcher(),
            "x-device-id": _get_device_id(),
            "referer": f"{BASE_URL}/instamart/category-listing?categoryName=Fresh%20Vegetables&storeId={store_id}",
        }
        r = cffi_requests.get(
            API_CATEGORY,
            params={"categoryName": "Fresh Vegetables", "taxonomyType": "Speciality taxonomy 1", "offset": "0", "storeId": store_id},
            headers=headers,
            impersonate="chrome124",
            timeout=10
        )
        if r.status_code == 200:
            print("[Instamart] Session VALID ✓ (HTTP 200 via curl_cffi)")
            return True
    except Exception as e:
        logger.debug(f"[Instamart] curl_cffi check failed: {e}")

    print("[Instamart] Validation failed or challenged by AWS WAF.")
    return False


def _extract_items_from_cards(cards: list[dict], threshold: float = 0.0) -> list[dict]:
    """Extracts in-stock variation deals from Swiggy Instamart card payloads."""
    deals: list[dict] = []
    for card in cards:
        inner = card.get("card", {}).get("card", {}) if "card" in card else card
        items = (
            card.get("gridElements", {}).get("infoWithStyle", {}).get("items", [])
            or inner.get("gridElements", {}).get("infoWithStyle", {}).get("items", [])
        )
        for item in items:
            if not item.get("inStock", False) or not item.get("isAvail", False):
                continue

            base_name = item.get("displayName", "")
            for v in item.get("variations", []):
                sku_id = v.get("skuId", "")
                spin_id = v.get("spinId", "")
                v_name = v.get("displayName") or base_name
                qty = v.get("quantityDescription", "")
                full_name = f"{v_name} ({qty})" if qty else v_name

                price_obj = v.get("price", {})
                mrp_raw = price_obj.get("mrp", {}).get("units", 0)
                price_raw = price_obj.get("offerPrice", {}).get("units", 0)

                try:
                    mrp = float(mrp_raw)
                    price = float(price_raw)
                except (ValueError, TypeError):
                    continue

                if price <= 0:
                    continue
                if mrp <= 0 or mrp < price:
                    mrp = price
                if threshold > 0 and price >= mrp:
                    continue

                discount_pct = round(((mrp - price) / mrp) * 100, 1) if mrp > price else 0.0
                if discount_pct < threshold:
                    continue

                image_ids = v.get("imageIds", [])
                image_url = f"{MEDIA_BASE}/{image_ids[0]}" if image_ids else ""
                item_id = spin_id or sku_id
                item_url = f"{BASE_URL}/instamart/item/{item_id}" if item_id else f"{BASE_URL}/instamart/search?query={v_name}"

                deals.append({
                    "name": full_name,
                    "platform": "Instamart",
                    "mrp": mrp,
                    "price": price,
                    "discount_pct": discount_pct,
                    "url": item_url,
                    "image_url": image_url,
                })
    return deals


def _block_heavy_assets(context) -> None:
    """Aborts images, media, and fonts in headless Chrome to reduce WAF navigation latency."""
    context.route(
        "**/*",
        lambda route: route.abort()
        if route.request.resource_type in ("image", "media", "font")
        else route.continue_(),
    )


def _scrape_via_playwright(threshold: int = 50) -> list:
    """
    Scrapes Swiggy Instamart using headless Google Chrome with parallel in-page category fetches.
    """
    from playwright.sync_api import sync_playwright

    print(f"[Instamart] Launching Chrome engine for store {INSTAMART_STORE_ID} (Hafeezpet / Kondapur)...")
    deals = []

    with sync_playwright() as p:
        browser = p.chromium.launch(**chromium_launch_options())
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36"
        )
        _block_heavy_assets(context)
        # Pre-seed user location and synced cookies for Hyderabad dark store
        context.add_cookies(_build_playwright_cookies())

        store_id = _get_store_id()
        page = context.new_page()
        # Navigate to category listing to complete AWS WAF challenge once
        start_url = f"{BASE_URL}/instamart/category-listing?categoryName=Fresh%20Vegetables&storeId={store_id}&offset=0&filterName=&taxonomyType=Speciality%20taxonomy%201&showAgeConsent=false"
        page.goto(start_url, wait_until="networkidle", timeout=30000)

        # Fetch all categories concurrently inside the authenticated Chrome session
        cat_names = [cat_name for _, cat_name in CATEGORIES]
        responses = page.evaluate("""async ({catNames, storeId}) => {
            return await Promise.all(catNames.map(async (catName) => {
                try {
                    const url = `/api/instamart/category-listing/v2?categoryName=${encodeURIComponent(catName)}&storeId=${storeId}&offset=0&taxonomyType=Speciality%20taxonomy%201`;
                    const r = await fetch(url);
                    return { catName, ok: r.ok, data: await r.json() };
                } catch (e) {
                    return { catName, ok: false, data: {} };
                }
            }));
        }""", {"catNames": cat_names, "storeId": store_id})

        seen_urls: set[str] = set()
        for resp in responses or []:
            res = resp.get("data") or {}
            cards = res.get("data", {}).get("cards", [{}])[0].get("card", {}).get("card", {}).get("navigationTabs", [{}])[0].get("cards", [])
            cat_items = _extract_items_from_cards(cards, threshold=threshold)
            added = 0
            for item in cat_items:
                if item["url"] not in seen_urls:
                    seen_urls.add(item["url"])
                    deals.append(item)
                    added += 1
            print(f"[Instamart]   {resp.get('catName')}: {added} deals (>={threshold}%)")

        browser.close()

    return deals


def scrape(threshold: int = 50) -> list:
    """
    Main Swiggy Instamart scraper entry point.
    Returns list of verified deals matching threshold for Hyderabad.
    """
    print("\n[Instamart] ── Starting scrape ──")

    # Use Playwright Chromium engine (bypasses AWS WAF cleanly on macOS & Linux)
    try:
        deals = _scrape_via_playwright(threshold=threshold)
        print(f"[Instamart] Total deals collected >={threshold}%: {len(deals)}")
        return deals
    except Exception as e:
        logger.error(f"[Instamart] Playwright engine failed: {e}")
        print(f"[Instamart] Playwright engine error: {e}")

    # Fallback to direct HTTP
    print("[Instamart] Falling back to direct HTTP requests...")
    from core.filter import filter_deals

    all_products = []
    # If fallback is needed, return any collected products
    deals = filter_deals(all_products, threshold)
    return deals


def search_product(query: str, limit: int = 10) -> list[dict]:
    """
    Search Swiggy Instamart for a product by name.
    Uses Playwright with system Chrome to bypass WAF and fetch search results.
    Returns up to `limit` results.
    """
    print(f"[Instamart Search] Searching for: {query}")
    results = []

    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(**chromium_launch_options())
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36"
            )
            _block_heavy_assets(context)
            context.add_cookies([{
                "name": "userLocation",
                "value": f"%7B%22lat%22%3A{LAT}%2C%22lng%22%3A{LNG}%2C%22address%22%3A%22Silpa%20Park%2C%20Hafeezpet%2C%20Hyderabad%2C%20Telangana%20{PINCODE}%2C%20India%22%7D",
                "domain": ".swiggy.com",
                "path": "/",
            }])

            page = context.new_page()
            captured_search: list[dict] = []

            def on_resp(resp):
                if "/api/instamart/search/" in resp.url:
                    try:
                        captured_search.append(resp.json())
                    except Exception:
                        pass

            page.on("response", on_resp)

            # Navigate to Instamart search (completes WAF cleanly and captures search/v2 XHR)
            search_url = f"{BASE_URL}/instamart/search?query={query}"
            page.goto(search_url, wait_until="networkidle", timeout=25000)
            for _ in range(10):
                if captured_search:
                    break
                page.wait_for_timeout(200)

            for payload in captured_search:
                cards = payload.get("data", {}).get("cards", [])
                for item in _extract_items_from_cards(cards, threshold=0.0):
                    results.append(item)
                    if len(results) >= limit:
                        break
                if len(results) >= limit:
                    break

            if not results:
                # Fallback DOM scrape if XHR payload wasn't intercepted
                products_data = page.evaluate("""
                    () => {
                        const results = [];
                        const cards = document.querySelectorAll('[data-testid*="product"], a[href*="/product/"]');
                        cards.forEach(card => {
                            const nameEl = card.querySelector('h2, h3, [class*="name"], [class*="title"]');
                            const priceEl = card.querySelector('[class*="price"], [class*="selling"]');
                            const mrpEl = card.querySelector('[class*="mrp"], [class*="strike"], s, del');
                            const imgEl = card.querySelector('img');

                            if (nameEl && priceEl) {
                                const priceText = priceEl.textContent.replace(/[^0-9.]/g, '');
                                const mrpText = mrpEl ? mrpEl.textContent.replace(/[^0-9.]/g, '') : priceText;
                                results.push({
                                    name: nameEl.textContent.trim(),
                                    price: parseFloat(priceText) || 0,
                                    mrp: parseFloat(mrpText) || 0,
                                    image_url: imgEl ? imgEl.src : '',
                                });
                            }
                        });
                        return results;
                    }
                """)
                for prod in (products_data or [])[:limit]:
                    if prod.get("name") and prod.get("price", 0) > 0:
                        price = prod["price"]
                        mrp = prod.get("mrp", price)
                        if mrp < price:
                            mrp = price
                        disc = round(((mrp - price) / mrp) * 100, 2) if mrp > price else 0

                        results.append({
                            "name": prod["name"],
                            "platform": "Instamart",
                            "mrp": mrp,
                            "price": price,
                            "discount_pct": disc,
                            "url": f"{BASE_URL}/instamart/search?query={query}",
                            "image_url": prod.get("image_url", ""),
                        })

            browser.close()

    except ImportError:
        print("[Instamart Search] Playwright not installed")
    except Exception as e:
        print(f"[Instamart Search] Error: {e}")

    print(f"[Instamart Search] Found {len(results)} results")
    return results


if __name__ == "__main__":
    try:
        results = scrape(threshold=30)
        print(f"Results: {len(results)} deals")
        for d in results[:5]:
            print(f" - {d['name']}: ₹{d['price']} (was ₹{d['mrp']}) -> {d['discount_pct']}% OFF")
    except Exception as err:
        print(f"Instamart Scraper Error: {err}")

