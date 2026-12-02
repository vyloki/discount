import asyncio
import sqlite3
import sys
import uuid

sys.path.insert(0, ".")

import pytest
from fastapi.testclient import TestClient


def test_mongo_config_helpers(monkeypatch):
    from backend.database import DEFAULT_MONGO_DB, build_mongo_config, is_mongo_url

    assert is_mongo_url("mongodb+srv://user:pass@cluster0.hnxq3ai.mongodb.net/") is True
    assert is_mongo_url("mongodb://localhost:27017/mydb") is True
    assert is_mongo_url("sqlite+aiosqlite:///./discount_hunter.db") is False

    # Placeholder <db_password> fails clearly when MONGODB_PASSWORD is absent
    monkeypatch.delenv("MONGODB_PASSWORD", raising=False)
    monkeypatch.delenv("MONGODB_DB", raising=False)
    with pytest.raises(ValueError, match="<db_password>"):
        build_mongo_config(
            "mongodb+srv://vyloki2008_db_user:<db_password>@cluster0.hnxq3ai.mongodb.net/"
        )

    # MONGODB_PASSWORD substitutes and URL-encodes special characters
    monkeypatch.setenv("MONGODB_PASSWORD", "p@ss:word/1")
    uri, db_name, kwargs = build_mongo_config(
        "mongodb+srv://vyloki2008_db_user:<db_password>@cluster0.hnxq3ai.mongodb.net/"
    )
    assert "vyloki2008_db_user:p%40ss%3Aword%2F1@cluster0.hnxq3ai.mongodb.net/" in uri
    assert db_name == DEFAULT_MONGO_DB
    assert kwargs.get("tz_aware") is True
    assert "tlsCAFile" in kwargs

    # Explicit DB name in URI path is respected when ALLOW_LOCAL_MONGODB=1
    monkeypatch.setenv("ALLOW_LOCAL_MONGODB", "1")
    uri2, db_name2, kwargs2 = build_mongo_config("mongodb://127.0.0.1:27017/custom_db")
    assert uri2 == "mongodb://127.0.0.1:27017/custom_db"
    assert db_name2 == "custom_db"
    assert "tlsCAFile" not in kwargs2


def test_mongodb_full_backend_crud_and_scrapers(local_mongod_uri, monkeypatch):
    db_name = f"dh_mongo_{uuid.uuid4().hex[:8]}"
    monkeypatch.setenv("DATABASE_URL", f"{local_mongod_uri}/{db_name}")
    monkeypatch.setenv("MONGODB_DB", db_name)

    from backend.database import close_db, get_mongo_db
    from backend.main import app
    from backend.scraper_service import record_scrape_error, resolve_target_user_id, save_scraped_deals

    with TestClient(app) as client:
        email = f"mongo_{uuid.uuid4().hex[:8]}@example.com"
        password = "MongoPassword123!"

        # Register & duplicate check
        reg = client.post(
            "/auth/register",
            json={"name": "Mongo User", "email": email, "password": password},
        )
        assert reg.status_code == 200, reg.text
        token = reg.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        dup = client.post(
            "/auth/register",
            json={"name": "Mongo User", "email": email, "password": password},
        )
        assert dup.status_code == 400

        # Login & profile update
        login = client.post("/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200
        me = client.get("/auth/me", headers=headers)
        assert me.status_code == 200
        user_id = me.json()["id"]
        assert isinstance(user_id, int)

        upd = client.put(
            "/auth/me",
            json={"location_pincode": "500084", "discount_threshold": 45},
            headers=headers,
        )
        assert upd.status_code == 200
        assert upd.json()["discount_threshold"] == 45

        # Create deals + upsert by URL
        url_a = f"https://example.com/p/{uuid.uuid4().hex[:6]}"
        d1 = client.post(
            "/deals/",
            json={
                "name": "Organic Tomato (500 g)",
                "platform": "BigBasket",
                "mrp": 100.0,
                "price": 40.0,
                "discount_pct": 60.0,
                "url": url_a,
            },
            headers=headers,
        )
        assert d1.status_code == 200
        deal_id = d1.json()["id"]

        d1_upd = client.post(
            "/deals/",
            json={
                "name": "Organic Tomato (500 g)",
                "platform": "BigBasket",
                "mrp": 100.0,
                "price": 30.0,
                "discount_pct": 70.0,
                "url": url_a,
            },
            headers=headers,
        )
        assert d1_upd.status_code == 200
        assert d1_upd.json()["id"] == deal_id
        assert d1_upd.json()["discount_pct"] == 70.0

        # Bulk create + custom "Other" category item
        bulk = client.post(
            "/deals/bulk",
            json=[
                {
                    "name": "Mystery Craft Widget",
                    "platform": "Flipkart Minutes",
                    "mrp": 200.0,
                    "price": 60.0,
                    "discount_pct": 70.0,
                    "url": f"https://example.com/p/{uuid.uuid4().hex[:6]}",
                },
                {
                    "name": "Low Discount Item",
                    "platform": "Zepto",
                    "mrp": 100.0,
                    "price": 90.0,
                    "discount_pct": 10.0,
                },
            ],
            headers=headers,
        )
        assert bulk.status_code == 200
        assert bulk.json()["created"] == 1

        # Search with regex meta-characters + category + platform normalization
        search_res = client.get(
            "/deals/",
            params={"search": "(500 g)", "min_discount": 65, "max_discount": 75},
            headers=headers,
        )
        assert search_res.status_code == 200
        assert search_res.json()["total"] == 1
        assert search_res.json()["data"][0]["id"] == deal_id

        other_res = client.get(
            "/deals/",
            params={"platform": "flipkart_minutes", "category": "Other"},
            headers=headers,
        )
        assert other_res.status_code == 200
        assert any(d["name"] == "Mystery Craft Widget" for d in other_res.json()["data"])

        cats = client.get("/deals/categories", headers=headers)
        assert cats.status_code == 200
        cat_map = {c["name"]: c["count"] for c in cats.json()}
        assert cat_map["Vegetables & Fruits"] >= 1
        assert cat_map["Other"] >= 1

        # Toggle favorite and get single deal
        fav = client.post(f"/deals/toggle-favorite/{deal_id}", headers=headers)
        assert fav.status_code == 200
        assert fav.json()["is_favorite"] is True

        single = client.get(f"/deals/{deal_id}", headers=headers)
        assert single.status_code == 200
        assert single.json()["is_favorite"] is True

        # History endpoints
        trig = client.post("/history/trigger", params={"platform": "zepto"}, headers=headers)
        assert trig.status_code == 200
        assert len(trig.json()["scans"]) == 1

        hist = client.get("/history/", params={"platform": "zepto"}, headers=headers)
        assert hist.status_code == 200
        assert len(hist.json()) >= 1

        # Errors endpoints
        err = client.post(
            "/errors/",
            json={
                "platform": "Blinkit",
                "error_type": "AuthError",
                "error_message": "Cookie expired",
            },
            headers=headers,
        )
        assert err.status_code == 200
        err_id = err.json()["id"]

        err_list = client.get("/errors/", params={"resolved": False}, headers=headers)
        assert err_list.status_code == 200
        assert any(e["id"] == err_id for e in err_list.json())

        res_err = client.post(f"/errors/{err_id}/resolve", params={"solution": "Updated cookie"}, headers=headers)
        assert res_err.status_code == 200
        assert res_err.json()["resolved"] is True

    # Scheduled scraper service calls across separate asyncio.run event loops
    async def _run_scheduled_ops():
        try:
            uid = await resolve_target_user_id(email)
            assert uid == user_id
            saved = await save_scraped_deals(
                uid,
                "BigBasket",
                [
                    {
                        "name": "Organic Tomato (500 g)",
                        "platform": "BigBasket",
                        "mrp": 100.0,
                        "price": 25.0,
                        "discount_pct": 75.0,
                        "url": url_a,
                    },
                    {
                        "name": "Fresh Banana 1kg",
                        "platform": "BigBasket",
                        "mrp": 80.0,
                        "price": 32.0,
                        "discount_pct": 60.0,
                        "url": "https://example.com/banana",
                    },
                    {
                        "name": "Fresh Banana 1kg",
                        "platform": "BigBasket",
                        "mrp": 80.0,
                        "price": 30.0,
                        "discount_pct": 62.5,
                        "url": "https://example.com/banana",
                    },
                ],
                scan_type="scheduled",
            )
            assert saved == 3
            await record_scrape_error(uid, "amazon", RuntimeError("Timeout"), scan_type="scheduled")

            db = get_mongo_db()
            # Existing favorite status must be preserved across upsert updates
            updated_tomato = await db["deals"].find_one({"user_id": uid, "url": url_a})
            assert updated_tomato["is_favorite"] is True
            assert updated_tomato["discount_pct"] == 75.0
            # Duplicate URL in the same batch should produce a single Mongo document
            banana_count = await db["deals"].count_documents(
                {"user_id": uid, "url": "https://example.com/banana"}
            )
            assert banana_count == 1
        finally:
            await close_db()

    asyncio.run(_run_scheduled_ops())


def test_sqlite_to_mongo_migration(local_mongod_uri, tmp_path, monkeypatch):
    from scripts.migrate_sqlite_to_mongo import migrate
    from backend.database import close_db, get_mongo_db

    sqlite_file = tmp_path / "source.db"
    conn = sqlite3.connect(str(sqlite_file))
    conn.executescript(
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            telegram_chat_id TEXT,
            discount_threshold INTEGER,
            location_pincode TEXT,
            location_lat REAL,
            location_lng REAL,
            is_active INTEGER,
            created_at TEXT,
            updated_at TEXT
        );
        CREATE TABLE deals (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            platform TEXT NOT NULL,
            mrp REAL NOT NULL,
            price REAL NOT NULL,
            discount_pct REAL NOT NULL,
            url TEXT,
            image_url TEXT,
            category TEXT,
            created_at TEXT,
            is_active INTEGER,
            is_favorite INTEGER
        );
        CREATE TABLE scan_history (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL,
            platform TEXT NOT NULL,
            scan_type TEXT,
            deals_found INTEGER,
            status TEXT,
            error_message TEXT,
            started_at TEXT,
            completed_at TEXT
        );
        CREATE TABLE error_logs (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL,
            platform TEXT NOT NULL,
            error_type TEXT NOT NULL,
            error_message TEXT NOT NULL,
            solution TEXT,
            resolved INTEGER,
            occurred_at TEXT,
            resolved_at TEXT
        );
        INSERT INTO users VALUES (10, 'Real User', 'real@gmail.com', 'hash', NULL, 50, '500084', 17.4, 78.3, 1, '2026-12-01T10:00:00', '2026-12-01T10:00:00');
        INSERT INTO users VALUES (11, 'Pytest User', 'user_abc@example.com', 'hash', NULL, 50, '500084', 17.4, 78.3, 1, '2026-12-01T10:00:00', '2026-12-01T10:00:00');
        INSERT INTO deals VALUES (42, 10, 'Tata Salt', 'BigBasket', 30.0, 12.0, 60.0, 'https://bb.com/salt', NULL, 'Staples', '2026-12-01T10:00:00', 1, 1);
        INSERT INTO deals VALUES (43, 11, 'Test Deal', 'Zepto', 100.0, 40.0, 60.0, 'https://zepto.com/t', NULL, 'Other', '2026-12-01T10:00:00', 1, 0);
        INSERT INTO scan_history VALUES (7, 10, 'bigbasket', 'scheduled', 1, 'completed', NULL, '2026-12-01T10:00:00', '2026-12-01T10:01:00');
        INSERT INTO error_logs VALUES (5, 10, 'zepto', 'RateLimit', '429', 'Wait', 0, '2026-12-01T10:00:00', NULL);
        """
    )
    conn.commit()
    conn.close()

    migrated_db = f"mig_{uuid.uuid4().hex[:8]}"
    monkeypatch.setenv("DATABASE_URL", local_mongod_uri)
    monkeypatch.setenv("MONGODB_DB", migrated_db)

    asyncio.run(migrate(sqlite_file, local_mongod_uri, migrated_db, include_test_users=False))
    # Idempotent re-run
    asyncio.run(migrate(sqlite_file, local_mongod_uri, migrated_db, include_test_users=False))

    async def _verify():
        try:
            db = get_mongo_db(local_mongod_uri, db_name=migrated_db)
            assert await db["users"].count_documents({}) == 1
            assert await db["users"].find_one({"id": 10}) is not None
            assert await db["deals"].count_documents({}) == 1
            deal = await db["deals"].find_one({"id": 42})
            assert deal is not None and deal["is_favorite"] is True
            assert (await db["counters"].find_one({"_id": "deals"}))["seq"] == 42
            assert (await db["counters"].find_one({"_id": "users"}))["seq"] == 10
        finally:
            await close_db()

    asyncio.run(_verify())
