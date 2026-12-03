import sys, uuid
sys.path.insert(0, ".")

import pytest
from fastapi.testclient import TestClient
from backend.main import app
from core.filter import calculate_discount, is_highly_discounted, filter_deals
from bot.telegram_notifier import format_deal_message


@pytest.fixture(scope="module")
def client(local_mongod_uri):
    mp = pytest.MonkeyPatch()
    db_name = f"dh_backend_{uuid.uuid4().hex[:8]}"
    mp.setenv("DATABASE_URL", f"{local_mongod_uri}/{db_name}")
    mp.setenv("MONGODB_DB", db_name)
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        mp.undo()


@pytest.fixture(scope="module")
def auth_headers(client):
    unique_email = f"user_{uuid.uuid4().hex[:8]}@example.com"
    password = "SecurePassword123!"

    # Test Registration
    reg_res = client.post("/auth/register", json={
        "name": "Test User",
        "email": unique_email,
        "password": password
    })
    assert reg_res.status_code == 200, f"Registration failed: {reg_res.text}"
    token = reg_res.json()["access_token"]

    # Test Login
    login_res = client.post("/auth/login", json={
        "email": unique_email,
        "password": password
    })
    assert login_res.status_code == 200, f"Login failed: {login_res.text}"
    assert "access_token" in login_res.json()

    return {"Authorization": f"Bearer {token}"}


def test_health_and_root(client):
    res = client.get("/")
    assert res.status_code == 200
    assert res.json()["status"] == "running"

    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "healthy"


def test_auth_me(client, auth_headers):
    res = client.get("/auth/me", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert "email" in data
    assert data["name"] == "Test User"

    # Test updating user location to 500084
    update_res = client.put("/auth/me", json={
        "location_pincode": "500084",
        "location_lat": 17.4699,
        "location_lng": 78.3578
    }, headers=auth_headers)
    assert update_res.status_code == 200
    updated_data = update_res.json()
    assert updated_data["location_pincode"] == "500084"
    assert updated_data["location_lat"] == 17.4699
    assert updated_data["location_lng"] == 78.3578


def test_deals_crud_and_trimmed_payloads(client, auth_headers):
    # Create deal
    deal_payload = {
        "name": "Fresh Organic Apples 1kg",
        "platform": "BigBasket",
        "mrp": 200.0,
        "price": 80.0,
        "discount_pct": 60.0,
        "url": f"https://www.bigbasket.com/pd/{uuid.uuid4().hex[:6]}",
        "image_url": "https://images.example.com/apple.jpg"
    }
    create_res = client.post("/deals/", json=deal_payload, headers=auth_headers)
    assert create_res.status_code == 200
    deal_id = create_res.json()["id"]

    # Get single deal by ID
    single_res = client.get(f"/deals/{deal_id}", headers=auth_headers)
    assert single_res.status_code == 200
    assert single_res.json()["id"] == deal_id
    assert single_res.json()["name"] == "Fresh Organic Apples 1kg"

    # Get deals list (verify unused fields trimmed)
    list_res = client.get("/deals/", headers=auth_headers)
    assert list_res.status_code == 200
    body = list_res.json()
    assert "page" not in body and "per_page" not in body
    deals = body["data"]
    assert len(deals) >= 1
    sample_deal = next(d for d in deals if d["id"] == deal_id)
    for unused_key in ("user_id", "is_active", "created_at", "category"):
        assert unused_key not in sample_deal

    # Categories omit unused icon field
    cat_res = client.get("/deals/categories", headers=auth_headers)
    assert cat_res.status_code == 200
    cats = cat_res.json()
    assert len(cats) >= 1
    assert "icon" not in cats[0]

    # Toggle favorite
    fav_res = client.post(f"/deals/toggle-favorite/{deal_id}", headers=auth_headers)
    assert fav_res.status_code == 200
    assert fav_res.json()["is_favorite"] is True

    # Removed unused /deals/stats endpoint
    stats_res = client.get("/deals/stats", headers=auth_headers)
    assert stats_res.status_code in (404, 422)


def test_history_endpoints(client, auth_headers):
    # Trigger scan
    trig_res = client.post("/history/trigger", headers=auth_headers)
    assert trig_res.status_code == 200
    assert "scans" in trig_res.json()

    # Get history
    hist_res = client.get("/history/", headers=auth_headers)
    assert hist_res.status_code == 200
    history = hist_res.json()
    assert isinstance(history, list)
    assert len(history) >= 1


def test_errors_endpoints(client, auth_headers):
    # Log an error
    log_res = client.post("/errors/", json={
        "platform": "Zepto",
        "error_type": "RateLimit",
        "error_message": "HTTP 429 Too Many Requests"
    }, headers=auth_headers)
    assert log_res.status_code == 200
    error_id = log_res.json()["id"]

    # Get errors list
    list_res = client.get("/errors/", headers=auth_headers)
    assert list_res.status_code == 200
    errors = list_res.json()
    assert any(e["id"] == error_id for e in errors)

    # Resolve error
    res_res = client.post(f"/errors/{error_id}/resolve", json={
        "solution": "Refreshed session token"
    }, headers=auth_headers)
    assert res_res.status_code == 200
    assert res_res.json()["resolved"] is True


def test_core_filter_logic():
    assert calculate_discount(100, 50) == 50.0
    assert calculate_discount(100, 100) == 0.0
    assert calculate_discount(0, 50) == 0.0

    p = {"name": "Test Item", "mrp": 300, "price": 100}
    assert is_highly_discounted(p, 50) is True
    assert p["discount_pct"] == 66.67

    deals = filter_deals([
        {"name": "Low", "mrp": 100, "price": 90},
        {"name": "High", "mrp": 100, "price": 40}
    ], threshold=50)
    assert len(deals) == 1
    assert deals[0]["name"] == "High"


def test_telegram_message_formatter():
    msg = format_deal_message({
        "name": "Cadbury Silk 150g",
        "platform": "BigBasket",
        "mrp": 180,
        "price": 90,
        "discount_pct": 50,
        "url": "https://example.com/choc"
    })
    assert "Cadbury Silk 150g" in msg
    assert "50.0% OFF" in msg
    assert "https://example.com/choc" in msg


def test_blinkit_scraper_parsing_and_stock():
    from scrapers.blinkit import parse_product

    # In-stock product
    item_in_stock = {
        "name": "Amul Fresh Cream 250ml",
        "mrp": 70.0,
        "price": 35.0,
        "is_out_of_stock": False,
        "inventory_quantity": 5,
        "product_id": "11928"
    }
    parsed = parse_product(item_in_stock)
    assert parsed is not None
    assert parsed["name"] == "Amul Fresh Cream 250ml"
    assert parsed["platform"] == "Blinkit"
    assert parsed["discount_pct"] == 50.0

    # Out of stock product
    item_out_of_stock = {
        "name": "Amul Fresh Cream 250ml",
        "mrp": 70.0,
        "price": 35.0,
        "is_out_of_stock": True
    }
    assert parse_product(item_out_of_stock) is None


def test_instamart_scraper_parsing_and_stock():
    from scrapers.instamart import parse_product

    # In-stock product
    item_in_stock = {
        "display_name": "Tata Salt 1kg",
        "mrp": 30.0,
        "price": 15.0,
        "in_stock": True,
        "is_available": True,
        "id": "tata_salt_1"
    }
    parsed = parse_product(item_in_stock)
    assert parsed is not None
    assert parsed["name"] == "Tata Salt 1kg"
    assert parsed["platform"] == "Instamart"
    assert parsed["discount_pct"] == 50.0

    # Out of stock product
    item_out_of_stock = {
        "display_name": "Tata Salt 1kg",
        "mrp": 30.0,
        "price": 15.0,
        "in_stock": False
    }
    assert parse_product(item_out_of_stock) is None


def test_amazon_scraper_parsing_and_html():
    from scrapers.amazon import parse_product, _parse_search_cards

    # Structured dict parsing
    parsed = parse_product({
        "name": "Fresh Amla, 250gm",
        "mrp": "₹132",
        "price": "₹31",
        "asin": "B07BG7D7SC",
        "url": "/dp/B07BG7D7SC?almBrandId=ctnow",
        "image_url": "https://m.media-amazon.com/images/I/test.jpg",
    })
    assert parsed is not None
    assert parsed["platform"] == "Amazon"
    assert parsed["mrp"] == 132.0
    assert parsed["price"] == 31.0
    assert parsed["discount_pct"] == 76.52
    assert parsed["url"] == "https://www.amazon.in/dp/B07BG7D7SC?almBrandId=ctnow"

    # Unavailable product is filtered out
    assert parse_product({
        "name": "Fresh Onion, 500gm",
        "mrp": 50,
        "price": 25,
        "availability": "Currently unavailable.",
    }) is None

    # HTML card parsing ignores per-100g .a-text-price without data-a-strike="true"
    sample_html = """
    <div data-component-type="s-search-result" data-asin="B07BG7LB3Q">
      <h2><a class="a-link-normal" href="/Fresh-Tomato/dp/B07BG7LB3Q?almBrandId=ctnow"><span>Fresh Tomato Hybrid, 1kg</span></a></h2>
      <img class="s-image" src="https://m.media-amazon.com/images/I/tomato.jpg" />
      <span class="a-price"><span class="a-offscreen">₹42</span></span>
      <span class="a-price a-text-price"><span class="a-offscreen">₹4.20</span></span>
      <span class="a-price a-text-price" data-a-strike="true"><span class="a-offscreen">₹77</span></span>
    </div>
    <div data-component-type="s-search-result" data-asin="B000UNAVAIL">
      <h2><span>Fresh Onion, 500gm</span></h2>
      <span>Currently unavailable.</span>
    </div>
    """
    cards = _parse_search_cards(sample_html, default_alm=True)
    assert len(cards) == 1
    assert cards[0]["name"] == "Fresh Tomato Hybrid, 1kg"
    assert cards[0]["price"] == 42.0
    assert cards[0]["mrp"] == 77.0
    assert cards[0]["discount_pct"] == 45.45


def test_flipkart_minutes_scraper_parsing():
    from scrapers.flipkart_minutes import parse_product

    # Nested PRODUCT_SUMMARY_EXTENDED payload
    raw_nested = {
        "productInfo": {
            "value": {
                "id": "FRTGCQVSM4XKCGGF",
                "availability": {"displayState": "IN_STOCK", "intent": "positive"},
                "buyability": {"intent": "positive"},
                "titles": {"title": "Water Chestnut", "subtitle": "250 g"},
                "media": {
                    "images": [
                        {"url": "https://rukminim1.flixcart.com/image/{@width}/{@height}/sample.jpg?q={@quality}"}
                    ]
                },
                "pricing": {
                    "finalPrice": {"value": 45},
                    "prices": [
                        {"priceType": "MRP", "value": 129},
                        {"priceType": "FSP", "value": 45},
                    ],
                },
                "productUrl": "/water-chestnut/p/itm831490f688d62?pid=FRTGCQVSM4XKCGGF&marketplace=HYPERLOCAL",
            }
        }
    }
    parsed = parse_product(raw_nested)
    assert parsed is not None
    assert parsed["name"] == "Water Chestnut (250 g)"
    assert parsed["platform"] == "Flipkart Minutes"
    assert parsed["mrp"] == 129.0
    assert parsed["price"] == 45.0
    assert parsed["discount_pct"] == 65.12
    assert parsed["image_url"] == "https://rukminim1.flixcart.com/image/400/400/sample.jpg?q=80"
    assert parsed["url"].startswith("https://www.flipkart.com/water-chestnut/")

    # Out of stock item filtered out
    raw_oos = {
        "productInfo": {
            "value": {
                "availability": {"displayState": "OUT_OF_STOCK", "intent": "negative"},
                "titles": {"title": "Out Of Stock Item"},
                "pricing": {"finalPrice": {"value": 10}, "prices": [{"priceType": "MRP", "value": 50}]},
            }
        }
    }
    assert parse_product(raw_oos) is None


def test_deals_platform_filter_normalization(client, auth_headers):
    for plat, name in [("Amazon", "Amz Item"), ("Flipkart Minutes", "FKM Item")]:
        res = client.post("/deals/", json={
            "name": name,
            "platform": plat,
            "mrp": 100.0,
            "price": 40.0,
            "discount_pct": 60.0,
            "url": f"https://example.com/{uuid.uuid4().hex[:6]}",
        }, headers=auth_headers)
        assert res.status_code == 200

    res_fk = client.get("/deals/", params={"platform": "flipkart_minutes"}, headers=auth_headers)
    assert res_fk.status_code == 200
    assert any(d["platform"] == "Flipkart Minutes" for d in res_fk.json()["data"])

    res_amz = client.get("/deals/", params={"platform": "amazon"}, headers=auth_headers)
    assert res_amz.status_code == 200
    assert any(d["platform"] == "Amazon" for d in res_amz.json()["data"])


def test_flipkart_minutes_dom_quantity_extraction():
    from scrapers.flipkart_minutes import _extract_dom_products

    class FakePage:
        def evaluate(self, _script):
            return [
                {
                    "pid": "VEG123",
                    "href": "/methi/p/itm123?pid=VEG123&marketplace=HYPERLOCAL",
                    "img": "https://rukminim1.flixcart.com/image/280/280/methi.jpg",
                    "lines": ["67%", "Off", "90-110g", "Methi", "₹40", "₹13", "Add"],
                    "prices": [{"text": "₹40", "strike": True}, {"text": "₹13", "strike": False}],
                }
            ]

    items = _extract_dom_products(FakePage())
    assert len(items) == 1
    assert items[0]["name"] == "Methi (90-110g)"
    assert items[0]["mrp"] == 40.0
    assert items[0]["price"] == 13.0


def test_classify_deal_precision():
    from backend.routes.deals_routes import classify_deal

    assert classify_deal("Elephant Tea Light Holders/Diya") == "Cleaning & Household"
    assert classify_deal(
        "Crax Crunchy Noodle Puffs 67g |Indian Masala Magic| Spicy Tadka | Crunchy Snack | Crunchy Gourmet Snacks for Parties, Drinks, Tea & Coffee"
    ) == "Snacks & Munchies"
    assert classify_deal(
        "Traditional Medicinals Organic Throat Coat Herbal Tea - Caffeine Free - 16 Bags"
    ) == "Drinks & Beverages"
    assert classify_deal("Storia Tender Coconut Water, No Added Sugar (1 L)") == "Drinks & Beverages"
    assert classify_deal("Herbalife HN Nutrition Afresh Energy Drink (Lemon Flavour, 50 g)") == "Drinks & Beverages"
    assert classify_deal("Yellow diamond Cream N Onion Chips (55 g)") == "Snacks & Munchies"
    assert classify_deal("American Garden Apple Cider Vinegar") == "Packaged Food"
    assert classify_deal("Toilet Cleaner - Lemon") == "Cleaning & Household"
    assert classify_deal("Manna Black Dates 400g - Rich In Iron, Fibre & Vitamins") == "Vegetables & Fruits"


def test_deals_discount_range_filter(client, auth_headers):
    for name, disc in [("Range60", 60.0), ("Range75", 75.0), ("Range92", 92.0)]:
        res = client.post("/deals/", json={
            "name": name,
            "platform": "BigBasket",
            "mrp": 100.0,
            "price": round(100.0 - disc, 2),
            "discount_pct": disc,
            "url": f"https://example.com/{uuid.uuid4().hex[:6]}",
        }, headers=auth_headers)
        assert res.status_code == 200

    res_50_80 = client.get(
        "/deals/",
        params={"min_discount": 50, "max_discount": 80},
        headers=auth_headers,
    )
    assert res_50_80.status_code == 200
    names_50_80 = {d["name"] for d in res_50_80.json()["data"]}
    assert "Range60" in names_50_80
    assert "Range75" in names_50_80
    assert "Range92" not in names_50_80

    res_70_80 = client.get(
        "/deals/",
        params={"min_discount": 70, "max_discount": 80},
        headers=auth_headers,
    )
    assert res_70_80.status_code == 200
    names_70_80 = {d["name"] for d in res_70_80.json()["data"]}
    assert "Range75" in names_70_80
    assert "Range60" not in names_70_80
    assert "Range92" not in names_70_80


def test_blinkit_preloaded_state_extraction():
    from scrapers.blinkit import _extract_preloaded_snippets, _parse_category_html

    fake_html = """
    <html><head></head><body>
    <script>
    window.grofers = {};
    window.grofers.PRELOADED_STATE = {
      "ui": {
        "plpContainer": {
          "feedData": {
            "snippets": [
              {
                "data": {
                  "display_name": {"text": "Organic Tomato"},
                  "variant": {"text": "500 g"},
                  "mrp": {"text": "₹100"},
                  "normal_price": {"text": "₹40"},
                  "inventory": 12,
                  "is_sold_out": false,
                  "product_id": "998877",
                  "image": {"url": "https://cdn.grofers.com/tomato.png"}
                },
                "tracking": {
                  "common_attributes": {
                    "name": "Organic Tomato",
                    "mrp": 100,
                    "price": 40,
                    "product_id": "998877"
                  }
                }
              }
            ]
          }
        }
      }
    };
    </script>
    </body></html>
    """
    snippets = _extract_preloaded_snippets(fake_html)
    assert len(snippets) == 1
    deals = _parse_category_html("Fresh Vegetables", fake_html, threshold=50)
    assert len(deals) == 1
    assert deals[0]["name"] == "Organic Tomato (500 g)"
    assert deals[0]["discount_pct"] == 60.0
    assert deals[0]["platform"] == "Blinkit"


def test_mongo_only_rejects_fallbacks(monkeypatch):
    from backend.database import HOSTED_MONGODB_URL, build_mongo_config, get_raw_database_url

    monkeypatch.delenv("ALLOW_LOCAL_MONGODB", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("MONGODB_URI", raising=False)
    monkeypatch.delenv("MONGO_URI", raising=False)

    # Unset env defaults strictly to hosted Atlas URI (no SQLite/local fallback)
    assert get_raw_database_url() == HOSTED_MONGODB_URL

    # Non-Mongo schemes and empty explicit URLs are rejected
    for bad_url in (
        "",
        "sqlite+aiosqlite:///./discount_hunter.db",
        "postgresql://user:pass@localhost/neondb",
        "postgres://user:pass@localhost/app",
        "mongodb://127.0.0.1:27017/local_fallback",
    ):
        with pytest.raises(ValueError):
            build_mongo_config(bad_url)


def test_chromium_launch_options_cross_platform(monkeypatch):
    from core import browser

    monkeypatch.setattr(browser, "find_chrome_executable", lambda: None)
    monkeypatch.setattr(browser.sys, "platform", "linux")
    opts = browser.chromium_launch_options()
    assert opts["headless"] is True
    assert "executable_path" not in opts
    assert "--no-sandbox" in opts["args"]
    assert "--disable-dev-shm-usage" in opts["args"]

    opts_with_bin = browser.chromium_launch_options("/usr/bin/chromium")
    assert opts_with_bin["executable_path"] == "/usr/bin/chromium"


def test_cors_origins_from_env(monkeypatch):
    from backend.main import _build_cors_origins

    monkeypatch.setenv("CORS_ORIGINS", "https://my-app.vercel.app/, https://custom.example.com")
    origins = _build_cors_origins()
    assert "https://my-app.vercel.app" in origins
    assert "https://custom.example.com" in origins
    assert "http://localhost:3000" in origins


def test_scheduled_scraper_persistence_and_cli_help(client, auth_headers):
    import asyncio
    import subprocess
    from backend.database import close_db
    from backend.scraper_service import record_scrape_error, resolve_target_user_id, save_scraped_deals

    me_res = client.get("/auth/me", headers=auth_headers)
    assert me_res.status_code == 200
    user_email = me_res.json()["email"]
    user_id = me_res.json()["id"]

    unique_url = f"https://example.com/scheduled/{uuid.uuid4().hex[:8]}"

    async def _run_scheduled():
        try:
            resolved_id = await resolve_target_user_id(user_email)
            assert resolved_id == user_id

            saved = await save_scraped_deals(
                user_id,
                "BigBasket",
                [
                    {
                        "name": "Scheduled Deal Tea 500g",
                        "platform": "BigBasket",
                        "mrp": 400.0,
                        "price": 160.0,
                        "discount_pct": 60.0,
                        "url": unique_url,
                    }
                ],
                scan_type="scheduled",
            )
            assert saved == 1

            await record_scrape_error(user_id, "zepto", RuntimeError("Cookie expired"), scan_type="scheduled")
        finally:
            await close_db()

    asyncio.run(_run_scheduled())

    deals_res = client.get("/deals/", params={"search": "Scheduled Deal Tea"}, headers=auth_headers)
    assert deals_res.status_code == 200
    assert any(d["url"] == unique_url for d in deals_res.json()["data"])

    hist_res = client.get("/history/", params={"platform": "bigbasket"}, headers=auth_headers)
    assert hist_res.status_code == 200
    assert any(h["scan_type"] == "scheduled" and h["status"] == "completed" for h in hist_res.json())

    err_res = client.get("/errors/", params={"platform": "zepto"}, headers=auth_headers)
    assert err_res.status_code == 200
    assert any("Cookie expired" in e["error_message"] for e in err_res.json())

    help_proc = subprocess.run(
        [sys.executable, "main.py", "--help"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "--once" in help_proc.stdout
    assert "--save-db" in help_proc.stdout


def test_same_instance_ui_and_api_prefix(client, auth_headers):
    # API routes work under /api/* prefix
    health_res = client.get("/api/health")
    assert health_res.status_code == 200
    assert health_res.json()["status"] == "healthy"

    me_res = client.get("/api/auth/me", headers=auth_headers)
    assert me_res.status_code == 200

    deals_api_res = client.get("/api/deals/", headers=auth_headers)
    assert deals_api_res.status_code == 200
    assert "data" in deals_api_res.json()

    # Browser HTML requests receive exported UI pages (even on /deals/ which shares API path)
    html_headers = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
    root_html = client.get("/", headers=html_headers)
    assert root_html.status_code == 200
    assert "text/html" in root_html.headers["content-type"]
    assert "DiscountHunter" in root_html.text

    deals_html = client.get("/deals/", headers=html_headers)
    assert deals_html.status_code == 200
    assert "text/html" in deals_html.headers["content-type"]

    login_html = client.get("/login", headers=html_headers)
    assert login_html.status_code == 200
    assert "text/html" in login_html.headers["content-type"]

    # Exported Next.js RSC .txt payload under /deals/ is served directly (not treated as deal_id)
    rsc_res = client.get("/deals/index.txt")
    assert rsc_res.status_code == 200

    # Non-HTML API calls to /deals/ still reach the JSON API
    deals_json_res = client.get("/deals/", headers=auth_headers)
    assert deals_json_res.status_code == 200
    assert "data" in deals_json_res.json()

    # Path traversal is never served from frontend/out
    traversal_res = client.get("/../backend/main.py", headers=html_headers)
    assert traversal_res.status_code == 404
