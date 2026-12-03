"""Routes for managing centralized platform cookies and Chrome extension sync."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from core.cookie_manager import (
    PLATFORM_SPECS,
    _load_from_env,
    cookies_list_to_header,
    get_platform_session,
    mark_session_status_sync,
    normalize_platform,
    parse_cookie_header,
)

from ..auth import get_current_user, get_sync_user
from ..database import get_store
from ..schemas import (
    PlatformSessionResponse,
    PlatformSessionUpdateRequest,
    SessionsSyncRequest,
    SyncTokenResponse,
)

router = APIRouter(tags=["Sessions"])


def _mask_cookie_preview(cookie_header: str) -> str:
    cleaned = (cookie_header or "").strip()
    if not cleaned:
        return ""
    keys = list(parse_cookie_header(cleaned).keys())
    if keys:
        shown = ", ".join(keys[:4])
        suffix = f" (+{len(keys) - 4} more)" if len(keys) > 4 else ""
        return f"{shown}{suffix}"
    return f"{len(cleaned)} chars"


def _serialize_session(spec_key: str, session: dict[str, Any]) -> PlatformSessionResponse:
    spec = PLATFORM_SPECS[spec_key]
    cookie_header = str(session.get("cookie_header") or "").strip()
    has_cookie = bool(cookie_header)
    status = str(session.get("status") or ("unknown" if has_cookie else ("optional" if spec.optional_cookie else "missing")))
    if not has_cookie and status == "valid":
        status = "optional" if spec.optional_cookie else "missing"

    return PlatformSessionResponse(
        platform=spec.key,
        display_name=spec.display_name,
        has_cookie=has_cookie,
        cookie_length=len(cookie_header),
        cookie_preview=_mask_cookie_preview(cookie_header),
        status=status,
        source=str(session.get("source") or ("none" if not has_cookie else "database")),
        optional_cookie=spec.optional_cookie,
        domains=list(spec.domains),
        extra_keys=sorted(list((session.get("extra") or {}).keys())),
        updated_at=session.get("updated_at"),
        last_validated_at=session.get("last_validated_at"),
        last_error=session.get("last_error"),
    )


def _validate_single_platform_sync(platform_key: str) -> dict[str, Any]:
    """Run live validation for one platform using current vault credentials."""
    norm = normalize_platform(platform_key)
    spec = PLATFORM_SPECS.get(norm)
    if spec is None:
        raise ValueError(f"Unknown platform: {platform_key}")

    session = get_platform_session(norm, bypass_cache=True)
    has_cookie = bool((session.get("cookie_header") or "").strip())

    if not has_cookie and not spec.optional_cookie:
        msg = f"{spec.env_cookie} is missing — sync from Chrome extension or paste cookie."
        mark_session_status_sync(norm, "missing", error=msg)
        return {"platform": norm, "display_name": spec.display_name, "valid": False, "status": "missing", "message": msg}

    try:
        ok = False
        if norm == "bigbasket":
            from scrapers.bigbasket import create_session, validate_cookie

            with create_session() as client:
                ok = bool(validate_cookie(client))
        elif norm == "zepto":
            from scrapers.zepto import create_session, validate_session

            with create_session() as client:
                ok = bool(validate_session(client))
        elif norm == "blinkit":
            from scrapers.blinkit import validate_session

            ok = bool(validate_session())
        elif norm == "instamart":
            from scrapers.instamart import validate_session

            ok = bool(validate_session())
        elif norm == "amazon":
            if not has_cookie:
                mark_session_status_sync(norm, "optional", error=None)
                return {
                    "platform": norm,
                    "display_name": spec.display_name,
                    "valid": True,
                    "status": "optional",
                    "message": "Guest grocery mode active (sync AMAZON_COOKIE for Amazon Fresh/Now).",
                }
            from scrapers.amazon import validate_session

            ok = bool(validate_session())
        elif norm == "flipkart_minutes":
            from scrapers.flipkart_minutes import validate_session

            try:
                ok = bool(validate_session())
            except Exception as fk_exc:
                err_txt = str(fk_exc)
                if "executable" in err_txt.lower() or "playwright" in err_txt.lower():
                    status = "unknown" if has_cookie else "optional"
                    msg = "Chromium binary not available in this server runtime; cookie stored for worker execution."
                    mark_session_status_sync(norm, status, error=None)
                    return {
                        "platform": norm,
                        "display_name": spec.display_name,
                        "valid": has_cookie,
                        "status": status,
                        "message": msg,
                    }
                raise

        if ok:
            mark_session_status_sync(norm, "valid", error=None)
            return {
                "platform": norm,
                "display_name": spec.display_name,
                "valid": True,
                "status": "valid",
                "message": "Session verified and active.",
            }

        msg = f"{spec.display_name} session is invalid or expired. Re-sync from Chrome."
        mark_session_status_sync(norm, "expired", error=msg)
        return {
            "platform": norm,
            "display_name": spec.display_name,
            "valid": False,
            "status": "expired",
            "message": msg,
        }
    except Exception as exc:
        err_msg = str(exc)
        mark_session_status_sync(norm, "expired", error=err_msg)
        return {
            "platform": norm,
            "display_name": spec.display_name,
            "valid": False,
            "status": "expired",
            "message": err_msg,
        }


@router.get("", response_model=list[PlatformSessionResponse])
async def list_sessions(current_user=Depends(get_current_user)):
    """List current cookie vault status for all supported platforms (secrets masked)."""
    store = get_store()
    db_sessions = await store.list_platform_sessions()

    items: list[PlatformSessionResponse] = []
    for key in PLATFORM_SPECS:
        if key in db_sessions and db_sessions[key].get("cookie_header"):
            session_data = db_sessions[key]
        else:
            env_data = _load_from_env(PLATFORM_SPECS[key])
            if env_data.get("cookie_header"):
                session_data = env_data
            elif key in db_sessions:
                session_data = db_sessions[key]
            else:
                session_data = env_data
        items.append(_serialize_session(key, session_data))
    return items


def _external_sync_endpoint(request: Request) -> str:
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "https").split(",")[0].strip()
    host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc).split(",")[0].strip()
    if host:
        return f"{proto}://{host}/api/sessions/sync"
    return f"{str(request.base_url).rstrip('/')}/api/sessions/sync"


@router.get("/sync-token", response_model=SyncTokenResponse)
async def get_sync_token(request: Request, current_user=Depends(get_current_user)):
    """Get or create the persistent extension sync token for the current user."""
    store = get_store()
    token = await store.get_or_create_sync_token(current_user.id)
    return SyncTokenResponse(
        sync_token=token,
        sync_endpoint=_external_sync_endpoint(request),
    )


@router.post("/sync-token/rotate", response_model=SyncTokenResponse)
async def rotate_sync_token(request: Request, current_user=Depends(get_current_user)):
    """Rotate the persistent extension sync token."""
    store = get_store()
    token = await store.rotate_sync_token(current_user.id)
    return SyncTokenResponse(
        sync_token=token,
        sync_endpoint=_external_sync_endpoint(request),
    )


@router.post("/sync")
async def sync_sessions(payload: SessionsSyncRequest, current_user=Depends(get_sync_user)):
    """
    Upsert cookies for one or multiple platforms from Chrome Extension or sync CLI.
    Accepts either standard JWT auth or persistent X-Sync-Token.
    """
    store = get_store()
    incoming = list(payload.sessions or [])
    if payload.platform:
        incoming.append(
            {
                "platform": payload.platform,
                "cookie_header": payload.cookie_header,
                "cookies": [c.model_dump() for c in (payload.cookies or [])],
                "extra": payload.extra,
            }
        )

    synced: list[str] = []
    skipped: list[dict[str, str]] = []

    for entry in incoming:
        raw_platform = entry.platform if hasattr(entry, "platform") else entry["platform"]
        norm = normalize_platform(raw_platform)
        if norm not in PLATFORM_SPECS:
            skipped.append({"platform": str(raw_platform), "reason": "Unknown platform"})
            continue

        raw_header = entry.cookie_header if hasattr(entry, "cookie_header") else entry.get("cookie_header")
        raw_cookies = entry.cookies if hasattr(entry, "cookies") else entry.get("cookies")
        raw_extra = entry.extra if hasattr(entry, "extra") else entry.get("extra")

        cookie_header = (raw_header or "").strip()
        if not cookie_header and raw_cookies:
            cookie_dicts = [
                c.model_dump() if hasattr(c, "model_dump") else dict(c)
                for c in raw_cookies
            ]
            cookie_header = cookies_list_to_header(cookie_dicts)

        if not cookie_header:
            skipped.append({"platform": norm, "reason": "Empty cookies"})
            continue

        await store.upsert_platform_session(
            platform=norm,
            cookie_header=cookie_header,
            extra=raw_extra,
            source=payload.source or "extension",
            status="unknown",
            updated_by_user_id=current_user.id,
        )
        synced.append(norm)

    validation_results: list[dict[str, Any]] = []
    if payload.validate_after_sync and synced:
        validation_results = await asyncio.gather(
            *[asyncio.to_thread(_validate_single_platform_sync, p) for p in synced]
        )

    return {
        "synced": synced,
        "skipped": skipped,
        "validation": validation_results,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


@router.put("/{platform}", response_model=PlatformSessionResponse)
async def update_platform_session(
    platform: str,
    payload: PlatformSessionUpdateRequest,
    current_user=Depends(get_current_user),
):
    """Manually save or update a platform's cookie header from the dashboard Settings UI."""
    norm = normalize_platform(platform)
    if norm not in PLATFORM_SPECS:
        raise HTTPException(status_code=404, detail=f"Unknown platform: {platform}")

    cleaned_cookie = (payload.cookie_header or "").strip()
    if not cleaned_cookie:
        raise HTTPException(status_code=400, detail="Cookie header cannot be empty")

    store = get_store()
    saved = await store.upsert_platform_session(
        platform=norm,
        cookie_header=cleaned_cookie,
        extra=payload.extra,
        source="manual",
        status="unknown",
        updated_by_user_id=current_user.id,
    )

    if payload.validate_after_save:
        await asyncio.to_thread(_validate_single_platform_sync, norm)
        saved = get_platform_session(norm, bypass_cache=True)

    return _serialize_session(norm, saved)


@router.delete("/{platform}")
async def delete_platform_session(platform: str, current_user=Depends(get_current_user)):
    """Remove stored MongoDB cookies for a platform."""
    norm = normalize_platform(platform)
    if norm not in PLATFORM_SPECS:
        raise HTTPException(status_code=404, detail=f"Unknown platform: {platform}")

    deleted = await get_store().delete_platform_session(norm)
    return {"platform": norm, "deleted": deleted}


@router.post("/validate")
async def validate_all_sessions(
    platform: Optional[str] = Query(default=None),
    current_user=Depends(get_current_user),
):
    """Validate one or all platform sessions against live endpoints."""
    if platform:
        norm = normalize_platform(platform)
        if norm not in PLATFORM_SPECS:
            raise HTTPException(status_code=404, detail=f"Unknown platform: {platform}")
        result = await asyncio.to_thread(_validate_single_platform_sync, norm)
        return {"results": [result]}

    results = await asyncio.gather(
        *[asyncio.to_thread(_validate_single_platform_sync, key) for key in PLATFORM_SPECS]
    )
    return {"results": results}


@router.post("/{platform}/validate")
async def validate_platform_session(platform: str, current_user=Depends(get_current_user)):
    """Validate a single platform session against its live storefront."""
    norm = normalize_platform(platform)
    if norm not in PLATFORM_SPECS:
        raise HTTPException(status_code=404, detail=f"Unknown platform: {platform}")
    return await asyncio.to_thread(_validate_single_platform_sync, norm)
