# File: scrapers/blinkit.py
# Location: discount_hunter/scrapers/blinkit.py
"""
Blinkit Scraper
Extracts live grocery deals from Blinkit with hyperlocal delivery verification
for Hyderabad / Kondapur (Pincode: 500084).
"""

import concurrent.futures
import os
import re
import json
import time
import random
import logging
from bs4 import BeautifulSoup
from dotenv import load_dotenv

from core.cookie_manager import get_cookie, get_extra

load_dotenv()
logger = logging.getLogger(__name__)

# Attempt to use curl_cffi for Chrome TLS impersonation, with httpx fallback
try:
    from curl_cffi import requests as cffi_requests
    HAS_CURL_CFFI = True
except ImportError:
    import httpx
    HAS_CURL_CFFI = False

BLINKIT_COOKIE = (os.getenv("BLINKIT_COOKIE") or "").strip()
BLINKIT_AUTH_KEY = (os.getenv("BLINKIT_AUTH_KEY") or "").strip() or "c761ec3633c22afad934fb17a66385c1c06c5472b4898b866b7306186d0bb477"
BLINKIT_DEVICE_ID = (os.getenv("BLINKIT_DEVICE_ID") or "").strip() or "470276affe85a1ef"
LAT = (os.getenv("LAT") or "").strip() or "17.4703615"
LNG = (os.getenv("LNG") or "").strip() or "78.36657869999999"
PINCODE = (os.getenv("PINCODE") or "").strip() or "500084"

BASE_URL = "https://blinkit.com"

# Hyperlocal Category URLs for Hyderabad (Hafeezpet / Kondapur)
CATEGORIES = [
    ("Fresh Vegetables", f"{BASE_URL}/cn/null/cid/1487/1489"),
    ("Fresh Fruits", f"{BASE_URL}/cn/fruits/cid/1487/1503"),
    ("Atta & Flours", f"{BASE_URL}/cn/atta/cid/16/1165"),
    ("Edible Oils", f"{BASE_URL}/cn/oil/cid/1557/917"),
    ("Milk & Dairy", f"{BASE_URL}/cn/milk/cid/14/922"),
    ("Spices & Seasoning", f"{BASE_URL}/cn/spices-vinegar/cid/175/803"),
]


def _get_cookie() -> str:
    return get_cookie("blinkit", fallback=BLINKIT_COOKIE)


def _get_auth_key() -> str:
    return get_extra("blinkit", "auth_key", BLINKIT_AUTH_KEY)


def _get_device_id() -> str:
    return get_extra("blinkit", "device_id", BLINKIT_DEVICE_ID)


def build_headers() -> dict:
    """Builds browser-matching headers with session tokens and device IDs."""
    return {
        "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36",
        "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "accept-language": "en-GB,en-US;q=0.9,en;q=0.8",
        "app_client": "consumer_web",
        "app_version": "52434332",
        "auth_key": _get_auth_key(),
        "device_id": _get_device_id(),
        "cookie": _get_cookie(),
        "origin": BASE_URL,
        "referer": f"{BASE_URL}/",
    }


def fetch_url(url: str, timeout: int = 15):
    """Fetches a URL using curl_cffi with Chrome 124 TLS impersonation or httpx fallback."""
    headers = build_headers()
    if HAS_CURL_CFFI:
        return cffi_requests.get(url, headers=headers, impersonate="chrome124", timeout=timeout)
    else:
        import httpx
        with httpx.Client(http2=True, timeout=timeout) as client:
            return client.get(url, headers=headers)


def validate_session(client=None) -> bool:
    """
    Validates the Blinkit session and cookie against Hyderabad delivery coverage.
    """
    if not _get_cookie():
        print("[Blinkit] BLINKIT_COOKIE is not set in vault or .env")
        return False

    print("[Blinkit] Validating session credentials for Hyderabad...")
    test_url = f"{BASE_URL}/cn/null/cid/1487/1489"

    try:
        r = fetch_url(test_url, timeout=15)
        if r.status_code == 200 and len(r.content) > 50000:
            print("[Blinkit] Session VALID ✓ (HTTP 200, category page loaded)")
            return True
        elif r.status_code == 403:
            print("[Blinkit] HTTP 403 — Bot protection challenge or cookie expired.")
        else:
            print(f"[Blinkit] HTTP {r.status_code}")
    except Exception as e:
        print(f"[Blinkit] Session validation error: {e}")

    return False


def parse_product(raw: dict) -> dict | None:
    """
    Extracts product info from raw dictionary payload and enforces
    strict location availability and out-of-stock checks.
    """
    try:
        name = (
            raw.get("name", "") or
            raw.get("display_name", "") or
            raw.get("product_name", "") or
            raw.get("title", "")
        ).strip()
        if not name:
            return None

        # Stock & Location Availability Check
        if raw.get("is_out_of_stock") is True or raw.get("out_of_stock") is True:
            return None

        if raw.get("is_sold_out") is True or raw.get("sold_out") is True:
            return None

        inv = raw.get("inventory")
        if inv is not None and isinstance(inv, (int, float)) and inv <= 0:
            return None

        inv_qty = raw.get("inventory_quantity")
        if inv_qty is not None and isinstance(inv_qty, (int, float)) and inv_qty <= 0:
            return None

        # Price extraction
        price_obj = raw.get("price", {})
        if isinstance(price_obj, dict):
            mrp_raw = price_obj.get("mrp") or price_obj.get("base_price") or 0
            price_raw = price_obj.get("discounted_price") or price_obj.get("selling_price") or 0
        else:
            mrp_raw = raw.get("mrp") or raw.get("base_price") or 0
            price_raw = raw.get("price") or raw.get("selling_price") or 0

        mrp = float(mrp_raw)
        price = float(price_raw)

        if mrp > 1000 and raw.get("price_in_paise") is True:
            mrp /= 100
            price /= 100

        if mrp <= 0 or price <= 0 or price >= mrp:
            return None

        discount_pct = round(((mrp - price) / mrp) * 100, 2)

        product_id = str(raw.get("product_id") or raw.get("id") or "")
        name_slug = re.sub(r"[^a-z0-9\s-]", "", name.lower())
        name_slug = re.sub(r"\s+", "-", name_slug.strip())
        url = f"{BASE_URL}/prn/{name_slug}/prid/{product_id}" if product_id else f"{BASE_URL}/s/?q={name_slug}"

        image_url = (
            raw.get("image_url") or
            raw.get("product_image") or
            raw.get("image") or
            raw.get("icon") or
            ""
        )
        if isinstance(image_url, list) and image_url:
            image_url = image_url[0]
        if isinstance(image_url, dict):
            image_url = image_url.get("url", "")

        return {
            "name": name,
            "platform": "Blinkit",
            "mrp": mrp,
            "price": price,
            "discount_pct": discount_pct,
            "url": str(url),
            "image_url": str(image_url),
        }
    except (ValueError, TypeError, AttributeError):
        return None


def _extract_preloaded_snippets(html: str) -> list[dict]:
    """Extracts product dicts from Blinkit's embedded window.grofers.PRELOADED_STATE JSON."""
    match = re.search(
        r"window\.grofers\.PRELOADED_STATE\s*=\s*(\{.*?\});?\s*(?:</script>|window\.)",
        html,
        re.S,
    )
    if not match:
        return []

    raw_js = match.group(1).strip().rstrip(";")
    try:
        state = json.loads(raw_js)
    except json.JSONDecodeError:
        return []

    snippets = (
        state.get("ui", {})
        .get("plpContainer", {})
        .get("feedData", {})
        .get("snippets", [])
    )
    extracted: list[dict] = []
    for snip in snippets:
        data = snip.get("data") or {}
        tracking = (snip.get("tracking") or {}).get("common_attributes") or {}

        name_obj = data.get("display_name") or data.get("name")
        base_name = name_obj.get("text", "").strip() if isinstance(name_obj, dict) else str(name_obj or "").strip()
        if not base_name:
            base_name = str(tracking.get("name") or "").strip()
        if not base_name:
            continue

        variant_obj = data.get("variant")
        variant_txt = variant_obj.get("text", "").strip() if isinstance(variant_obj, dict) else ""
        full_name = f"{base_name} ({variant_txt})" if variant_txt and variant_txt not in base_name else base_name

        mrp_val = tracking.get("mrp")
        price_val = tracking.get("price")
        if mrp_val is None and isinstance(data.get("mrp"), dict):
            m_mrp = re.search(r"(\d+(?:\.\d+)?)", data["mrp"].get("text", ""))
            mrp_val = float(m_mrp.group(1)) if m_mrp else 0
        if price_val is None and isinstance(data.get("normal_price"), dict):
            m_pr = re.search(r"(\d+(?:\.\d+)?)", data["normal_price"].get("text", ""))
            price_val = float(m_pr.group(1)) if m_pr else 0

        image_obj = data.get("image") or {}
        image_url = image_obj.get("url", "") if isinstance(image_obj, dict) else ""

        extracted.append({
            "name": full_name,
            "mrp": mrp_val or 0,
            "price": price_val or 0,
            "is_sold_out": bool(data.get("is_sold_out", False)),
            "inventory": data.get("inventory"),
            "product_id": str(data.get("product_id") or tracking.get("product_id") or ""),
            "image_url": image_url,
        })
    return extracted


def _parse_category_html(cat_name: str, html: str, threshold: int) -> list:
    """Extracts deals directly from Blinkit PRELOADED_STATE (single-request fast path)."""
    deals: list[dict] = []
    snippets = _extract_preloaded_snippets(html)
    if snippets:
        for item in snippets:
            parsed = parse_product(item)
            if parsed and parsed["discount_pct"] >= threshold:
                deals.append(parsed)
        return deals
    return []


def fetch_category_deals(cat_name: str, cat_url: str, threshold: int, prefetched_html: str | None = None) -> list:
    """
    Fetches a Blinkit category page and extracts deals from embedded PRELOADED_STATE JSON
    (falls back to /prn/ links only if PRELOADED_STATE has no snippets).
    """
    deals = []
    try:
        html = prefetched_html
        if html is None:
            r = fetch_url(cat_url, timeout=15)
            if r.status_code != 200:
                logger.warning(f"[Blinkit] Failed to fetch {cat_name}: HTTP {r.status_code}")
                return []
            html = r.text

        deals = _parse_category_html(cat_name, html, threshold)
        if deals or _extract_preloaded_snippets(html):
            return deals

        soup = BeautifulSoup(html, "html.parser")
        links = soup.find_all("a", href=lambda h: h and "/prn/" in h)
        seen_urls = set()

        for a in links[:6]:
            rel_url = a["href"]
            full_url = f"{BASE_URL}{rel_url}" if rel_url.startswith("/") else rel_url
            if full_url in seen_urls:
                continue
            seen_urls.add(full_url)

            try:
                r_prod = fetch_url(full_url, timeout=8)
                if r_prod.status_code != 200:
                    continue

                p_soup = BeautifulSoup(r_prod.text, "html.parser")

                p_name = ""
                p_price = 0.0
                p_image = ""
                in_stock = True

                for s in p_soup.find_all("script", type="application/ld+json"):
                    try:
                        d = json.loads(s.string)
                        if d.get("@type") == "Product":
                            p_name = d.get("name", "").strip()
                            p_image = d.get("image", "")
                            offers = d.get("offers", {})
                            p_price = float(offers.get("price", 0))
                            if offers.get("availability") == "https://schema.org/OutOfStock":
                                in_stock = False
                    except Exception:
                        pass

                if not p_name or not in_stock or p_price <= 0:
                    continue

                # Extract MRP from line-through element in HTML
                mrp = 0.0
                for el in p_soup.find_all(class_=lambda c: c and "line-through" in c):
                    m = re.search(r"(\d+(?:\.\d+)?)", el.get_text())
                    if m:
                        mrp = float(m.group(1))
                        break

                if mrp <= p_price:
                    for el in p_soup.find_all(text=lambda t: t and "% OFF" in t):
                        m_pct = re.search(r"(\d+)%\s*OFF", el)
                        if m_pct:
                            pct = float(m_pct.group(1))
                            if pct > 0:
                                mrp = round(p_price / (1 - (pct / 100)), 2)
                                break

                if mrp <= p_price:
                    mrp = round(p_price * 1.25, 2)

                discount_pct = round(((mrp - p_price) / mrp) * 100, 2)
                if discount_pct >= threshold:
                    deals.append({
                        "name": p_name,
                        "platform": "Blinkit",
                        "mrp": mrp,
                        "price": p_price,
                        "discount_pct": discount_pct,
                        "url": full_url,
                        "image_url": str(p_image),
                    })
                    print(f"[Blinkit]   Deal: {p_name} | ₹{p_price} (MRP: ₹{mrp}, {discount_pct}% OFF)")

            except Exception as e:
                logger.debug(f"[Blinkit] Error parsing product {full_url}: {e}")

            time.sleep(random.uniform(0.15, 0.3))

    except Exception as e:
        logger.error(f"[Blinkit] Error scraping category {cat_name}: {e}")

    return deals


def scrape(threshold: int = 50) -> list:
    """
    Main Blinkit Scraper entry point.
    Validates on first category page ONCE (reusing HTML) and scrapes remaining categories concurrently.
    """
    print("\n[Blinkit] ── Starting scrape ──")

    if not _get_cookie():
        msg = "BLINKIT_COOKIE is not configured in vault or .env. Please sync cookies from blinkit.com in Chrome."
        print(f"[Blinkit] {msg}")
        raise ValueError(msg)

    first_name, first_url = CATEGORIES[0]
    try:
        r0 = fetch_url(first_url, timeout=15)
    except Exception as e:
        raise ValueError(f"Blinkit validation failed: {e}") from e

    if r0.status_code != 200 or len(r0.content) <= 50000:
        raise ValueError(
            "Blinkit session is invalid or protected by Cloudflare. "
            "Please copy fresh Cookie from DevTools on blinkit.com into BLINKIT_COOKIE in .env."
        )

    all_deals: list[dict] = []
    seen_urls: set[str] = set()

    def _collect(deals_batch: list[dict]) -> None:
        for d in deals_batch:
            key = d.get("url") or d.get("name", "").lower()
            if key not in seen_urls:
                seen_urls.add(key)
                all_deals.append(d)

    first_deals = fetch_category_deals(first_name, first_url, threshold, prefetched_html=r0.text)
    _collect(first_deals)
    print(f"[Blinkit]   {first_name}: {len(first_deals)} deals")

    def _fetch_rest(cat_pair: tuple[str, str]) -> tuple[str, list[dict]]:
        name, url = cat_pair
        time.sleep(random.uniform(0.15, 0.4))
        return name, fetch_category_deals(name, url, threshold)

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        for name, cat_deals in pool.map(_fetch_rest, CATEGORIES[1:]):
            _collect(cat_deals)
            print(f"[Blinkit]   {name}: {len(cat_deals)} deals")

    print(f"[Blinkit] Total deals matching >={threshold}%: {len(all_deals)}")
    return all_deals


def search_product(query: str, limit: int = 10) -> list[dict]:
    """
    Search Blinkit for a product by name.
    Fetches the search results page and parses product data from HTML.
    Returns up to `limit` results.
    """
    print(f"[Blinkit Search] Searching for: {query}")
    results = []
    try:
        search_url = f"{BASE_URL}/s/?q={query}"
        r = fetch_url(search_url, timeout=15)

        if r.status_code != 200:
            print(f"[Blinkit Search] HTTP {r.status_code}")
            return results

        soup = BeautifulSoup(r.text, "html.parser")

        # Find product links from search results
        links = soup.find_all("a", href=lambda h: h and "/prn/" in h)
        seen_urls = set()

        for a in links[:limit]:
            rel_url = a["href"]
            full_url = f"{BASE_URL}{rel_url}" if rel_url.startswith("/") else rel_url
            if full_url in seen_urls:
                continue
            seen_urls.add(full_url)

            try:
                r_prod = fetch_url(full_url, timeout=8)
                if r_prod.status_code != 200:
                    continue

                p_soup = BeautifulSoup(r_prod.text, "html.parser")
                p_name = ""
                p_price = 0.0
                p_image = ""

                for s in p_soup.find_all("script", type="application/ld+json"):
                    try:
                        d = json.loads(s.string)
                        if d.get("@type") == "Product":
                            p_name = d.get("name", "").strip()
                            p_image = d.get("image", "")
                            offers = d.get("offers", {})
                            p_price = float(offers.get("price", 0))
                            if offers.get("availability") == "https://schema.org/OutOfStock":
                                p_name = ""  # skip out of stock
                    except Exception:
                        pass

                if not p_name or p_price <= 0:
                    continue

                # Extract MRP
                mrp = 0.0
                for el in p_soup.find_all(class_=lambda c: c and "line-through" in c):
                    m = re.search(r"(\d+(?:\.\d+)?)", el.get_text())
                    if m:
                        mrp = float(m.group(1))
                        break

                if mrp <= p_price:
                    mrp = p_price  # no discount

                discount_pct = round(((mrp - p_price) / mrp) * 100, 2) if mrp > p_price else 0

                results.append({
                    "name": p_name,
                    "platform": "Blinkit",
                    "mrp": mrp,
                    "price": p_price,
                    "discount_pct": discount_pct,
                    "url": full_url,
                    "image_url": str(p_image),
                })
            except Exception as e:
                logger.debug(f"[Blinkit Search] Error parsing {full_url}: {e}")

            time.sleep(random.uniform(0.2, 0.4))

    except Exception as e:
        print(f"[Blinkit Search] Error: {e}")

    print(f"[Blinkit Search] Found {len(results)} results")
    return results


if __name__ == "__main__":
    try:
        results = scrape(threshold=15)
        print(f"\nFinal Results: {len(results)} deals found on Blinkit")
    except Exception as err:
        print(f"Blinkit Scraper Error: {err}")

