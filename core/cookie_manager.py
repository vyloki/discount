"""Unified cookie & session vault with MongoDB persistence, Fernet encryption, and .env fallback."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import threading
import time
from typing import Any, Optional
from urllib.parse import unquote

from cryptography.fernet import Fernet, InvalidToken
from dotenv import dotenv_values
from pymongo import MongoClient

_ENC_PREFIX = "enc:v1:"
_CACHE_TTL_SECONDS = 30.0
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_ENV_FILE = _PROJECT_ROOT / ".env"

_lock = threading.RLock()
_session_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_sync_clients: dict[str, MongoClient] = {}


@dataclass(frozen=True)
class PlatformSpec:
    key: str
    display_name: str
    env_cookie: str
    extra_env_keys: dict[str, str]
    domains: tuple[str, ...]
    optional_cookie: bool = False


PLATFORM_SPECS: dict[str, PlatformSpec] = {
    "bigbasket": PlatformSpec(
        key="bigbasket",
        display_name="BigBasket",
        env_cookie="BB_COOKIE",
        extra_env_keys={},
        domains=(".bigbasket.com", "www.bigbasket.com", "bigbasket.com"),
        optional_cookie=False,
    ),
    "zepto": PlatformSpec(
        key="zepto",
        display_name="Zepto",
        env_cookie="ZEPTO_COOKIE",
        extra_env_keys={
            "xsrf_token": "ZEPTO_XSRF_TOKEN",
            "csrf_secret": "ZEPTO_CSRF_SECRET",
            "store_id": "ZEPTO_STORE_ID",
            "session_id": "ZEPTO_SESSION_ID",
        },
        domains=(".zepto.com", "www.zepto.com", "zepto.com", ".zeptonow.com", "www.zeptonow.com"),
        optional_cookie=False,
    ),
    "blinkit": PlatformSpec(
        key="blinkit",
        display_name="Blinkit",
        env_cookie="BLINKIT_COOKIE",
        extra_env_keys={
            "auth_key": "BLINKIT_AUTH_KEY",
            "device_id": "BLINKIT_DEVICE_ID",
        },
        domains=(".blinkit.com", "blinkit.com", "www.blinkit.com"),
        optional_cookie=False,
    ),
    "instamart": PlatformSpec(
        key="instamart",
        display_name="Swiggy Instamart",
        env_cookie="INSTAMART_COOKIE",
        extra_env_keys={
            "store_id": "INSTAMART_STORE_ID",
            "device_id": "INSTAMART_DEVICE_ID",
            "matcher": "INSTAMART_MATCHER",
        },
        domains=(".swiggy.com", "www.swiggy.com", "swiggy.com"),
        optional_cookie=True,
    ),
    "amazon": PlatformSpec(
        key="amazon",
        display_name="Amazon Fresh",
        env_cookie="AMAZON_COOKIE",
        extra_env_keys={
            "alm_brand_id": "AMAZON_ALM_BRAND_ID",
        },
        domains=(".amazon.in", "www.amazon.in", "amazon.in"),
        optional_cookie=True,
    ),
    "flipkart_minutes": PlatformSpec(
        key="flipkart_minutes",
        display_name="Flipkart Minutes",
        env_cookie="FLIPKART_COOKIE",
        extra_env_keys={},
        domains=(".flipkart.com", "www.flipkart.com", "flipkart.com"),
        optional_cookie=True,
    ),
}

PLATFORM_ALIASES: dict[str, str] = {
    "bb": "bigbasket",
    "big_basket": "bigbasket",
    "swiggy": "instamart",
    "swiggy_instamart": "instamart",
    "swiggy-instamart": "instamart",
    "flipkart": "flipkart_minutes",
    "flipkart-minutes": "flipkart_minutes",
    "flipkart minutes": "flipkart_minutes",
    "amazon_fresh": "amazon",
    "amazon-fresh": "amazon",
    "amazon fresh": "amazon",
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def normalize_platform(platform: str) -> str:
    key = platform.strip().lower().replace("-", "_").replace(" ", "_")
    return PLATFORM_ALIASES.get(key, key)


def _get_fernet() -> Fernet:
    raw_secret = (
        os.getenv("COOKIE_ENCRYPTION_KEY")
        or os.getenv("SECRET_KEY")
        or "your-super-secret-key-change-in-production"
    ).strip()
    digest = hashlib.sha256(raw_secret.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plaintext: str) -> str:
    cleaned = (plaintext or "").strip()
    if not cleaned:
        return ""
    if cleaned.startswith(_ENC_PREFIX):
        return cleaned
    token = _get_fernet().encrypt(cleaned.encode("utf-8")).decode("ascii")
    return f"{_ENC_PREFIX}{token}"


def decrypt_secret(value: str) -> str:
    raw = (value or "").strip()
    if not raw:
        return ""
    if not raw.startswith(_ENC_PREFIX):
        return raw
    token = raw[len(_ENC_PREFIX):]
    try:
        return _get_fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, Exception):
        return ""


def parse_cookie_header(cookie_header: str) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for part in (cookie_header or "").split(";"):
        part = part.strip()
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        k = k.strip()
        if k:
            parsed[k] = v.strip()
    return parsed


def cookies_list_to_header(cookies: list[dict[str, Any]]) -> str:
    ordered: dict[str, str] = {}
    for item in cookies or []:
        name = str(item.get("name") or "").strip()
        value = str(item.get("value") or "").strip()
        if name:
            ordered[name] = value
    return "; ".join(f"{k}={v}" for k, v in ordered.items())


def extract_extra_from_cookie(
    platform: str,
    cookie_header: str,
    existing_extra: dict[str, Any] | None = None,
    prefer_cookie: bool = False,
) -> dict[str, str]:
    norm = normalize_platform(platform)
    cleaned: dict[str, str] = {}
    for k, v in (existing_extra or {}).items():
        if v is not None and str(v).strip():
            cleaned[str(k).strip()] = str(v).strip()

    if norm == "zepto" and cookie_header:
        kv = parse_cookie_header(cookie_header)
        if kv.get("XSRF-TOKEN") and (prefer_cookie or not cleaned.get("xsrf_token")):
            cleaned["xsrf_token"] = unquote(kv["XSRF-TOKEN"])
        if kv.get("csrfSecret") and (prefer_cookie or not cleaned.get("csrf_secret")):
            cleaned["csrf_secret"] = kv["csrfSecret"]
        if kv.get("session_id") and (prefer_cookie or not cleaned.get("session_id")):
            cleaned["session_id"] = kv["session_id"]

    return cleaned


def _read_env_map() -> dict[str, str]:
    if os.getenv("PYTEST_CURRENT_TEST"):
        return {}
    values: dict[str, str] = {}
    if _ENV_FILE.is_file():
        try:
            for k, v in dotenv_values(_ENV_FILE).items():
                if k and v is not None:
                    values[k] = str(v)
        except Exception:
            pass
    return values


def _get_sync_mongo_db():
    """Return a sync PyMongo database if MongoDB is configured and reachable; otherwise None."""
    try:
        from backend.database import build_mongo_config

        uri, db_name, client_kwargs = build_mongo_config()
    except Exception:
        return None

    kwargs = dict(client_kwargs)
    kwargs["serverSelectionTimeoutMS"] = min(int(kwargs.get("serverSelectionTimeoutMS", 3000)), 3000)

    with _lock:
        client = _sync_clients.get(uri)
        if client is None:
            client = MongoClient(uri, **kwargs)
            _sync_clients[uri] = client
    return client[db_name]


def invalidate_cache(platform: str | None = None) -> None:
    with _lock:
        if platform is None:
            _session_cache.clear()
        else:
            _session_cache.pop(normalize_platform(platform), None)


def update_cache(platform: str, session_data: dict[str, Any]) -> None:
    norm = normalize_platform(platform)
    with _lock:
        _session_cache[norm] = (time.monotonic(), dict(session_data))


def _load_from_env(spec: PlatformSpec) -> dict[str, Any]:
    env_file_map = _read_env_map()

    def _env(key: str) -> str:
        return (os.getenv(key) or env_file_map.get(key) or "").strip()

    cookie_header = _env(spec.env_cookie)
    extra: dict[str, str] = {}
    for extra_key, env_key in spec.extra_env_keys.items():
        val = _env(env_key)
        if val:
            extra[extra_key] = val

    extra = extract_extra_from_cookie(spec.key, cookie_header, extra, prefer_cookie=True)
    return {
        "platform": spec.key,
        "cookie_header": cookie_header,
        "extra": extra,
        "status": "unknown" if cookie_header else ("optional" if spec.optional_cookie else "missing"),
        "source": "env" if cookie_header else "none",
        "updated_at": None,
        "last_validated_at": None,
        "last_error": None,
    }


def _decode_mongo_doc(doc: dict[str, Any]) -> dict[str, Any]:
    raw_extra = doc.get("extra") or {}
    extra: dict[str, str] = {}
    for k, v in raw_extra.items():
        dec = decrypt_secret(str(v))
        if dec:
            extra[str(k)] = dec
    cookie_header = decrypt_secret(str(doc.get("cookie_encrypted") or ""))
    extra = extract_extra_from_cookie(str(doc.get("platform") or ""), cookie_header, extra)
    return {
        "platform": str(doc.get("platform") or ""),
        "cookie_header": cookie_header,
        "extra": extra,
        "status": str(doc.get("status") or ("unknown" if cookie_header else "missing")),
        "source": str(doc.get("source") or "database"),
        "updated_at": doc.get("updated_at"),
        "last_validated_at": doc.get("last_validated_at"),
        "last_error": doc.get("last_error"),
    }


def get_platform_session(
    platform: str,
    *,
    fallback_cookie: str = "",
    fallback_extra: dict[str, str] | None = None,
    bypass_cache: bool = False,
) -> dict[str, Any]:
    """
    Resolve the latest session credentials for `platform`.
    Priority: in-memory cache -> MongoDB platform_sessions -> .env/os.getenv -> explicit fallback.
    """
    norm = normalize_platform(platform)
    spec = PLATFORM_SPECS.get(norm)
    if spec is None:
        return {
            "platform": norm,
            "cookie_header": fallback_cookie.strip(),
            "extra": dict(fallback_extra or {}),
            "status": "unknown",
            "source": "fallback",
            "updated_at": None,
            "last_validated_at": None,
            "last_error": None,
        }

    if not bypass_cache:
        with _lock:
            cached = _session_cache.get(norm)
            if cached is not None:
                ts, data = cached
                if (time.monotonic() - ts) < _CACHE_TTL_SECONDS:
                    if data.get("cookie_header") or not fallback_cookie:
                        return dict(data)

    db_data: Optional[dict[str, Any]] = None
    db = _get_sync_mongo_db()
    if db is not None:
        try:
            doc = db["platform_sessions"].find_one({"platform": norm})
            if doc:
                db_data = _decode_mongo_doc(doc)
        except Exception:
            db_data = None

    if db_data and db_data.get("cookie_header"):
        update_cache(norm, db_data)
        return db_data

    env_data = _load_from_env(spec)
    if env_data.get("cookie_header"):
        update_cache(norm, env_data)
        return env_data

    fb_cookie = (fallback_cookie or "").strip()
    if fb_cookie or fallback_extra:
        fb_extra = extract_extra_from_cookie(norm, fb_cookie, fallback_extra)
        fb_data = {
            "platform": norm,
            "cookie_header": fb_cookie,
            "extra": fb_extra,
            "status": "unknown" if fb_cookie else ("optional" if spec.optional_cookie else "missing"),
            "source": "fallback" if fb_cookie else "none",
            "updated_at": None,
            "last_validated_at": None,
            "last_error": None,
        }
        return fb_data

    if db_data is not None:
        update_cache(norm, db_data)
        return db_data

    update_cache(norm, env_data)
    return env_data


def get_cookie(platform: str, fallback: str = "") -> str:
    return str(get_platform_session(platform, fallback_cookie=fallback).get("cookie_header") or "").strip()


def get_extra(platform: str, key: str, default: str = "") -> str:
    session = get_platform_session(platform)
    val = (session.get("extra") or {}).get(key)
    if val is not None and str(val).strip():
        return str(val).strip()

    spec = PLATFORM_SPECS.get(normalize_platform(platform))
    if spec and key in spec.extra_env_keys:
        env_key = spec.extra_env_keys[key]
        env_val = (os.getenv(env_key) or _read_env_map().get(env_key) or "").strip()
        if env_val:
            return env_val
    return default


def get_location_config(
    default_pincode: str = "500084",
    default_lat: str = "17.4699",
    default_lng: str = "78.3578",
) -> tuple[str, str, str]:
    env_map = _read_env_map()
    pincode = (os.getenv("PINCODE") or env_map.get("PINCODE") or default_pincode).strip() or default_pincode
    lat = (os.getenv("LAT") or env_map.get("LAT") or default_lat).strip() or default_lat
    lng = (os.getenv("LNG") or env_map.get("LNG") or default_lng).strip() or default_lng
    return pincode, lat, lng


def _write_env_updates(updates: dict[str, str]) -> None:
    if not _ENV_FILE.is_file():
        return
    import re as _re

    try:
        content = _ENV_FILE.read_text(encoding="utf-8")
        for key, value in updates.items():
            pattern = rf"^{_re.escape(key)}=.*$"
            replacement = f"{key}={value}"
            new_content = _re.sub(pattern, replacement, content, flags=_re.MULTILINE)
            if new_content == content:
                if content and not content.endswith("\n"):
                    content += "\n"
                content += f"{key}={value}\n"
            else:
                content = new_content
        _ENV_FILE.write_text(content, encoding="utf-8")
    except Exception:
        pass


def persist_refreshed_session(
    platform: str,
    cookie_header: str,
    *,
    extra: dict[str, str] | None = None,
    source: str = "auto_refresh",
    status: str = "valid",
    write_env: bool = True,
) -> dict[str, Any]:
    """Persist refreshed session cookies to MongoDB (if configured), memory cache, and optional local .env."""
    norm = normalize_platform(platform)
    spec = PLATFORM_SPECS.get(norm)
    cleaned_cookie = (cookie_header or "").strip()
    merged_extra = extract_extra_from_cookie(norm, cleaned_cookie, extra)
    now = utc_now()

    payload = {
        "platform": norm,
        "cookie_header": cleaned_cookie,
        "extra": merged_extra,
        "status": status,
        "source": source,
        "updated_at": now,
        "last_validated_at": now if status == "valid" else None,
        "last_error": None,
    }

    db = _get_sync_mongo_db()
    if db is not None:
        try:
            encrypted_extra = {k: encrypt_secret(v) for k, v in merged_extra.items() if v}
            db["platform_sessions"].update_one(
                {"platform": norm},
                {
                    "$set": {
                        "platform": norm,
                        "cookie_encrypted": encrypt_secret(cleaned_cookie),
                        "extra": encrypted_extra,
                        "status": status,
                        "source": source,
                        "updated_at": now,
                        "last_error": None,
                        **({"last_validated_at": now} if status == "valid" else {}),
                    },
                    "$setOnInsert": {"created_at": now},
                },
                upsert=True,
            )
        except Exception:
            pass

    if write_env and spec is not None and cleaned_cookie:
        env_updates = {spec.env_cookie: cleaned_cookie}
        for extra_key, env_key in spec.extra_env_keys.items():
            if merged_extra.get(extra_key):
                env_updates[env_key] = merged_extra[extra_key]
        _write_env_updates(env_updates)

    update_cache(norm, payload)
    return payload


def mark_session_status_sync(platform: str, status: str, error: str | None = None) -> None:
    """Update status/error for a platform session in cache and MongoDB."""
    norm = normalize_platform(platform)
    now = utc_now()

    with _lock:
        cached = _session_cache.get(norm)
        if cached is not None:
            _, data = cached
            updated = dict(data)
            updated["status"] = status
            updated["last_validated_at"] = now
            updated["last_error"] = error
            _session_cache[norm] = (time.monotonic(), updated)

    db = _get_sync_mongo_db()
    if db is not None:
        try:
            db["platform_sessions"].update_one(
                {"platform": norm},
                {
                    "$set": {
                        "platform": norm,
                        "status": status,
                        "last_validated_at": now,
                        "last_error": error,
                    },
                    "$setOnInsert": {
                        "cookie_encrypted": "",
                        "extra": {},
                        "source": "none",
                        "created_at": now,
                        "updated_at": None,
                    },
                },
                upsert=True,
            )
        except Exception:
            pass


def classify_cookie_error(exc_or_msg: Exception | str) -> bool:
    """Return True if an exception or error message indicates expired/missing/challenged cookies."""
    msg = str(exc_or_msg).lower()
    markers = (
        "cookie",
        "401",
        "403",
        "expired",
        "invalid",
        "cloudflare",
        "captcha",
        "sign-in",
        "sign in",
        "rate limited",
        "429",
        "aws waf",
        "session",
    )
    return any(m in msg for m in markers)
