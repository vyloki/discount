# File: scrapers/zepto.py
# Location: discount-hunter/scrapers/zepto.py
#
# CONFIRMED APPROACH from DevTools (Document 16 & 17):
#
# Zepto embeds product data directly in the Next.js page response.
# We fetch the category page with RSC (React Server Components) headers,
# which returns a streaming text/x-component response containing
# the full initialLayoutData JSON with all products and prices.
#
# URL pattern:
#   https://www.zepto.com/cn/{cn_slug}/{sc_slug}/cid/{cat_id}/scid/{sub_cat_id}
#   Headers: rsc: 1, next-router-state-tree: ..., x-xsrf-token: ...
#
# Product data path in response:
#   initialLayoutData.pageLayout.widgets[0].data.items
#   Each item has: product.name, mrp, discountedSellingPrice, discountPercent
#   Prices are in PAISE (divide by 100 to get rupees)

import asyncio
import httpx
import time
import random
import os
import json
import re
from dotenv import load_dotenv

from core.cookie_manager import get_cookie, get_extra, persist_refreshed_session

load_dotenv()

ZEPTO_COOKIE      = (os.getenv("ZEPTO_COOKIE") or "").strip()
ZEPTO_XSRF_TOKEN  = (os.getenv("ZEPTO_XSRF_TOKEN") or "").strip()
ZEPTO_CSRF_SECRET = (os.getenv("ZEPTO_CSRF_SECRET") or "").strip()
ZEPTO_STORE_ID    = (os.getenv("ZEPTO_STORE_ID") or "").strip() or "77acda94-75cc-4146-952c-813f5bd745dd"
ZEPTO_SESSION_ID  = (os.getenv("ZEPTO_SESSION_ID") or "").strip()

LAT = (os.getenv("LAT") or "").strip() or "17.4699"
LNG = (os.getenv("LNG") or "").strip() or "78.3578"
PINCODE = (os.getenv("PINCODE") or "").strip() or "500084"

BASE_URL = "https://www.zepto.com"

# Category pages — confirmed from Document 16
# Format: (display_name, cn_slug, sc_slug, category_id, subcategory_id)
# cn_slug and sc_slug come from the URL in DevTools
CATEGORIES = [
    (
        "Fruits & Vegetables",
        "fruits-vegetables", "all",
        "64374cfe-d06f-4a01-898e-c07c46462c36",
        "e78a8422-5f20-4e4b-9a9f-22a0e53962e3",
    ),
    (
        "Fresh Vegetables",
        "fruits-vegetables", "fresh-vegetables",
        "64374cfe-d06f-4a01-898e-c07c46462c36",
        "b4827798-fcb6-4520-ba5b-0f2bd9bd7208",
    ),
    (
        "Fresh Fruits",
        "fruits-vegetables", "fresh-fruits",
        "64374cfe-d06f-4a01-898e-c07c46462c36",
        "09e63c15-e5f7-4712-9ff8-513250b79942",
    ),
    (
        "Dairy Bread & Eggs",
        "dairy-bread-eggs", "all",
        "4b938e02-7bde-4479-bc0a-2b54cb6bd5f5",
        "22964a2b-0439-4236-9950-0d71b532b243",
    ),
    (
        "Atta Rice Oil & Dals",
        "atta-rice-oil-dals", "all",
        "2f7190d0-7c40-458b-b450-9a1006db3d95",
        "2b5e863c-9497-46ae-a7e9-85f6ef7380da",
    ),
    (
        "Munchies",
        "munchies", "all",
        "d2c2a144-43cd-43e5-b308-92628fa68596",
        "d648ea7c-18f0-4178-a202-4751811b086b",
    ),
    (
        "Cold Drinks & Juices",
        "cold-drinks-juices", "all",
        "947a72ae-b371-45cb-ad3a-778c05b64399",
        "7dceec53-78f9-4f06-83d7-c8edd9c2f71a",
    ),
    (
        "Cleaning Essentials",
        "cleaning-essentials", "all",
        "1a7e46a8-e627-450f-8960-490b550eeee6",
        "3b8d9db5-1953-4593-b4ce-8593f6fbd67a",
    ),
    (
        "Packaged Food",
        "packaged-food", "all",
        "5736ad99-f589-4d58-a24b-a12222320a37",
        "dbb39a86-256b-4664-81ed-6668418a5436",
    ),
]

CDN_BASE = "https://cdn.zeptonow.com/production"


def _get_cookie() -> str:
    return get_cookie("zepto", fallback=ZEPTO_COOKIE)


def _get_xsrf_token() -> str:
    return get_extra("zepto", "xsrf_token", ZEPTO_XSRF_TOKEN)


def _get_csrf_secret() -> str:
    return get_extra("zepto", "csrf_secret", ZEPTO_CSRF_SECRET)


def _get_session_id() -> str:
    return get_extra("zepto", "session_id", ZEPTO_SESSION_ID)


def build_headers(cn_slug: str, sc_slug: str, cat_id: str, sub_cat_id: str) -> dict:
    """
    Builds headers for Zepto Next.js RSC page requests.
    The key insight: adding 'rsc: 1' makes Next.js return JSON data
    instead of full HTML, and next-router-state-tree tells it which page.
    """
    path = f"/cn/{cn_slug}/{sc_slug}/cid/{cat_id}/scid/{sub_cat_id}"

    # next-router-state-tree encodes the page route hierarchy
    # This is needed for RSC (React Server Components) responses
    router_state = json.dumps([
        "", {
            "children": ["(main)", {
                "children": ["(plp)", {
                    "children": ["cn", {
                        "children": ["desktop", {
                            "children": [[
                                "cn_slug", cn_slug, "d"
                            ], {
                                "children": [[
                                    "sc_slug", sc_slug, "d"
                                ], {
                                    "children": ["cid", {
                                        "children": [[
                                            "cid", cat_id, "d"
                                        ], {
                                            "children": ["scid", {
                                                "children": [[
                                                    "scid", sub_cat_id, "d"
                                                ], {
                                                    "children": ["__PAGE__", {}]
                                                }]
                                            }]
                                        }]
                                    }]
                                }]
                            }]
                        }]
                    }]
                }]
            }]
        }
    ])

    return {
        "user-agent":             "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36",
        "accept":                 "*/*",
        "accept-encoding":        "gzip, deflate, br, zstd",
        "accept-language":        "en-GB,en-US;q=0.9,en;q=0.8",
        "referer":                f"{BASE_URL}/cn/{cn_slug}/{cn_slug}/cid/{cat_id}/scid/{sub_cat_id}",
        "rsc":                    "1",
        "next-router-state-tree": router_state,
        "next-url":               f"/cn/desktop/{cn_slug}/{sc_slug}/cid/{cat_id}/scid/{sub_cat_id}",
        "sec-ch-ua":              '"Google Chrome";v="153", "Not_A Brand";v="8", "Chromium";v="153"',
        "sec-ch-ua-mobile":       "?0",
        "sec-ch-ua-platform":     '"macOS"',
        "sec-fetch-dest":         "empty",
        "sec-fetch-mode":         "cors",
        "sec-fetch-site":         "same-origin",
        "traceparent":            "00-" + "0" * 32 + "-" + "0" * 16 + "-01",
        "priority":               "u=1, i",
        "cookie":                 _get_cookie(),
    }


def create_session() -> httpx.Client:
    """Creates httpx session for Zepto page requests."""
    if not _get_cookie():
        raise ValueError("ZEPTO_COOKIE not set in vault or .env")

    client = httpx.Client(
        timeout=30,
        follow_redirects=True,
        http2=True,
    )
    return client


def auto_refresh_cookie() -> bool:
    """
    Uses Playwright to silently open Zepto, log in using existing cookies,
    and extract fresh cookies including a new accessToken.

    This solves the 1-hour token expiry problem permanently.
    Playwright launches headless Chrome (no visible window), visits Zepto,
    and extracts fresh cookies — all in ~5 seconds.

    Updates the global ZEPTO_COOKIE, ZEPTO_XSRF_TOKEN, ZEPTO_CSRF_SECRET
    and also writes them back to .env so they persist across runs.

    Returns True if refresh succeeded.
    """
    global ZEPTO_COOKIE, ZEPTO_XSRF_TOKEN, ZEPTO_CSRF_SECRET, ZEPTO_SESSION_ID

    print("[Zepto] Auto-refreshing cookies via Playwright...")

    try:
        from playwright.sync_api import sync_playwright
        import re as _re

        # Extract the minimal cookies needed to stay logged in
        # (refreshToken + user_id are long-lived — they don't expire hourly)
        current_cookie = _get_cookie()
        persist_cookies = {}
        for part in current_cookie.split(";"):
            part = part.strip()
            if "=" in part:
                k, v = part.split("=", 1)
                k = k.strip()
                # These cookies persist beyond the 1-hour window
                if k in ["refreshToken", "user_id", "_fbp", "_gcl_au", "_ga",
                         "_ga_52LKG2B3L1", "isAuth", "device_id",
                         "unique_browser_id", "marketplace"]:
                    persist_cookies[k] = v.strip()

        if "refreshToken" not in persist_cookies:
            print("[Zepto] No refreshToken in cookie — cannot auto-refresh")
            print("[Zepto] Please update ZEPTO_COOKIE manually from Chrome")
            return False

        from core.browser import chromium_launch_options

        with sync_playwright() as p:
            browser = p.chromium.launch(**chromium_launch_options())
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/146.0.0.0 Safari/537.36"
                )
            )

            # Inject persistent cookies so Zepto knows we're logged in
            cookies_to_set = []
            for name, value in persist_cookies.items():
                cookies_to_set.append({
                    "name":   name,
                    "value":  value,
                    "domain": ".zepto.com",
                    "path":   "/",
                })
            context.add_cookies(cookies_to_set)

            page = context.new_page()

            # Collect fresh cookies from network requests
            fresh_cookies = {}

            def on_request(request):
                # Capture cookies from any bff-gateway request
                if "bff-gateway.zepto.com" in request.url:
                    cookie_header = request.headers.get("cookie", "")
                    if "accessToken=" in cookie_header:
                        for part in cookie_header.split(";"):
                            part = part.strip()
                            if "=" in part:
                                k, v = part.split("=", 1)
                                fresh_cookies[k.strip()] = v.strip()

            page.on("request", on_request)

            # Visit the homepage — this triggers auth refresh automatically
            print("[Zepto] Opening Zepto homepage (headless)...")
            page.goto("https://www.zepto.com", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(3000)  # Wait for JS auth to complete

            # Also get cookies directly from the browser context
            all_cookies = context.cookies()
            for c in all_cookies:
                if c["domain"] in [".zepto.com", "www.zepto.com", "zepto.com"]:
                    fresh_cookies[c["name"]] = c["value"]

            browser.close()

        if "accessToken" not in fresh_cookies:
            print("[Zepto] Playwright ran but no accessToken found in cookies")
            print("[Zepto] Zepto may require re-login — update manually from Chrome")
            return False

        print(f"[Zepto] Fresh cookies captured: {list(fresh_cookies.keys())}")

        # Build new cookie string
        new_cookie_parts = []
        for k, v in fresh_cookies.items():
            new_cookie_parts.append(f"{k}={v}")
        new_cookie_str = "; ".join(new_cookie_parts)

        # Update globals
        ZEPTO_COOKIE     = new_cookie_str
        ZEPTO_SESSION_ID = fresh_cookies.get("session_id", ZEPTO_SESSION_ID)

        # Extract XSRF and CSRF from cookies
        raw_xsrf = fresh_cookies.get("XSRF-TOKEN", "")
        if raw_xsrf:
            from urllib.parse import unquote
            ZEPTO_XSRF_TOKEN = unquote(raw_xsrf)

        ZEPTO_CSRF_SECRET = fresh_cookies.get("csrfSecret", ZEPTO_CSRF_SECRET)

        # Write fresh values back to vault (MongoDB + cache) and .env so next run uses them
        persist_refreshed_session(
            "zepto",
            new_cookie_str,
            extra={
                "session_id": ZEPTO_SESSION_ID,
                "xsrf_token": ZEPTO_XSRF_TOKEN,
                "csrf_secret": ZEPTO_CSRF_SECRET,
            },
            source="auto_refresh",
            status="valid",
        )

        print("[Zepto] Cookies auto-refreshed and saved ✓")
        return True

    except ImportError:
        print("[Zepto] Playwright not installed. Run: playwright install chromium")
        return False
    except Exception as e:
        print(f"[Zepto] Auto-refresh error: {type(e).__name__}: {e}")
        return False


def _update_env_file(updates: dict) -> None:
    """
    Updates specific keys in the .env file without touching other keys.
    Called after auto-refresh to persist fresh cookies.

    Args:
        updates: dict of {KEY: new_value} to write into .env
    """
    import re as _re

    env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")

    try:
        with open(env_path, "r") as f:
            content = f.read()

        for key, value in updates.items():
            # Replace existing key=value line
            pattern = rf"^{key}=.*$"
            replacement = f"{key}={value}"
            new_content = _re.sub(pattern, replacement, content, flags=_re.MULTILINE)

            if new_content == content:
                # Key not found — append it
                content += f"\n{key}={value}"
            else:
                content = new_content

        with open(env_path, "w") as f:
            f.write(content)

    except Exception as e:
        print(f"[Zepto] Could not update .env: {e}")


def validate_session(client: httpx.Client) -> bool:
    """
    Validates Zepto session by fetching a sample category page.
    If the category page returns products, the session is active and valid.
    """
    global ZEPTO_COOKIE

    print("[Zepto] Validating session via live category request...")

    try:
        sample_cat = CATEGORIES[0]
        raw_list = fetch_category_page(
            client, sample_cat[1], sample_cat[2], sample_cat[3], sample_cat[4]
        )
        if raw_list and len(raw_list) > 0:
            print(f"[Zepto] Session VALID ✓ | Successfully retrieved {len(raw_list)} products")
            return True
        else:
            print("[Zepto] Category request returned 0 products — session may be expired or blocked")
            return False

    except Exception as e:
        print(f"[Zepto] Validation error: {e}")
        return False

def fetch_category_page(
    client:    httpx.Client,
    cn_slug:   str,
    sc_slug:   str,
    cat_id:    str,
    sub_cat_id: str,
) -> list:
    """
    Fetches a Zepto category page using Next.js RSC approach.
    Returns product list extracted from the embedded JSON data.

    The response is a streaming text/x-component format (React Flight).
    We extract the large JSON object containing initialLayoutData,
    which has the complete product list with prices.
    """
    url = f"{BASE_URL}/cn/{cn_slug}/{sc_slug}/cid/{cat_id}/scid/{sub_cat_id}"
    params = {"_rsc": "seha8"}  # RSC request marker from DevTools

    headers = build_headers(cn_slug, sc_slug, cat_id, sub_cat_id)

    try:
        r = client.get(url, params=params, headers=headers, timeout=30)
        ct  = r.headers.get("content-type", "")
        size_kb = len(r.content) // 1024

        print(f"[Zepto]   {cn_slug}/{sc_slug} → HTTP {r.status_code} | {size_kb}kB | {ct[:35]}")

        if r.status_code == 200:
            return parse_rsc_response(r.text, cn_slug, sc_slug)

        elif r.status_code == 401:
            print("[Zepto]   401 — cookie expired")
            return []

        elif r.status_code == 302 or r.status_code == 307:
            print(f"[Zepto]   Redirect to: {r.headers.get('location','?')}")
            return []

        else:
            print(f"[Zepto]   HTTP {r.status_code}")
            return []

    except httpx.TimeoutException:
        print(f"[Zepto]   Timeout for {cn_slug}/{sc_slug}")
        return []
    except Exception as e:
        print(f"[Zepto]   Error: {type(e).__name__}: {e}")
        return []


def parse_rsc_response(text: str, cn_slug: str, sc_slug: str) -> list:
    """
    Parses Zepto's Next.js RSC (React Server Component) response.

    The response format (text/x-component) looks like:
        1:"$Sreact.fragment"
        2:I[24490,[],""]
        ...
        23:["$","div",null,{"className":"gF6HU","children":...,"initialLayoutData":{...}...}]

    We find the large JSON block containing 'initialLayoutData' and
    extract products from:
        initialLayoutData.pageLayout.widgets[].data.items

    Products in 'items' have:
        product.name           → product name
        mrp                    → price in PAISE (₹ = mrp / 100)
        discountedSellingPrice → selling price in PAISE
        discountPercent        → discount % as integer (e.g., 42)
        productVariant.images  → list with 'path' key
        productVariant.id      → for building URL
    """
    # Strategy: find the JSON object containing initialLayoutData
    # It appears as a large value in the RSC stream
    # The key indicator is "initialLayoutData" appearing in the text

    if "initialLayoutData" not in text:
        print(f"[Zepto]   No initialLayoutData found in response")
        # Check if it's a login redirect
        if "login" in text.lower() or "isAuth" in text.lower():
            print(f"[Zepto]   Response suggests auth redirect — cookie may be expired")
        return []

    # Find the JSON containing initialLayoutData
    # It's embedded in a React element object as a prop
    # Pattern: "initialLayoutData":{...complete JSON...}

    # Extract using regex — find initialLayoutData value
    # The value is a large JSON object, so we use bracket matching
    idx = text.find('"initialLayoutData":')
    if idx == -1:
        return []

    # Start after the colon
    start = idx + len('"initialLayoutData":')

    # Find the matching closing brace using bracket counting
    depth = 0
    end = start
    for i in range(start, min(start + 500000, len(text))):
        c = text[i]
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                end = i + 1
                break

    if end <= start:
        print(f"[Zepto]   Could not find end of initialLayoutData JSON")
        return []

    json_str = text[start:end]

    try:
        layout_data = json.loads(json_str)
    except json.JSONDecodeError as e:
        print(f"[Zepto]   JSON parse error: {e}")
        print(f"[Zepto]   First 200 chars: {json_str[:200]}")
        return []

    # Navigate to widgets
    page_layout = layout_data.get("pageLayout", {})
    widgets     = page_layout.get("widgets", [])

    products = []
    for widget in widgets:
        items = widget.get("data", {}).get("items", [])
        if items and isinstance(items[0], dict) and "mrp" in items[0]:
            products.extend(items)

    if products:
        print(f"[Zepto]   Found {len(products)} products in initialLayoutData")
    else:
        print(f"[Zepto]   No products found in widgets")
        print(f"[Zepto]   Widget count: {len(widgets)}")
        if widgets:
            print(f"[Zepto]   First widget type: {widgets[0].get('widgetType','?')}")

    return products


def parse_product(raw: dict) -> dict | None:
    """
    Converts Zepto raw product item to standard format.

    CONFIRMED field structure from Document 17 response:
    {
      "product": {
        "name": "Mango Alphonso (Ratnagiri)"
      },
      "mrp": 22800,                    ← in PAISE → ₹228
      "discountedSellingPrice": 13100, ← in PAISE → ₹131
      "discountPercent": 42,           ← integer, already %
      "productVariant": {
        "id": "7d365393-...",
        "images": [{"path": "cms/product_variant/50c527a6....png"}]
      }
    }
    """
    try:
        # Name is nested under "product"
        name = (
            raw.get("product", {}).get("name", "").strip() or
            raw.get("name", "").strip()
        )
        if not name:
            return None

        # Stock & Location Availability Checks
        # availableQuantity must be > 0 (if 0 or negative, item is out of stock for this location)
        avail_qty = raw.get("availableQuantity")
        if avail_qty is not None and int(avail_qty) <= 0:
            return None

        # Check top-level isActive flag
        if raw.get("isActive") is False:
            return None

        # Check productVariant status
        pv = raw.get("productVariant", {})
        if pv.get("isActive") is False or pv.get("unlisted") is True:
            return None

        # Prices are in PAISE — divide by 100 for rupees
        mrp_paise   = int(raw.get("mrp", 0) or 0)
        price_paise = int(raw.get("discountedSellingPrice", 0) or 0)

        if mrp_paise <= 0 or price_paise <= 0:
            return None

        mrp   = mrp_paise   / 100   # ₹228.0
        price = price_paise / 100   # ₹131.0

        if price >= mrp:
            return None

        # URL from productVariant.id
        # Correct URL format: /pn/{name-slug}/pvid/{variant_id}
        # Example from DevTools: /pn/tomato-local/pvid/14f48c8b-...
        variant_id = raw.get("productVariant", {}).get("id", "")

        # Build name slug from product name
        name_slug  = name.lower()
        name_slug  = re.sub(r"[^a-z0-9\s-]", "", name_slug)   # remove special chars
        name_slug  = re.sub(r"\s+", "-", name_slug.strip())    # spaces to hyphens
        name_slug  = re.sub(r"-+", "-", name_slug)             # collapse multiple hyphens

        url = f"{BASE_URL}/pn/{name_slug}/pvid/{variant_id}" if variant_id else ""
        # Image from productVariant.images[0].path
        images    = raw.get("productVariant", {}).get("images", [])
        image_url = ""
        if images:
            path      = images[0].get("path", "")
            image_url = f"{CDN_BASE}/{path}" if path else ""

        return {
            "name":      name,
            "platform":  "Zepto",
            "mrp":       mrp,
            "price":     price,
            "url":       url,
            "image_url": image_url,
        }

    except (ValueError, TypeError, AttributeError):
        return None


async def _fetch_category_page_async(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    cn_slug: str,
    sc_slug: str,
    cat_id: str,
    sub_cat_id: str,
) -> tuple[int, list]:
    """Fetches a Zepto category page concurrently under a semaphore."""
    url = f"{BASE_URL}/cn/{cn_slug}/{sc_slug}/cid/{cat_id}/scid/{sub_cat_id}"
    headers = build_headers(cn_slug, sc_slug, cat_id, sub_cat_id)
    async with sem:
        try:
            r = await client.get(url, params={"_rsc": "seha8"}, headers=headers, timeout=30)
            size_kb = len(r.content) // 1024
            print(f"[Zepto]   {cn_slug}/{sc_slug} → HTTP {r.status_code} | {size_kb}kB")
            if r.status_code == 200:
                return r.status_code, parse_rsc_response(r.text, cn_slug, sc_slug)
            return r.status_code, []
        except Exception as e:
            print(f"[Zepto]   Error ({cn_slug}/{sc_slug}): {type(e).__name__}: {e}")
            return 0, []
        finally:
            await asyncio.sleep(random.uniform(0.3, 0.6))


async def _scrape_async(threshold: int) -> list:
    """Validates on first category page ONCE (reusing data) and scrapes remaining categories concurrently."""
    from core.filter import filter_deals

    sem = asyncio.Semaphore(3)
    all_products: list[dict] = []

    async with httpx.AsyncClient(timeout=30, follow_redirects=True, http2=True) as client:
        _, cn0, sc0, cid0, scid0 = CATEGORIES[0]
        status, first_raw = await _fetch_category_page_async(client, sem, cn0, sc0, cid0, scid0)
        if status != 200 or not first_raw:
            raise ValueError(
                "Zepto session is invalid or rate limited (HTTP 429). "
                "Please update ZEPTO_COOKIE in .env with fresh cookie from Chrome."
            )

        for raw in first_raw:
            p = parse_product(raw)
            if p:
                all_products.append(p)

        batches = await asyncio.gather(
            *[
                _fetch_category_page_async(client, sem, cn_slug, sc_slug, cat_id, sub_cat_id)
                for _, cn_slug, sc_slug, cat_id, sub_cat_id in CATEGORIES[1:]
            ]
        )
        for (_, raw_list) in batches:
            for raw in raw_list:
                p = parse_product(raw)
                if p:
                    all_products.append(p)

    print(f"\n[Zepto] Total products: {len(all_products)}")
    deals = filter_deals(all_products, threshold)
    print(f"[Zepto] Deals (>={threshold}%): {len(deals)}")
    return deals


def scrape(threshold: int = 50) -> list:
    """Main Zepto scraper — called by main.py and backend/main.py."""
    print(f"\n[Zepto] ── Starting scrape ──")

    if not _get_cookie():
        print("[Zepto] ERROR: ZEPTO_COOKIE not set in vault or .env")
        return []

    return asyncio.run(_scrape_async(threshold))


def search_product(query: str, limit: int = 10) -> list[dict]:
    """
    Search Zepto for a product by name.
    Uses Zepto's search page to find matching products.
    Returns up to `limit` results.
    """
    print(f"[Zepto Search] Searching for: {query}")
    results = []

    cookie = _get_cookie()
    if not cookie:
        print("[Zepto Search] ZEPTO_COOKIE not set")
        return results

    try:
        with create_session() as client:
            # Zepto search URL pattern
            search_url = f"{BASE_URL}/search"
            params = {"query": query}

            headers = {
                "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36",
                "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "accept-language": "en-GB,en-US;q=0.9,en;q=0.8",
                "cookie": cookie,
                "rsc": "1",
            }

            r = client.get(search_url, params=params, headers=headers, timeout=25)

            if r.status_code == 200:
                # Try to parse RSC response for products
                raw_list = parse_rsc_response(r.text, "search", query)

                for raw in raw_list[:limit]:
                    p = parse_product(raw)
                    if p and p.get("price", 0) > 0:
                        results.append(p)
            else:
                print(f"[Zepto Search] HTTP {r.status_code}")

    except Exception as e:
        print(f"[Zepto Search] Error: {e}")

    print(f"[Zepto Search] Found {len(results)} results")
    return results


if __name__ == "__main__":
    import sys
    from bot.telegram_notifier import send_alert, send_summary

    if len(sys.argv) > 1 and sys.argv[1] == "validate":
        try:
            with create_session() as client:
                ok = validate_session(client)
            print("\nResult:", "VALID ✓" if ok else "INVALID ✗ — refresh cookie from Chrome")
        except ValueError as e:
            print(f"Error: {e}")
        sys.exit(0)

    deals = scrape(threshold=50)

    if not deals:
        print("\nNo deals found.")
        print("If you see 401, refresh ZEPTO_COOKIE in .env")
        print("Run: python -m scrapers.zepto validate")
        send_summary("Zepto", 0, 50)
    else:
        print(f"\nTop deals:")
        for deal in deals[:5]:
            print(f"  {deal['name']} — {deal['discount_pct']}% off  ₹{deal['price']} vs ₹{deal['mrp']}")
            send_alert(deal)
        send_summary("Zepto", len(deals), 50)