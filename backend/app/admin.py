"""Read-only administration endpoints for trusted staff users."""
from math import ceil
from typing import Optional

from fastapi import APIRouter, Depends, Query

from . import auth, database
from .schemas import AdminStatsResponse, AdminUsersResponse, UserResponse

router = APIRouter(prefix="/api/admin", tags=["administration"])


@router.get("/stats", response_model=AdminStatsResponse)
def stats(_admin: UserResponse = Depends(auth.require_admin)) -> AdminStatsResponse:
    return database.admin_stats()


@router.get("/users", response_model=AdminUsersResponse)
def users(
    page: int = Query(1, ge=1, le=1_000_000),
    page_size: int = Query(25, ge=1, le=100),
    search: Optional[str] = Query(None, max_length=100),
    _admin: UserResponse = Depends(auth.require_admin),
) -> AdminUsersResponse:
    term = search.strip() if search else None
    records, total = database.admin_users(page, page_size, term or None)
    return AdminUsersResponse(
        users=records,
        page=page,
        page_size=page_size,
        total=total,
        total_pages=ceil(total / page_size),
    )
