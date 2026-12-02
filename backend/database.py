"""Hosted MongoDB async connection management and store provider (no SQL/local fallbacks)."""

import asyncio
import os
from typing import Any
from urllib.parse import parse_qsl, quote_plus, unquote, urlsplit
import weakref

import certifi
from dotenv import load_dotenv
from pymongo import AsyncMongoClient

# Load .env when running FastAPI/uvicorn directly without overriding explicit env vars
load_dotenv(override=False)

DEFAULT_MONGO_DB = "discount_hunter"
HOSTED_MONGODB_URL = (
    "mongodb+srv://vyloki2008_db_user:<db_password>@cluster0.hnxq3ai.mongodb.net/"
    "discount_hunter?retryWrites=true&w=majority"
)

_MONGO_PLACEHOLDERS = ("<db_password>", "<password>")


def get_raw_database_url(raw_url: str | None = None) -> str:
    """Resolve the MongoDB connection URI, defaulting to the hosted Atlas cluster."""
    if raw_url is not None:
        cleaned = raw_url.strip()
        if not cleaned:
            raise ValueError("Database URL cannot be empty; MongoDB connection URI is required.")
        return cleaned

    env_url = (
        os.getenv("DATABASE_URL")
        or os.getenv("MONGODB_URI")
        or os.getenv("MONGO_URI")
        or ""
    ).strip()
    return env_url or HOSTED_MONGODB_URL


def is_mongo_url(raw_url: str | None = None) -> bool:
    """Return True if the URL uses mongodb+srv:// or mongodb://."""
    if raw_url is not None and not raw_url.strip():
        return False
    url = get_raw_database_url(raw_url).lower()
    return url.startswith("mongodb://") or url.startswith("mongodb+srv://")


def build_mongo_config(
    raw_url: str | None = None,
    db_name: str | None = None,
) -> tuple[str, str, dict[str, Any]]:
    """
    Validate and normalize the hosted MongoDB connection URI, database name, and client options.
    Rejects non-MongoDB URLs (no SQLite/PostgreSQL fallbacks).
    """
    url = get_raw_database_url(raw_url)
    lower_url = url.lower()

    if not (lower_url.startswith("mongodb+srv://") or lower_url.startswith("mongodb://")):
        raise ValueError(
            "Only MongoDB (mongodb+srv://) is supported; SQLite/PostgreSQL fallbacks are disabled."
        )

    allow_local = (os.getenv("ALLOW_LOCAL_MONGODB") or "").strip().lower() in ("1", "true", "yes")
    if lower_url.startswith("mongodb://") and not allow_local:
        raise ValueError(
            "Hosted MongoDB Atlas (mongodb+srv://) is required; local mongodb:// fallback is disabled."
        )

    for placeholder in _MONGO_PLACEHOLDERS:
        if placeholder in url:
            env_pw = (os.getenv("MONGODB_PASSWORD") or "").strip()
            if env_pw:
                url = url.replace(placeholder, quote_plus(env_pw))
            else:
                raise ValueError(
                    f"MongoDB connection string still contains placeholder '{placeholder}'. "
                    "Replace it in .env with your MongoDB Atlas database password "
                    "(or set MONGODB_PASSWORD)."
                )

    parts = urlsplit(url)
    path_db = unquote(parts.path.lstrip("/").split("/", 1)[0]).strip()
    resolved_db = (
        (db_name or os.getenv("MONGODB_DB") or path_db or DEFAULT_MONGO_DB).strip()
    )

    query_pairs = parse_qsl(parts.query, keep_blank_values=True)
    lower_query = {k.lower(): v for k, v in query_pairs}

    client_kwargs: dict[str, Any] = {"tz_aware": True}
    if "serverselectiontimeoutms" not in lower_query:
        client_kwargs["serverSelectionTimeoutMS"] = 10000

    uses_tls = (
        parts.scheme.lower() == "mongodb+srv"
        or lower_query.get("tls", "").lower() == "true"
        or lower_query.get("ssl", "").lower() == "true"
    )
    if (
        uses_tls
        and "tlscafile" not in lower_query
        and "tlsallowinvalidcertificates" not in lower_query
    ):
        client_kwargs["tlsCAFile"] = certifi.where()

    return url, resolved_db, client_kwargs


# Loop-keyed AsyncMongoClient cache: uri -> WeakKeyDictionary[loop, client]
_mongo_clients: dict[str, weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, AsyncMongoClient]] = {}
_store_cache: dict[tuple[str, str], Any] = {}


def get_mongo_client(raw_url: str | None = None) -> AsyncMongoClient:
    """Return an AsyncMongoClient bound to the currently running event loop."""
    uri, _, client_kwargs = build_mongo_config(raw_url)
    loop = asyncio.get_running_loop()
    loop_map = _mongo_clients.setdefault(uri, weakref.WeakKeyDictionary())
    client = loop_map.get(loop)
    if client is None:
        client = AsyncMongoClient(uri, **client_kwargs)
        loop_map[loop] = client
    return client


def get_mongo_db(raw_url: str | None = None, db_name: str | None = None):
    """Return the configured AsyncDatabase for the active running event loop."""
    uri, resolved_db, _ = build_mongo_config(raw_url, db_name=db_name)
    client = get_mongo_client(uri)
    return client[resolved_db]


async def close_mongo_clients() -> None:
    """Close cached AsyncMongoClient instances bound to the current event loop."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return

    for loop_map in list(_mongo_clients.values()):
        client = loop_map.pop(loop, None)
        if client is not None:
            await client.close()


def get_store():
    """Return the MongoStore for the configured hosted MongoDB connection."""
    from .db_store import MongoStore

    raw_url = get_raw_database_url()
    db_override = (os.getenv("MONGODB_DB") or "").strip()
    cache_key = (raw_url, db_override)
    store = _store_cache.get(cache_key)
    if store is None:
        # Validate URL upfront so invalid schemes fail fast
        lower_url = raw_url.lower()
        if not (lower_url.startswith("mongodb+srv://") or lower_url.startswith("mongodb://")):
            raise ValueError(
                "Only MongoDB (mongodb+srv://) is supported; SQLite/PostgreSQL fallbacks are disabled."
            )
        store = MongoStore(raw_url=raw_url, db_name=db_override or None)
        _store_cache[cache_key] = store
    return store


async def init_db() -> None:
    """Initialize MongoDB collections and indexes."""
    await get_store().init_db()


async def close_db() -> None:
    """Close active MongoDB connections cleanly."""
    await close_mongo_clients()
