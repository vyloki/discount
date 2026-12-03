import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import os
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse

from .auth import get_current_user
from .database import close_db, init_db
from .routes.auth_routes import router as auth_router
from .routes.deals_routes import reclassify_active_deals, router as deals_router
from .routes.errors_routes import router as errors_router
from .routes.history_routes import router as history_router
from .routes.search_routes import router as search_router
from .routes.sessions_routes import router as sessions_router
from .scraper_service import (
    PLATFORM_ALIASES,
    SUPPORTED_SCRAPERS,
    normalize_scraper_key as _normalize_scraper_key,
    run_and_save_platform as _run_and_save_platform,
)

FRONTEND_OUT_DIR = Path(__file__).resolve().parent.parent / "frontend" / "out"
RESERVED_API_PREFIXES = ("/api", "/docs", "/redoc", "/openapi.json", "/health")


def _is_reserved_api_path(path: str) -> bool:
    return any(path == prefix or path.startswith(f"{prefix}/") for prefix in RESERVED_API_PREFIXES)


def _resolve_frontend_file(path: str, accept_header: str) -> tuple[Path, int] | None:
    """Resolve a request path to a static Next.js export file when serving the UI."""
    frontend_root = FRONTEND_OUT_DIR.resolve()
    if not frontend_root.is_dir() or _is_reserved_api_path(path):
        return None

    rel_path = path.strip("/")
    candidate = (frontend_root / rel_path).resolve() if rel_path else frontend_root
    if candidate != frontend_root and not candidate.is_relative_to(frontend_root):
        return None

    # Serve exact non-HTML static assets (JS/CSS chunks, icons, Next.js RSC .txt payloads)
    if rel_path and candidate.is_file() and candidate.suffix != ".html":
        return candidate, 200

    # Serve exported HTML pages only for browser HTML navigation requests
    if "text/html" not in accept_header.lower():
        return None

    html_candidates = (
        [frontend_root / "index.html"]
        if not rel_path
        else [
            frontend_root / rel_path / "index.html",
            frontend_root / f"{rel_path}.html",
            candidate,
        ]
    )
    for html_path in html_candidates:
        resolved_html = html_path.resolve()
        if (
            resolved_html.is_relative_to(frontend_root)
            and resolved_html.is_file()
            and resolved_html.suffix == ".html"
        ):
            return resolved_html, 200

    not_found_html = (frontend_root / "404.html").resolve()
    if not_found_html.is_file():
        return not_found_html, 404
    return None


def _build_cors_origins() -> list[str]:
    origins = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]
    raw = (os.getenv("CORS_ORIGINS") or "").strip()
    if raw:
        for origin in raw.split(","):
            cleaned = origin.strip().rstrip("/")
            if cleaned and cleaned not in origins:
                origins.append(cleaned)
    return origins


_base_cors_regex = (
    (os.getenv("CORS_ORIGIN_REGEX") or "").strip()
    or r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"
)
CORS_ORIGIN_REGEX = rf"(?:{_base_cors_regex})|^chrome-extension://.*$"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database and ensure existing deal categories use current classification rules."""
    await init_db()
    await reclassify_active_deals()
    try:
        yield
    finally:
        await close_db()


app = FastAPI(
    title="Discount Hunter API",
    description="API for tracking grocery deals and discounts",
    version="1.0.0",
    lifespan=lifespan
)


@app.middleware("http")
async def serve_static_frontend(request: Request, call_next):
    """Serve the built Next.js frontend from the same FastAPI instance for UI requests."""
    if request.method in ("GET", "HEAD"):
        match = _resolve_frontend_file(
            request.url.path,
            request.headers.get("accept", ""),
        )
        if match is not None:
            file_path, status_code = match
            return FileResponse(file_path, status_code=status_code)
    return await call_next(request)


# Compress JSON/HTML/asset responses over 500 bytes
app.add_middleware(GZipMiddleware, minimum_size=500)

# CORS for frontend (supports local dev and cloud deployments via CORS_ORIGINS / CORS_ORIGIN_REGEX)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_build_cors_origins(),
    allow_origin_regex=CORS_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

health_router = APIRouter(tags=["Health"])
scrape_router = APIRouter(tags=["Scraper"])


@app.get("/")
async def root():
    return {"message": "Discount Hunter API", "status": "running"}


@health_router.get("/health")
async def health_check():
    return {"status": "healthy", "timestamp": datetime.now(timezone.utc).isoformat()}


# Trigger all scrapers - MUST come BEFORE /scrape/{platform} route
@scrape_router.post("/scrape/all")
async def trigger_all_scrapes(
    threshold: Optional[int] = Query(None, ge=0, le=100),
    max_discount: Optional[int] = Query(None, ge=0, le=100),
    current_user=Depends(get_current_user),
):
    """Trigger all platform scrapers in parallel and save deals to database."""
    scrape_threshold = threshold if threshold is not None else current_user.discount_threshold

    raw_results = await asyncio.gather(
        *[
            _run_and_save_platform(
                platform,
                scrape_threshold,
                current_user,
                max_discount=max_discount,
            )
            for platform in SUPPORTED_SCRAPERS
        ]
    )

    results = []
    total_saved = 0
    for res in raw_results:
        if res.get("success"):
            total_saved += res.get("deals_found", 0)
            results.append({"platform": res["platform"], "deals_found": res["deals_found"], "success": True})
        else:
            results.append({"platform": res["platform"], "error": res.get("error", "Failed"), "success": False})

    return {"results": results, "total_deals_saved": total_saved}


# Scraper integration endpoint - scrape a single platform
@scrape_router.post("/scrape/{platform}")
async def trigger_platform_scrape(
    platform: str,
    threshold: Optional[int] = Query(None, ge=0, le=100),
    max_discount: Optional[int] = Query(None, ge=0, le=100),
    current_user=Depends(get_current_user),
):
    """Trigger scrape for a specific platform and save deals to database"""
    scrape_threshold = threshold if threshold is not None else current_user.discount_threshold
    res = await _run_and_save_platform(
        platform,
        scrape_threshold,
        current_user,
        max_discount=max_discount,
    )

    if res.get("unknown"):
        return {"error": "Unknown platform"}
    if not res.get("success"):
        raise HTTPException(status_code=400, detail=res.get("error", "Scrape failed"))

    return {
        "platform": res["platform"],
        "deals_found": res["deals_found"],
        "total_scraped": res["total_scraped"],
    }


# Expose API both at /api/* (used by same-origin frontend) and at root /* (for backward compatibility/tests)
for _api_prefix in ("", "/api"):
    app.include_router(health_router, prefix=_api_prefix)
    app.include_router(auth_router, prefix=f"{_api_prefix}/auth")
    app.include_router(deals_router, prefix=f"{_api_prefix}/deals")
    app.include_router(history_router, prefix=f"{_api_prefix}/history")
    app.include_router(errors_router, prefix=f"{_api_prefix}/errors")
    app.include_router(search_router, prefix=f"{_api_prefix}/search")
    app.include_router(sessions_router, prefix=f"{_api_prefix}/sessions")
    app.include_router(scrape_router, prefix=_api_prefix)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int((os.getenv("PORT") or "").strip() or "8000"))