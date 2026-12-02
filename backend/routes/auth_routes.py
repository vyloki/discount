import asyncio
import os
from fastapi import APIRouter, Depends, HTTPException, status

from ..database import get_store
from ..db_store import DuplicateEmailError
from ..auth import (
    get_password_hash,
    verify_password,
    create_access_token,
    get_current_user,
)
from ..schemas import UserCreate, UserLogin, UserResponse, UserUpdate, Token

router = APIRouter(tags=["Authentication"])


@router.post("/register", response_model=Token)
async def register(user_data: UserCreate, store=Depends(get_store)):
    """Register a new user"""
    existing_user = await store.get_user_by_email(user_data.email)
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    # Create new user (offload CPU-bound bcrypt hashing off the event loop)
    hashed_password = await asyncio.to_thread(get_password_hash, user_data.password)
    try:
        new_user = await store.create_user(
            name=user_data.name,
            email=user_data.email,
            password_hash=hashed_password,
            discount_threshold=50,
            location_pincode=(os.getenv("PINCODE") or "").strip() or "500084",
            location_lat=float((os.getenv("LAT") or "").strip() or "17.4699"),
            location_lng=float((os.getenv("LNG") or "").strip() or "78.3578"),
        )
    except DuplicateEmailError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    # Create access token (sub must be string for python-jose)
    access_token = create_access_token(data={"sub": str(new_user.id)})
    return Token(access_token=access_token)


@router.post("/login", response_model=Token)
async def login(credentials: UserLogin, store=Depends(get_store)):
    """Login and get access token"""
    user = await store.get_user_by_email(credentials.email)

    password_valid = (
        await asyncio.to_thread(verify_password, credentials.password, user.password_hash)
        if user
        else False
    )
    if not user or not password_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated",
        )

    access_token = create_access_token(data={"sub": str(user.id)})
    return Token(access_token=access_token)


@router.get("/me", response_model=UserResponse)
async def get_me(current_user=Depends(get_current_user)):
    """Get current user info"""
    return current_user


@router.put("/me", response_model=UserResponse)
async def update_me(
    update_data: UserUpdate,
    current_user=Depends(get_current_user),
    store=Depends(get_store),
):
    """Update current user info"""
    updates = update_data.model_dump(exclude_unset=True)
    try:
        updated_user = await store.update_user(current_user.id, updates)
    except DuplicateEmailError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )
    if not updated_user:
        raise HTTPException(status_code=404, detail="User not found")
    return updated_user
