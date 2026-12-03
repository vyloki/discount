"""MongoDB document domain models and enums."""

from dataclasses import dataclass
from datetime import datetime, timezone
import enum
from typing import Optional


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ScanStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class User:
    id: int
    name: str
    email: str
    password_hash: str
    telegram_chat_id: Optional[str] = None
    discount_threshold: int = 50
    location_pincode: Optional[str] = None
    location_lat: Optional[float] = None
    location_lng: Optional[float] = None
    cookie_sync_token: Optional[str] = None
    is_active: bool = True
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


@dataclass
class PlatformSession:
    platform: str
    cookie_header: str
    extra: dict[str, str]
    status: str = "unknown"
    source: str = "none"
    updated_by_user_id: Optional[int] = None
    updated_at: Optional[datetime] = None
    last_validated_at: Optional[datetime] = None
    last_error: Optional[str] = None


@dataclass
class Deal:
    id: int
    user_id: int
    name: str
    platform: str
    mrp: float
    price: float
    discount_pct: float
    url: Optional[str] = None
    image_url: Optional[str] = None
    category: Optional[str] = None
    created_at: Optional[datetime] = None
    is_active: bool = True
    is_favorite: bool = False


@dataclass
class ScanHistory:
    id: int
    user_id: int
    platform: str
    scan_type: str = "scheduled"
    deals_found: int = 0
    status: str = ScanStatus.PENDING.value
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


@dataclass
class ErrorLog:
    id: int
    user_id: int
    platform: str
    error_type: str
    error_message: str
    solution: Optional[str] = None
    resolved: bool = False
    occurred_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None
