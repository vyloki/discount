import sys
import uuid

sys.path.insert(0, ".")

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from core.cookie_manager import (
    classify_cookie_error,
    cookies_list_to_header,
    decrypt_secret,
    encrypt_secret,
    extract_extra_from_cookie,
    get_cookie,
    get_extra,
    invalidate_cache,
)


def test_cookie_encryption_and_zepto_extraction():
    raw = "accessToken=abc123; XSRF-TOKEN=hello%2Bworld; csrfSecret=sec_99; session_id=sess_1"
    enc = encrypt_secret(raw)
    assert enc.startswith("enc:v1:")
    assert "abc123" not in enc
    assert decrypt_secret(enc) == raw

    extra = extract_extra_from_cookie("zepto", raw)
    assert extra["xsrf_token"] == "hello+world"
    assert extra["csrf_secret"] == "sec_99"
    assert extra["session_id"] == "sess_1"

    header = cookies_list_to_header([
        {"name": "a", "value": "1"},
        {"name": "b", "value": "2"},
        {"name": "a", "value": "3"},
    ])
    assert header == "a=3; b=2"


def test_classify_cookie_error():
    assert classify_cookie_error(ValueError("BigBasket cookie is invalid or expired (HTTP 403)"))
    assert classify_cookie_error("Amazon anti-bot CAPTCHA triggered")
    assert not classify_cookie_error("Connection timed out after 30s")


def test_scrapers_read_dynamic_cookies_from_env(monkeypatch):
    invalidate_cache()
    monkeypatch.setenv("BB_COOKIE", "bb_live=xyz")
    monkeypatch.setenv("ZEPTO_COOKIE", "accessToken=ztok; XSRF-TOKEN=xsrf_val")
    monkeypatch.setenv("BLINKIT_COOKIE", "gr_1_accessToken=btok")
    monkeypatch.setenv("AMAZON_COOKIE", "session-id=amz123")

    from scrapers import amazon, bigbasket, blinkit, zepto

    bb_headers = bigbasket._build_session_headers()
    assert bb_headers["cookie"] == "bb_live=xyz"

    zepto_headers = zepto.build_headers("fruits-vegetables", "all", "cid1", "scid1")
    assert "accessToken=ztok" in zepto_headers["cookie"]
    assert get_extra("zepto", "xsrf_token") == "xsrf_val"

    blinkit_headers = blinkit.build_headers()
    assert blinkit_headers["cookie"] == "gr_1_accessToken=btok"

    amz_client = amazon.create_session(use_cookie=True)
    try:
        assert amz_client.headers["cookie"] == "session-id=amz123"
    finally:
        amz_client.close()


@pytest.fixture(scope="module")
def vault_client(local_mongod_uri):
    mp = pytest.MonkeyPatch()
    db_name = f"dh_vault_{uuid.uuid4().hex[:8]}"
    mp.setenv("DATABASE_URL", f"{local_mongod_uri}/{db_name}")
    mp.setenv("MONGODB_DB", db_name)
    invalidate_cache()
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        invalidate_cache()
        mp.undo()


def test_sessions_sync_token_and_vault_roundtrip(vault_client):
    email = f"vault_{uuid.uuid4().hex[:8]}@example.com"
    reg = vault_client.post(
        "/auth/register",
        json={"name": "Vault User", "email": email, "password": "StrongPassword123!"},
    )
    assert reg.status_code == 200
    jwt_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # 1. List sessions initially
    res_list = vault_client.get("/sessions", headers=jwt_headers)
    assert res_list.status_code == 200
    platforms = {item["platform"]: item for item in res_list.json()}
    assert set(platforms.keys()) == {
        "bigbasket",
        "zepto",
        "blinkit",
        "instamart",
        "amazon",
        "flipkart_minutes",
    }

    # 2. Fetch sync token
    tok_res = vault_client.get("/sessions/sync-token", headers=jwt_headers)
    assert tok_res.status_code == 200
    sync_token = tok_res.json()["sync_token"]
    assert sync_token.startswith("dh_sync_")

    # 3. Sync batch from extension using X-Sync-Token (no JWT needed)
    sync_res = vault_client.post(
        "/api/sessions/sync",
        headers={"X-Sync-Token": sync_token},
        json={
            "source": "extension",
            "sessions": [
                {
                    "platform": "bigbasket",
                    "cookies": [
                        {"name": "_bb_vid", "value": "vid_123"},
                        {"name": "sessionid", "value": "bb_secret_cookie"},
                    ],
                },
                {
                    "platform": "zepto",
                    "cookies": [
                        {"name": "accessToken", "value": "z_live_99"},
                        {"name": "XSRF-TOKEN", "value": "xsrf%2Btok"},
                    ],
                },
            ],
        },
    )
    assert sync_res.status_code == 200
    sync_body = sync_res.json()
    assert set(sync_body["synced"]) == {"bigbasket", "zepto"}

    # 4. Verify cookie_manager & scrapers dynamically resolve the synced cookies
    invalidate_cache()
    assert "sessionid=bb_secret_cookie" in get_cookie("bigbasket")
    assert "accessToken=z_live_99" in get_cookie("zepto")
    assert get_extra("zepto", "xsrf_token") == "xsrf+tok"

    # 5. GET /sessions masks raw secret values while showing status & preview
    res_after = vault_client.get("/sessions", headers=jwt_headers)
    assert res_after.status_code == 200
    by_plat = {item["platform"]: item for item in res_after.json()}
    assert by_plat["bigbasket"]["has_cookie"] is True
    assert by_plat["bigbasket"]["source"] == "extension"
    assert "bb_secret_cookie" not in by_plat["bigbasket"]["cookie_preview"]

    # 6. Manual PUT + DELETE
    put_res = vault_client.put(
        "/sessions/blinkit",
        headers=jwt_headers,
        json={"cookie_header": "gr_1_accessToken=manual_blinkit"},
    )
    assert put_res.status_code == 200
    assert put_res.json()["source"] == "manual"
    assert get_cookie("blinkit") == "gr_1_accessToken=manual_blinkit"

    del_res = vault_client.delete("/sessions/blinkit", headers=jwt_headers)
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True

    # 7. Rotating sync token invalidates old token
    rot_res = vault_client.post("/sessions/sync-token/rotate", headers=jwt_headers)
    assert rot_res.status_code == 200
    new_token = rot_res.json()["sync_token"]
    assert new_token != sync_token

    old_attempt = vault_client.post(
        "/sessions/sync",
        headers={"X-Sync-Token": sync_token},
        json={"platform": "bigbasket", "cookie_header": "x=y"},
    )
    assert old_attempt.status_code == 401
