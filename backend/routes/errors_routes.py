from fastapi import APIRouter, Depends, Query

from ..database import get_store
from ..auth import get_current_user
from ..schemas import ErrorLogResponse

router = APIRouter(tags=["Errors"])


@router.get("", response_model=list[ErrorLogResponse])
@router.get("/", response_model=list[ErrorLogResponse])
async def get_errors(
    limit: int = Query(50, ge=1, le=100),
    resolved: bool = Query(None),
    platform: str = None,
    current_user=Depends(get_current_user),
    store=Depends(get_store),
):
    """Get error logs"""
    errors = await store.list_errors(
        user_id=current_user.id,
        limit=limit,
        resolved=resolved,
        platform=platform,
    )
    return [ErrorLogResponse.model_validate(e) for e in errors]


@router.post("/{error_id}/resolve")
async def resolve_error(
    error_id: int,
    solution: str = None,
    current_user=Depends(get_current_user),
    store=Depends(get_store),
):
    """Mark error as resolved"""
    resolved = await store.resolve_error(
        user_id=current_user.id,
        error_id=error_id,
        solution=solution,
    )
    if not resolved:
        return {"error": "Not found"}
    return {"id": error_id, "resolved": True}


@router.post("/")
async def log_error(
    error_data: dict,
    current_user=Depends(get_current_user),
    store=Depends(get_store),
):
    """Log a new error"""
    error_id = await store.log_error(user_id=current_user.id, error_data=error_data)
    return {"id": error_id}
