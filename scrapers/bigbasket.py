# File: scrapers/bigbasket.py
# Location: discount-hunter/scrapers/bigbasket.py
#
# CONFIRMED FROM DEVTOOLS (Document index 3 & 6):
#   Working endpoint 1: /listing-svc/v2/products?type=pc&slug=fruits-vegetables&page=1
#                        → 200 OK, content-type: application/json, content-encoding: br
#   Working endpoint 2: /_next/data/{build_id}/cl/{slug}.json?nc=nb&listing=cl&slug={slug}
#                        → 200 OK, content-type: application/json; charset=utf-8
#
#   The 'utf-8 codec' error was because response is Brotli-compressed (content-encoding: br)
#   Fix: pip install brotli  →  httpx automatically decompresses it
#
#   Additional confirmed headers from door-data request (doc 6):
#     x-caller: UIKIRK
#     x-requested-with: XMLHttpRequest
#     x-entry-context: bbnow
#     x-entry-context-id: 10

import asyncio
import httpx
import time
import random
import os
import json
from dotenv import load_dotenv

from core.cookie_manager import get_cookie

load_dotenv()

BASE_URL     = "https://www.bigbasket.com"
BB_COOKIE    = os.getenv("BB_COOKIE", "")

# PRIMARY: listing-svc endpoint — confirmed 200
LISTING_SVC_API = "https://www.bigbasket.com/listing-svc/v2/products"

# EXACT headers from your door-data request (Document 6) — most complete set
HEADERS = {
    "user-agent":                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36",
    "accept":                        "*/*",
    "accept-encoding":               "gzip, deflate, br, zstd",
    "accept-language":               "en-GB,en-US;q=0.9,en;q=0.8",
    "content-type":                  "application/json",
    "x-channel":                     "BB-WEB",
    "x-entry-context":               "bbnow",
    "x-entry-context-id":            "10",
    "x-integrated-fc-door-visible":  "false",
    "x-caller":                      "UIKIRK",
    "x-requested-with":              "XMLHttpRequest",
    "common-client-static-version":  "101",
    "osmos-enabled":                 "true",
    "sec-ch-ua":                     '"Google Chrome";v="153", "Not_A Brand";v="8", "Chromium";v="153"',
    "sec-ch-ua-mobile":              "?0",
    "sec-ch-ua-platform":            '"macOS"',
    "sec-fetch-dest":                "empty",
    "sec-fetch-mode":                "cors",
    "sec-fetch-site":                "same-origin",
    "priority":                      "u=1, i",
}

# Categories: (display_name, slug, referer_path)
# slug confirmed from DevTools: 'fruits-vegetables' works
CATEGORIES = [
    ("Fruits & Vegetables",  "fruits-vegetables",        "/cl/fruits-vegetables/"),
    ("Exotic Fruits & Veg",  "exotic-fruits-veggies",    "/cl/fruits-vegetables/exotic-fruits-veggies/"),
    ("Dairy & Bread",        "dairy-bread-eggs",         "/cl/dairy-bread-eggs/"),
    ("Staples",              "staples",                  "/cl/staples/"),
    ("Snacks",               "snacks-branded-foods",     "/cl/snacks-branded-foods/"),
    ("Beverages",            "beverages",                "/cl/beverages/"),
    ("Personal Care",        "personal-care",            "/cl/personal-care/"),
    ("Cleaning",             "cleaning-household",       "/cl/cleaning-household/"),
    ("Bakery & Dairy",       "bakery-dairy",             "/cl/bakery-dairy/"),
]


def _get_cookie() -> str:
    return get_cookie("bigbasket", fallback=BB_COOKIE)


def _build_session_headers() -> dict:
    """Builds authenticated HTTP/2 headers for BigBasket."""
    cookie = _get_cookie()
    if not cookie:
        raise ValueError("BB_COOKIE not set in vault or .env — cannot create authenticated session")

    import uuid
    headers = dict(HEADERS)
    headers["cookie"] = cookie
    headers["x-tracker"] = str(uuid.uuid4())
    return headers


def create_session() -> httpx.Client:
    """
    Creates httpx session with cookies + all confirmed headers.
    http2=True because BigBasket uses HTTP/2 (confirmed: :method, :path, :scheme).
    Brotli decompression is automatic once 'brotli' package is installed.
    """
    return httpx.Client(
        headers=_build_session_headers(),
        timeout=30,
        follow_redirects=True,
        http2=True,
    )


def validate_cookie(client: httpx.Client) -> bool:
    """
    Validates the cookie by calling the confirmed-working listing-svc endpoint.
    HTTP 200 + JSON content-type = valid cookie.
    HTTP 200 but 'utf-8 codec' error = Brotli compression — install brotli package.
    """
    print("[BigBasket] Validating cookie...")

    try:
        # Check brotli is installed — required for BigBasket's compressed responses
        import brotli
        print("[BigBasket] Brotli decompression: available")
    except ImportError:
        print("[BigBasket] ERROR: brotli package not installed!")
        print("[BigBasket] Run: pip install brotli")
        return False

    params = {
        "type": "pc",
        "slug": "fruits-vegetables",
        "page": 1,
    }
    client.headers.update({"referer": f"{BASE_URL}/cl/fruits-vegetables/"})

    try:
        r = client.get(LISTING_SVC_API, params=params, timeout=20)
        ct       = r.headers.get("content-type", "")
        enc      = r.headers.get("content-encoding", "none")
        size_kb  = len(r.content) / 1024

        print(f"[BigBasket] HTTP {r.status_code} | {size_kb:.1f} kB | encoding={enc} | ct={ct[:40]}")

        if r.status_code == 200 and "json" in ct:
            # Response is already decompressed by httpx+brotli
            data     = r.json()
            products = extract_products_from_response(data, "fruits-vegetables")

            print(f"[BigBasket] Cookie VALID ✓")
            print(f"[BigBasket] Top-level keys: {list(data.keys())}")
            print(f"[BigBasket] Products on page 1: {len(products)}")

            if products:
                p = products[0]
                print(f"[BigBasket] Sample product keys: {list(p.keys())}")
                pricing  = p.get("pricing", {})
                discount = pricing.get("discount", {})
                prim     = discount.get("prim_price", {})
                mrp_val  = discount.get("mrp", "?")
                sp_val   = prim.get("sp", "?")
                d_text   = discount.get("d_text", "?")
                print(f"[BigBasket] Sample: name='{p.get('desc','?')}' mrp={mrp_val} sp={sp_val} discount={d_text}")
            return True

        elif r.status_code == 200:
            # Got 200 but wrong content-type — check if it's HTML
            if b"<!DOCTYPE" in r.content[:100]:
                print("[BigBasket] Got HTML — cookie is expired or invalid")
            else:
                print(f"[BigBasket] Unexpected content-type: {ct}")
                print(f"[BigBasket] Preview: {r.text[:200]}")
            return False

        else:
            print(f"[BigBasket] Unexpected HTTP {r.status_code}")
            if b"<!DOCTYPE" in r.content[:100]:
                print("[BigBasket] Got HTML — cookie invalid")
            return False

    except json.JSONDecodeError as e:
        print(f"[BigBasket] JSON decode error: {e}")
        print("[BigBasket] First 100 bytes of response:", r.content[:100])
        return False
    except Exception as e:
        print(f"[BigBasket] Validation error: {type(e).__name__}: {e}")
        return False


def fetch_products_page(
    client:       httpx.Client,
    slug:         str,
    referer_path: str,
    page:         int = 1,
) -> list:
    """
    Fetches products from listing-svc endpoint (confirmed working from DevTools doc 3).
    URL: GET /listing-svc/v2/products?type=pc&slug={slug}&page={page}
    """
    client.headers.update({"referer": f"{BASE_URL}{referer_path}"})

    params = {"type": "pc", "slug": slug, "page": page}

    try:
        r       = client.get(LISTING_SVC_API, params=params, timeout=25)
        ct      = r.headers.get("content-type", "")
        size_kb = len(r.content) / 1024

        print(f"[BigBasket]   page={page} → HTTP {r.status_code} | {size_kb:.1f} kB | {ct[:30]}")

        if r.status_code == 200 and "json" in ct:
            data = r.json()
            return extract_products_from_response(data, slug)

        elif r.status_code == 200 and b"<!DOCTYPE" in r.content[:100]:
            print("[BigBasket]   Got HTML — cookie may have expired mid-session")
            return []

        elif r.status_code == 429:
            wait = random.uniform(15, 25)
            print(f"[BigBasket]   Rate limited (429). Waiting {wait:.0f}s...")
            time.sleep(wait)
            return []

        else:
            print(f"[BigBasket]   HTTP {r.status_code}")
            return []

    except json.JSONDecodeError:
        print(f"[BigBasket]   Response is not valid JSON for {slug} page {page}")
        print(f"[BigBasket]   First 50 bytes: {r.content[:50]}")
        return []
    except Exception as e:
        print(f"[BigBasket]   Error: {type(e).__name__}: {e}")
        return []


def extract_products_from_response(data: dict, slug: str) -> list:
    """
    Navigates BigBasket JSON to find the product list.
    Prints full structure if products not found — essential for debugging.

    BigBasket listing-svc response structure (typical):
    {
      "product_info": {
        "products": [ {"desc": "...", "mrp": 73.0, "sp": 57.0, ...} ],
        "count": 29
      },
      "category_info": {...},
      "filters": {...}
    }
    """
    # Primary structure
    if "product_info" in data:
        pi       = data["product_info"]
        products = pi.get("products", [])
        if products:
            total = pi.get("count", len(products))
            print(f"[BigBasket]   Found {len(products)} products (category total: {total})")
            return products
        else:
            print(f"[BigBasket]   product_info exists but products list is empty")

    # Alternate: tabs wrapper
    if "tabs" in data:
        for tab in data["tabs"]:
            products = tab.get("product_info", {}).get("products", [])
            if products:
                return products

    # Direct products key
    if "products" in data:
        return data["products"]

    # Nothing found — print full structure for diagnosis
    print(f"[BigBasket]   No products found in response for '{slug}'")
    print(f"[BigBasket]   Top-level keys: {list(data.keys())}")
    for k, v in data.items():
        if isinstance(v, dict):
            print(f"[BigBasket]     data['{k}'] = dict, keys: {list(v.keys())}")
        elif isinstance(v, list):
            print(f"[BigBasket]     data['{k}'] = list of {len(v)}")
            if v and isinstance(v[0], dict):
                print(f"[BigBasket]     data['{k}'][0] keys: {list(v[0].keys())}")
                print(f"[BigBasket]     data['{k}'][0] sample: {str(v[0])[:300]}")
        else:
            print(f"[BigBasket]     data['{k}'] = {type(v).__name__}: {str(v)[:80]}")
    return []


def parse_product(raw: dict) -> dict | None:
    """
    Converts BigBasket raw product to standard format.

    CONFIRMED pricing structure from your one-liner output:
    
    pricing = {
      "discount": {
        "mrp": "24",                    ← MRP as STRING — must convert to float
        "d_text": "42% OFF",            ← discount label shown on site
        "d_avail": "true",              ← "true"/"false" as STRING
        "prim_price": {
          "sp": "14",                   ← selling price as STRING
          "rsp": "19.2",               ← regular sp (before offer)
        },
        "camp_detail": {
          "d_v": 41.67,                ← actual discount % as float — use this!
        }
      },
      "offer": {
        "offer_sp": 14,                ← offer selling price as int/float
        "offer_available": "true"
      }
    }

    Path to each value:
        MRP   = pricing["discount"]["mrp"]           → "24" → 24.0
        price = pricing["discount"]["prim_price"]["sp"] → "14" → 14.0
        disc% = pricing["discount"]["camp_detail"]["d_v"] → 41.67
    """
    try:
        # --- Name ---
        name = raw.get("desc", "").strip()
        if not name:
            return None

        # --- Stock & Availability Check for location ---
        avail = raw.get("availability", {})
        if avail:
            if avail.get("not_for_sale") is True:
                return None
            btn = str(avail.get("button", "")).lower()
            if btn in ["notify me", "out of stock", "sold out", "unavailable"]:
                return None
            avail_status = str(avail.get("avail_status", ""))
            if avail_status in ["000", "002"]:  # 000 is out of stock in BB
                return None

        # --- Navigate to pricing.discount ---
        pricing  = raw.get("pricing", {})
        discount = pricing.get("discount", {})

        if not discount:
            return None

        # --- MRP: pricing.discount.mrp (comes as string "24") ---
        mrp_raw = discount.get("mrp", 0)
        mrp = float(mrp_raw or 0)

        # --- Selling price: pricing.discount.prim_price.sp (string "14") ---
        prim_price = discount.get("prim_price", {})
        sp_raw     = prim_price.get("sp", 0)
        price      = float(sp_raw or 0)

        # Fallback: use offer.offer_sp if prim_price.sp is missing/zero
        if price <= 0:
            offer = pricing.get("offer", {})
            price = float(offer.get("offer_sp", 0) or 0)

        # Skip products with invalid prices
        if mrp <= 0 or price <= 0:
            return None

        # Skip if price >= mrp (no actual discount or data error)
        if price >= mrp:
            return None

        # --- Pre-calculated discount % from BigBasket ---
        # camp_detail.d_v is already the discount percentage (e.g. 41.67)
        # We store it so filter.py can use it directly if available
        camp    = discount.get("camp_detail", {})
        disc_pct_bb = float(camp.get("d_v", 0) or 0)

        # --- URL ---
        url_path  = raw.get("absolute_url", "")
        url       = f"{BASE_URL}{url_path}" if url_path else ""

        # --- Image ---
        images    = raw.get("images", [])
        image_url = images[0].get("s", "") if images else ""

        # --- Discount text shown on site (e.g. "42% OFF") ---
        d_text = discount.get("d_text", "")

        product = {
            "name":        name,
            "platform":    "BigBasket",
            "mrp":         mrp,
            "price":       price,
            "url":         url,
            "image_url":   image_url,
        }

        # Store BB's own discount % if available — filter.py will verify it
        if disc_pct_bb > 0:
            product["_bb_discount_pct"] = disc_pct_bb
            product["_bb_discount_text"] = d_text

        return product

    except (ValueError, TypeError, AttributeError):
        return None

async def _fetch_products_page_async(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    slug: str,
    referer_path: str,
    page: int = 1,
) -> tuple[int, list]:
    """Fetches a single BigBasket category page concurrently under a semaphore."""
    params = {"type": "pc", "slug": slug, "page": page}
    headers = {"referer": f"{BASE_URL}{referer_path}"}
    async with sem:
        try:
            r = await client.get(LISTING_SVC_API, params=params, headers=headers, timeout=25)
            ct = r.headers.get("content-type", "")
            size_kb = len(r.content) / 1024
            print(f"[BigBasket]   {slug} page={page} → HTTP {r.status_code} | {size_kb:.1f} kB")
            if r.status_code == 200 and "json" in ct:
                return r.status_code, extract_products_from_response(r.json(), slug)
            if r.status_code == 429:
                wait = random.uniform(2, 4)
                print(f"[BigBasket]   Rate limited (429) on {slug} p{page}. Backing off {wait:.1f}s...")
                await asyncio.sleep(wait)
            return r.status_code, []
        except Exception as e:
            print(f"[BigBasket]   Error ({slug} p{page}): {type(e).__name__}: {e}")
            return 0, []
        finally:
            await asyncio.sleep(random.uniform(0.25, 0.55))


async def _scrape_async(threshold: int) -> list:
    """Validates on the first category page (no duplicate call) and scrapes remaining pages concurrently."""
    from core.filter import filter_deals
    from core.service_hours import StoreClosedError

    try:
        import brotli  # noqa: F401
    except ImportError as exc:
        raise ValueError("brotli package not installed — run: pip install brotli") from exc

    headers = _build_session_headers()
    sem = asyncio.Semaphore(3)
    all_products: list[dict] = []

    async with httpx.AsyncClient(headers=headers, timeout=30, follow_redirects=True, http2=True) as client:
        # Validate and parse CATEGORIES[0] page 1 in one call (avoids duplicate validation request)
        first_cat_name, first_slug, first_ref = CATEGORIES[0]
        status, first_raw = await _fetch_products_page_async(client, sem, first_slug, first_ref, page=1)
        if status in (401, 403):
            raise ValueError(
                "BigBasket cookie is invalid or expired (HTTP 403/empty). "
                "Please update BB_COOKIE in .env with a fresh cookie from Chrome."
            )

        for raw in first_raw:
            parsed = parse_product(raw)
            if parsed:
                all_products.append(parsed)

        # Fetch page 1 of remaining categories + page 2 of first category (if page 1 had products)
        p1_tasks = [
            _fetch_products_page_async(client, sem, slug, referer, page=1)
            for _, slug, referer in CATEGORIES[1:]
        ]
        if first_raw:
            first_p2_task = _fetch_products_page_async(client, sem, first_slug, first_ref, page=2)
            p1_results = await asyncio.gather(first_p2_task, *p1_tasks)
            first_p2_raw = p1_results[0][1]
            cat_p1_results = p1_results[1:]
            for raw in first_p2_raw:
                parsed = parse_product(raw)
                if parsed:
                    all_products.append(parsed)
        else:
            cat_p1_results = await asyncio.gather(*p1_tasks)

        if not first_raw and all(st in (204, 200) and not raw_list for st, raw_list in cat_p1_results):
            if status in (204, 200):
                raise StoreClosedError(
                    "BigBasket returned no products across all categories (store likely closed for midnight)."
                )
            raise ValueError(
                "BigBasket cookie is invalid or expired (HTTP 403/empty). "
                "Please update BB_COOKIE in .env with a fresh cookie from Chrome."
            )

        # Fetch page 2 only for categories whose page 1 returned products
        p2_tasks = []
        for (_, slug, referer), (_, raw_list) in zip(CATEGORIES[1:], cat_p1_results):
            for raw in raw_list:
                parsed = parse_product(raw)
                if parsed:
                    all_products.append(parsed)
            if raw_list:
                p2_tasks.append(_fetch_products_page_async(client, sem, slug, referer, page=2))

        if p2_tasks:
            p2_results = await asyncio.gather(*p2_tasks)
            for _, raw_list in p2_results:
                for raw in raw_list:
                    parsed = parse_product(raw)
                    if parsed:
                        all_products.append(parsed)

    print(f"\n[BigBasket] Total products parsed: {len(all_products)}")
    deals = filter_deals(all_products, threshold)
    print(f"[BigBasket] Deals (>={threshold}%): {len(deals)}")
    return deals


def scrape(threshold: int = 50) -> list:
    """Main scraper — called by main.py and backend/main.py."""
    print(f"\n[BigBasket] ── Starting scrape ──")

    if not _get_cookie():
        print("[BigBasket] ERROR: BB_COOKIE not set in vault or .env")
        return []

    return asyncio.run(_scrape_async(threshold))


def search_product(query: str, limit: int = 10) -> list[dict]:
    """
    Search BigBasket for a product by name.
    Uses the listing-svc search endpoint (type=ps for product search).
    Returns up to `limit` results as [{name, platform, mrp, price, url, image_url}].
    """
    print(f"[BigBasket Search] Searching for: {query}")
    results = []
    try:
        with create_session() as client:
            search_url = "https://www.bigbasket.com/listing-svc/v2/products"
            params = {"type": "ps", "slug": query, "page": 1}
            client.headers.update({"referer": f"{BASE_URL}/ps/?q={query}"})

            r = client.get(search_url, params=params, timeout=25)
            if r.status_code == 200 and "json" in r.headers.get("content-type", ""):
                data = r.json()
                products = extract_products_from_response(data, query)

                for p in products[:limit]:
                    deal = parse_product(p)
                    if deal and deal.get("price", 0) > 0:
                        results.append({k: v for k, v in deal.items() if not k.startswith("_")})
            else:
                print(f"[BigBasket Search] HTTP {r.status_code}")
    except Exception as e:
        print(f"[BigBasket Search] Error: {e}")

    print(f"[BigBasket Search] Found {len(results)} results")
    return results


if __name__ == "__main__":
    import sys
    from bot.telegram_notifier import send_alert, send_summary

    if len(sys.argv) > 1 and sys.argv[1] == "validate":
        try:
            with create_session() as client:
                ok = validate_cookie(client)
            print("\nResult:", "VALID ✓ — ready to scrape" if ok else "INVALID ✗ — get fresh cookie from Chrome")
        except ValueError as e:
            print(f"Error: {e}")
        sys.exit(0)

    deals = scrape(threshold=5)

    if not deals:
        print("\nNo deals found.")
        print("Troubleshoot: python -m scrapers.bigbasket validate")
        send_summary("BigBasket", 0, 50)
    else:
        print(f"\nTop deals:")
        for deal in deals[:5]:
            print(f"  {deal['name']} — {deal['discount_pct']}% off  ₹{deal['price']} vs ₹{deal['mrp']}")
            send_alert(deal)
        send_summary("BigBasket", len(deals), 50)