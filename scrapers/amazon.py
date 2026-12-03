# File: scrapers/amazon.py
# Location: discount_hunter/scrapers/amazon.py
"""
Amazon India Fresh / Now / Grocery Scraper
Extracts live discounted grocery & everyday essential deals from Amazon India
(amazon.in/fresh -> almBrandId=ctnow / i=nowstore, plus i=grocery).
"""

import asyncio
import logging
import os
import random
import re
import time
from urllib.parse import quote_plus

import httpx
from bs4 import BeautifulSoup
from dotenv import load_dotenv

from core.cookie_manager import get_cookie, get_extra

load_dotenv()
logger = logging.getLogger(__name__)

try:
    from curl_cffi import requests as cffi_requests
    HAS_CURL_CFFI = True
except ImportError:
    HAS_CURL_CFFI = False

BASE_URL = "https://www.amazon.in"
AMAZON_COOKIE = os.getenv("AMAZON_COOKIE", "").strip()
AMAZON_ALM_BRAND_ID = os.getenv("AMAZON_ALM_BRAND_ID", "ctnow").strip() or "ctnow"
PINCODE = os.getenv("PINCODE", "500084").strip() or "500084"

HEADERS = {
    "user-agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "accept-encoding": "gzip, deflate, br",
    "accept-language": "en-IN,en-GB;q=0.9,en-US;q=0.8,en;q=0.7",
    "upgrade-insecure-requests": "1",
    "sec-ch-ua": '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"macOS"',
    "sec-fetch-dest": "document",
    "sec-fetch-mode": "navigate",
    "sec-fetch-site": "same-origin",
}

# Verified Amazon Fresh (nowstore) category browse nodes from storefront HTML
FRESH_CATEGORIES = [
    ("Fresh Fruits & Vegetables", "4859496031"),
    ("Rice, Atta & Grains", "207888665031"),
    ("Oils & Ghee", "4859491031"),
    ("Dairy, Bread & Eggs", "16984555031"),
    ("Snack Foods", "4859498031"),
    ("Meat & Seafood", "4859490031"),
    ("Bath & Shower", "1374276031"),
    ("Laundry & Detergents", "1374561031"),
]

# Amazon Grocery search/discount endpoints (work across Indian pincodes)
GROCERY_QUERIES = [
    ("Grocery 50%+ Deals", f"{BASE_URL}/s?i=grocery&rh=p_n_pct-off-with-tax%3A2665401031&fs=true"),
    ("Grocery 25%+ Deals", f"{BASE_URL}/s?i=grocery&rh=p_n_pct-off-with-tax%3A2665400031&fs=true"),
    ("Staples & Atta", f"{BASE_URL}/s?k=atta+rice+dal&i=grocery"),
    ("Cooking Oil & Ghee", f"{BASE_URL}/s?k=cooking+oil+ghee&i=grocery"),
    ("Snacks & Beverages", f"{BASE_URL}/s?k=snacks+tea+coffee&i=grocery"),
]


def _parse_rupee_price(text: str | float | int | None) -> float:
    """Extracts a float price from strings like '₹1,299.00' or numeric values."""
    if text is None:
        return 0.0
    if isinstance(text, (int, float)):
        return float(text)
    cleaned = re.sub(r"[^\d.]", "", str(text))
    if not cleaned:
        return 0.0
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def _is_captcha_or_blocked(html: str, status_code: int) -> bool:
    """Detects anti-bot CAPTCHA or service block responses."""
    if status_code in (403, 503):
        return True
    lower = html.lower()
    markers = (
        "validatecaptcha",
        "enter the characters you see below",
        "type the characters you see in this image",
        "sorry, we just need to make sure you're not a robot",
    )
    return any(m in lower for m in markers)


def _get_cookie() -> str:
    return get_cookie("amazon", fallback=AMAZON_COOKIE)


def _get_alm_brand_id() -> str:
    return get_extra("amazon", "alm_brand_id", AMAZON_ALM_BRAND_ID)


def create_session(use_cookie: bool = True) -> httpx.Client:
    """Creates an HTTP/2 httpx session configured for amazon.in."""
    headers = dict(HEADERS)
    cookie = _get_cookie()
    if use_cookie and cookie:
        headers["cookie"] = cookie
    return httpx.Client(
        headers=headers,
        timeout=25,
        follow_redirects=True,
        http2=True,
    )


def _fetch_html(client: httpx.Client, url: str) -> str:
    """Fetches HTML using httpx with curl_cffi fallback for TLS matching."""
    resp = client.get(url, timeout=25)
    if not _is_captcha_or_blocked(resp.text, resp.status_code) and resp.status_code == 200:
        return resp.text

    if HAS_CURL_CFFI:
        cffi_headers = dict(client.headers)
        r_cffi = cffi_requests.get(
            url,
            headers=cffi_headers,
            cookies=dict(client.cookies),
            impersonate="chrome124",
            timeout=25,
        )
        if not _is_captcha_or_blocked(r_cffi.text, r_cffi.status_code) and r_cffi.status_code == 200:
            return r_cffi.text
        if _is_captcha_or_blocked(r_cffi.text, r_cffi.status_code):
            raise ValueError(
                "Amazon anti-bot CAPTCHA or block triggered (HTTP "
                f"{r_cffi.status_code}). Please update AMAZON_COOKIE in .env from Chrome."
            )

    if _is_captcha_or_blocked(resp.text, resp.status_code):
        raise ValueError(
            "Amazon anti-bot CAPTCHA or block triggered (HTTP "
            f"{resp.status_code}). Please update AMAZON_COOKIE in .env from Chrome."
        )
    return ""


def _apply_guest_pincode(client: httpx.Client, pincode: str = PINCODE) -> bool:
    """Applies delivery pincode via Amazon's Glow widget for guest sessions."""
    try:
        r0 = client.get(f"{BASE_URL}/alm/storefront?almBrandId={AMAZON_ALM_BRAND_ID}", timeout=20)
        if r0.status_code != 200 or _is_captcha_or_blocked(r0.text, r0.status_code):
            return False

        match = re.search(r'id="glowValidationToken"[^>]*value="([^"]+)"', r0.text)
        if not match:
            return False

        r_loc = client.post(
            f"{BASE_URL}/portal-migration/hz/glow/address-change?actionSource=glow",
            json={
                "locationType": "LOCATION_INPUT",
                "zipCode": str(pincode),
                "storeContext": "generic",
                "deviceType": "web",
                "pageType": "Fresh",
                "actionSource": "glow",
            },
            headers={
                "anti-csrftoken-a2z": match.group(1),
                "x-requested-with": "XMLHttpRequest",
                "content-type": "application/json",
                "referer": f"{BASE_URL}/alm/storefront?almBrandId={AMAZON_ALM_BRAND_ID}",
            },
            timeout=15,
        )
        return r_loc.status_code == 200
    except Exception as e:
        logger.debug(f"[Amazon] Guest pincode setup failed: {e}")
        return False


def validate_session(client: httpx.Client | None = None) -> bool:
    """
    Validates AMAZON_COOKIE against Amazon Fresh / Now storefront.
    Returns True if authenticated Fresh session is active and not CAPTCHA-gated.
    """
    if not _get_cookie():
        print("[Amazon] AMAZON_COOKIE is not set in vault or .env")
        return False

    print("[Amazon] Validating AMAZON_COOKIE against Amazon Fresh...")
    own_client = client is None
    if own_client:
        client = create_session(use_cookie=True)

    try:
        html = _fetch_html(
            client,
            f"{BASE_URL}/alm/storefront?almBrandId={AMAZON_ALM_BRAND_ID}",
        )
        if not html:
            print("[Amazon] Empty response from Fresh storefront.")
            return False

        soup = BeautifulSoup(html, "lxml")
        loc_el = soup.select_one("#glow-ingress-line2")
        location_text = loc_el.get_text(" ", strip=True) if loc_el else "Unknown"
        lower = html.lower()

        if "signin" in lower and "sign in to your account" in lower:
            print("[Amazon] Redirected to Amazon Sign-In — cookie expired.")
            return False

        if "fresh is not available for this location" in lower:
            print(f"[Amazon] Location '{location_text}' shows Fresh unavailable (check saved address in Amazon).")
            return False

        # Verify Fresh search index returns items
        cat_html = _fetch_html(
            client,
            f"{BASE_URL}/s?i=nowstore&rh=n%3A{FRESH_CATEGORIES[0][1]}&fs=true",
        )
        cat_soup = BeautifulSoup(cat_html, "lxml")
        cards = cat_soup.select('[data-component-type="s-search-result"]')
        if cards:
            print(f"[Amazon] Session VALID ✓ | Location: {location_text} | Sample cards: {len(cards)}")
            return True

        print(f"[Amazon] Fresh category returned 0 cards (Location: {location_text}).")
        return False
    except ValueError as e:
        print(f"[Amazon] {e}")
        return False
    except Exception as e:
        print(f"[Amazon] Validation error: {e}")
        return False
    finally:
        if own_client:
            client.close()


def parse_product(raw: dict) -> dict | None:
    """
    Converts a raw Amazon product dictionary into standard Discount Hunter format.
    Supports unit tests and parsed card dicts.
    """
    try:
        name = (raw.get("name") or raw.get("title") or "").strip()
        if not name:
            return None

        # Stock & availability checks
        if raw.get("in_stock") is False or raw.get("is_available") is False:
            return None
        if raw.get("is_out_of_stock") is True or raw.get("out_of_stock") is True:
            return None
        avail_text = str(raw.get("availability", "")).lower()
        if any(flag in avail_text for flag in ("currently unavailable", "out of stock", "sold out")):
            return None

        mrp = _parse_rupee_price(raw.get("mrp"))
        price = _parse_rupee_price(raw.get("price") or raw.get("selling_price"))

        if mrp <= 0 or price <= 0 or price >= mrp:
            return None

        discount_pct = round(((mrp - price) / mrp) * 100, 2)
        asin = str(raw.get("asin") or "").strip()
        url = str(raw.get("url") or "").strip()
        if url.startswith("/"):
            url = f"{BASE_URL}{url}"
        elif not url and asin:
            url = f"{BASE_URL}/dp/{asin}"

        image_url = str(raw.get("image_url") or raw.get("image") or "").strip()

        return {
            "name": name,
            "platform": "Amazon",
            "mrp": mrp,
            "price": price,
            "discount_pct": discount_pct,
            "url": url,
            "image_url": image_url,
        }
    except (ValueError, TypeError, AttributeError):
        return None


def _parse_search_cards(html: str, default_alm: bool = False, include_non_discounted: bool = False) -> list[dict]:
    """Extracts Amazon product cards from search result HTML."""
    soup = BeautifulSoup(html, "lxml")
    cards = soup.select('[data-component-type="s-search-result"]')
    items: list[dict] = []

    for card in cards:
        asin = (card.get("data-asin") or "").strip()
        if not asin:
            continue

        # Skip sponsored ads if clearly marked
        if "AdHolder" in (card.get("class") or []):
            continue

        card_text = card.get_text(" ", strip=True).lower()
        if "currently unavailable" in card_text:
            continue

        h2 = card.select_one("h2")
        name = h2.get_text(" ", strip=True) if h2 else ""
        if not name:
            continue

        # Selling price is .a-price WITHOUT .a-text-price (per-unit prices like ₹4.20/100g use .a-text-price)
        sp_el = card.select_one("span.a-price:not(.a-text-price) span.a-offscreen")
        # MRP is explicitly marked with data-a-strike="true"
        mrp_el = card.select_one('span.a-price[data-a-strike="true"] span.a-offscreen')

        price = _parse_rupee_price(sp_el.get_text(strip=True) if sp_el else None)
        mrp = _parse_rupee_price(mrp_el.get_text(strip=True) if mrp_el else None)

        if price <= 0:
            continue

        if mrp <= price:
            if include_non_discounted:
                mrp = price
            else:
                continue

        link_el = card.select_one('a.a-link-normal[href*="/dp/"]') or card.select_one("h2 a.a-link-normal")
        href = link_el.get("href", "") if link_el else ""
        if href.startswith("/"):
            # Clean tracking params while preserving dp/ASIN and optional almBrandId
            clean_url = f"{BASE_URL}/dp/{asin}"
            if default_alm or "almBrandId=" in href:
                clean_url = f"{BASE_URL}/dp/{asin}?almBrandId={AMAZON_ALM_BRAND_ID}"
        elif href.startswith("http"):
            clean_url = href
        else:
            clean_url = f"{BASE_URL}/dp/{asin}"

        img_el = card.select_one("img.s-image")
        image_url = img_el.get("src", "") if img_el else ""

        if include_non_discounted and mrp == price:
            items.append({
                "name": name,
                "platform": "Amazon",
                "mrp": mrp,
                "price": price,
                "discount_pct": 0.0,
                "url": clean_url,
                "image_url": image_url,
            })
        else:
            parsed = parse_product({
                "name": name,
                "mrp": mrp,
                "price": price,
                "url": clean_url,
                "image_url": image_url,
                "asin": asin,
            })
            if parsed:
                items.append(parsed)

    return items


async def _fetch_html_async(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    url: str,
) -> str:
    """Fetches Amazon HTML concurrently under a semaphore with curl_cffi TLS fallback."""
    async with sem:
        try:
            resp = await client.get(url, timeout=25)
            if not _is_captcha_or_blocked(resp.text, resp.status_code) and resp.status_code == 200:
                return resp.text

            if HAS_CURL_CFFI:
                cffi_headers = dict(client.headers)
                cookies = dict(client.cookies)
                r_cffi = await asyncio.to_thread(
                    cffi_requests.get,
                    url,
                    headers=cffi_headers,
                    cookies=cookies,
                    impersonate="chrome124",
                    timeout=25,
                )
                if not _is_captcha_or_blocked(r_cffi.text, r_cffi.status_code) and r_cffi.status_code == 200:
                    return r_cffi.text
                if _is_captcha_or_blocked(r_cffi.text, r_cffi.status_code):
                    raise ValueError(
                        "Amazon anti-bot CAPTCHA or block triggered (HTTP "
                        f"{r_cffi.status_code}). Please update AMAZON_COOKIE in .env from Chrome."
                    )

            if _is_captcha_or_blocked(resp.text, resp.status_code):
                raise ValueError(
                    "Amazon anti-bot CAPTCHA or block triggered (HTTP "
                    f"{resp.status_code}). Please update AMAZON_COOKIE in .env from Chrome."
                )
            return ""
        finally:
            await asyncio.sleep(random.uniform(0.15, 0.35))


async def _scrape_async(threshold: int) -> list[dict]:
    """Validates Fresh directly on first category page (no duplicate fetch) and scrapes concurrently."""
    from core.filter import filter_deals

    cookie = _get_cookie()
    headers = dict(HEADERS)
    if cookie:
        headers["cookie"] = cookie

    sem = asyncio.Semaphore(3)
    all_products: list[dict] = []
    seen_urls: set[str] = set()

    def _collect(parsed_items: list[dict]) -> int:
        added = 0
        for item in parsed_items:
            dedup_key = item["url"] or item["name"].lower()
            if dedup_key not in seen_urls:
                seen_urls.add(dedup_key)
                all_products.append(item)
                added += 1
        return added

    async with httpx.AsyncClient(headers=headers, timeout=25, follow_redirects=True, http2=True) as client:
        urls_to_fetch: list[tuple[str, str, bool]] = []

        if cookie:
            # Probe first Fresh category directly — avoids redundant storefront + duplicate cat[0] fetch
            first_name, first_node = FRESH_CATEGORIES[0]
            first_url = f"{BASE_URL}/s?i=nowstore&rh=n%3A{first_node}&fs=true"
            try:
                first_html = await _fetch_html_async(client, sem, first_url)
                lower = first_html.lower()
                is_signed_out = "signin" in lower and "sign in to your account" in lower
                is_unavailable = "fresh is not available for this location" in lower
                has_cards = 'data-component-type="s-search-result"' in first_html

                if first_html and not is_signed_out and not is_unavailable and has_cards:
                    parsed_first = _parse_search_cards(first_html, default_alm=True)
                    _collect(parsed_first)
                    for cat_name, node_id in FRESH_CATEGORIES[1:]:
                        urls_to_fetch.append((
                            f"Fresh: {cat_name}",
                            f"{BASE_URL}/s?i=nowstore&rh=n%3A{node_id}&fs=true",
                            True,
                        ))
                else:
                    print(f"[Amazon] Fresh unavailable/signed-out on {first_name} — running Grocery fallback for pincode {PINCODE}")
            except ValueError:
                raise
            except Exception as e:
                logger.warning(f"[Amazon] Error probing Fresh ({first_name}): {e}")
        else:
            print(f"[Amazon] AMAZON_COOKIE not set — applying guest pincode {PINCODE} for Grocery/Fresh fallback")
            await asyncio.to_thread(_apply_guest_pincode_sync, headers, PINCODE)
            for cat_name, node_id in FRESH_CATEGORIES:
                urls_to_fetch.append((
                    f"Fresh: {cat_name}",
                    f"{BASE_URL}/s?i=nowstore&rh=n%3A{node_id}&fs=true",
                    True,
                ))

        for label, g_url in GROCERY_QUERIES:
            if threshold < 50 and "50%+" in label:
                continue
            urls_to_fetch.append((label, g_url, False))

        async def _fetch_and_parse(label: str, url: str, is_alm: bool) -> list[dict]:
            try:
                html = await _fetch_html_async(client, sem, url)
                return _parse_search_cards(html, default_alm=is_alm) if html else []
            except ValueError:
                raise
            except Exception as e:
                logger.warning(f"[Amazon] Error fetching {label}: {e}")
                return []

        batches = await asyncio.gather(*[_fetch_and_parse(l, u, alm) for l, u, alm in urls_to_fetch])
        for (label, _, _), items in zip(urls_to_fetch, batches):
            added = _collect(items)
            print(f"[Amazon] {label}: {len(items)} discounted ({added} unique)")

    print(f"[Amazon] Total unique products parsed: {len(all_products)}")
    deals = filter_deals(all_products, threshold)
    print(f"[Amazon] Deals (>={threshold}%): {len(deals)}")
    return deals


def _apply_guest_pincode_sync(headers: dict, pincode: str = PINCODE) -> bool:
    """Applies guest pincode using a temporary sync client."""
    with httpx.Client(headers=headers, timeout=25, follow_redirects=True, http2=True) as client:
        return _apply_guest_pincode(client, pincode)


def scrape(threshold: int = 50) -> list[dict]:
    """
    Main Amazon scraper entry point — called by main.py and backend/main.py.
    Uses AMAZON_COOKIE when set for Amazon Fresh/Now (nowstore) + Grocery,
    and falls back to pincode-configured Amazon Grocery/Fresh guest mode when empty.
    """
    print("\n[Amazon] ── Starting scrape ──")
    return asyncio.run(_scrape_async(threshold))


async def _search_product_async(query: str, limit: int = 10) -> list[dict]:
    """Runs nowstore and grocery search queries concurrently."""
    cookie = _get_cookie()
    headers = dict(HEADERS)
    if cookie:
        headers["cookie"] = cookie
    else:
        await asyncio.to_thread(_apply_guest_pincode_sync, headers, PINCODE)

    q_enc = quote_plus(query.strip())
    search_urls = [
        (f"{BASE_URL}/s?k={q_enc}&i=nowstore", True),
        (f"{BASE_URL}/s?k={q_enc}&i=grocery", False),
    ]
    sem = asyncio.Semaphore(2)
    results: list[dict] = []
    seen_urls: set[str] = set()

    async with httpx.AsyncClient(headers=headers, timeout=20, follow_redirects=True, http2=True) as client:
        async def _run_one(url: str, is_alm: bool) -> list[dict]:
            try:
                html = await _fetch_html_async(client, sem, url)
                return _parse_search_cards(html, default_alm=is_alm, include_non_discounted=True) if html else []
            except Exception as e:
                logger.debug(f"[Amazon Search] Query failed for {url}: {e}")
                return []

        batches = await asyncio.gather(*[_run_one(u, alm) for u, alm in search_urls])
        for cards in batches:
            for item in cards:
                key = item["url"] or item["name"].lower()
                if key in seen_urls:
                    continue
                seen_urls.add(key)
                results.append(item)
                if len(results) >= limit:
                    return results[:limit]
    return results[:limit]


def search_product(query: str, limit: int = 10) -> list[dict]:
    """
    Search Amazon India (Fresh/Nowstore + Grocery) for a product by name.
    Returns up to `limit` results.
    """
    print(f"[Amazon Search] Searching for: {query}")
    try:
        results = asyncio.run(_search_product_async(query, limit))
    except Exception as e:
        print(f"[Amazon Search] Error: {e}")
        results = []

    print(f"[Amazon Search] Found {len(results)} results")
    return results


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "validate":
        ok = validate_session()
        print("\nResult:", "VALID ✓" if ok else "NEEDS COOKIE / FALLBACK ONLY")
        sys.exit(0)

    deals = scrape(threshold=30)
    print(f"\nFinal Results: {len(deals)} deals found on Amazon")
    for d in deals[:5]:
        print(f" - {d['name']}: ₹{d['price']} (MRP ₹{d['mrp']}) -> {d['discount_pct']}% OFF")
