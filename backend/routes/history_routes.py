from fastapi import APIRouter, Depends, Query

from ..database import get_store
from ..auth import get_current_user
from ..schemas import ScanHistoryResponse

router = APIRouter(tags=["History"])


@router.get("", response_model=list[ScanHistoryResponse])
@router.get("/", response_model=list[ScanHistoryResponse])
async def get_scan_history(
    limit: int = Query(50, ge=1, le=100),
    platform: str = None,
    current_user=Depends(get_current_user),
    store=Depends(get_store),
):
    """Get scan history"""
    history = await store.list_scan_history(
        user_id=current_user.id,
        limit=limit,
        platform=platform,
    )
    return [ScanHistoryResponse.model_validate(h) for h in history]


@router.post("/trigger")
async def trigger_scan(
    platform: str = None,
    current_user=Depends(get_current_user),
    store=Depends(get_store),
):
    """Trigger a manual scan"""
    platforms = [platform] if platform else [
        "bigbasket",
        "zepto",
        "blinkit",
        "instamart",
        "amazon",
        "flipkart_minutes",
    ]

    scan_ids = await store.create_pending_scans(
        user_id=current_user.id,
        platforms=platforms,
    )
    return {"message": "Scan triggered", "scans": scan_ids}
