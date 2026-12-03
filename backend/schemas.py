from pydantic import BaseModel, EmailStr, ConfigDict
from typing import Optional
from datetime import datetime


# User Schemas
class UserCreate(BaseModel):
    name: str
    email: EmailStr
    password: str


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: int
    name: str
    email: str
    telegram_chat_id: Optional[str] = None
    discount_threshold: int
    location_pincode: Optional[str] = None
    location_lat: Optional[float] = None
    location_lng: Optional[float] = None
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UserUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[EmailStr] = None
    telegram_chat_id: Optional[str] = None
    discount_threshold: Optional[int] = None
    location_pincode: Optional[str] = None
    location_lat: Optional[float] = None
    location_lng: Optional[float] = None


# Auth Schemas
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    user_id: Optional[int] = None


# Deal Schemas
class DealBase(BaseModel):
    name: str
    platform: str
    mrp: float
    price: float
    discount_pct: float
    url: Optional[str] = None
    image_url: Optional[str] = None
    category: Optional[str] = None


class DealCreate(DealBase):
    pass


class DealResponse(BaseModel):
    id: int
    name: str
    platform: str
    mrp: float
    price: float
    discount_pct: float
    url: Optional[str] = None
    image_url: Optional[str] = None
    is_favorite: bool

    model_config = ConfigDict(from_attributes=True)


class DealsResponse(BaseModel):
    data: list[DealResponse]
    total: int
    total_pages: int


# Scan History Schemas
class ScanHistoryResponse(BaseModel):
    id: int
    platform: str
    scan_type: str
    deals_found: int
    status: str
    started_at: datetime
    completed_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# Error Log Schemas
class ErrorLogResponse(BaseModel):
    id: int
    platform: str
    error_type: str
    error_message: str
    solution: Optional[str] = None
    resolved: bool
    occurred_at: datetime

    model_config = ConfigDict(from_attributes=True)


# Platform Session / Cookie Vault Schemas
class SessionCookieItem(BaseModel):
    name: str
    value: str


class PlatformSessionSyncItem(BaseModel):
    platform: str
    cookie_header: Optional[str] = None
    cookies: Optional[list[SessionCookieItem]] = None
    extra: Optional[dict[str, str]] = None


class SessionsSyncRequest(BaseModel):
    sessions: Optional[list[PlatformSessionSyncItem]] = None
    platform: Optional[str] = None
    cookie_header: Optional[str] = None
    cookies: Optional[list[SessionCookieItem]] = None
    extra: Optional[dict[str, str]] = None
    source: str = "extension"
    validate_after_sync: bool = False


class PlatformSessionUpdateRequest(BaseModel):
    cookie_header: str
    extra: Optional[dict[str, str]] = None
    validate_after_save: bool = False


class PlatformSessionResponse(BaseModel):
    platform: str
    display_name: str
    has_cookie: bool
    cookie_length: int
    cookie_preview: str
    status: str
    source: str
    optional_cookie: bool
    domains: list[str]
    extra_keys: list[str]
    updated_at: Optional[datetime] = None
    last_validated_at: Optional[datetime] = None
    last_error: Optional[str] = None


class SyncTokenResponse(BaseModel):
    sync_token: str
    sync_endpoint: str