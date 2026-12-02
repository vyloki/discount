import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import os
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from .auth import get_current_user
from .database import close_db, init_db
from .routes.auth_routes import router as auth_router
from .routes.deals_routes import reclassify_active_deals, router as deals_router
from .routes.errors_routes import router as errors_router
from .routes.history_routes import router as history_router
from .routes.search_routes import router as search_router
from .scraper_service import (
    PLATFORM_ALIASES,
    SUPPORTED_SCRAPERS,
    normalize_scraper_key as _normalize_scraper_key,
    run_and_save_platform as _run_and_save_platform,
)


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


CORS_ORIGIN_REGEX = (
    (os.getenv("CORS_ORIGIN_REGEX") or "").strip()
    or r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"
)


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

# Compress JSON responses over 500 bytes (cuts /deals/, /search/, /history/, /errors/ wire size ~70-80%)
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

# Include routers
app.include_router(auth_router, prefix="/auth")
app.include_router(deals_router, prefix="/deals")
app.include_router(history_router, prefix="/history")
app.include_router(errors_router, prefix="/errors")
app.include_router(search_router, prefix="/search")


@app.get("/")
async def root():
    return {"message": "Discount Hunter API", "status": "running"}


@app.get("/health")
async def health_check():
    return {"status": "healthy", "timestamp": datetime.now(timezone.utc).isoformat()}


# Trigger all scrapers - MUST come BEFORE /scrape/{platform} route
@app.post("/scrape/all")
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
@app.post("/scrape/{platform}")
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


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int((os.getenv("PORT") or "").strip() or "8000"))