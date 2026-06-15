import uuid
from datetime import date, datetime, time, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.dependencies import get_current_user, require_agent_or_above, scoped_hotel_id
from app.core.s3 import generate_presigned_upload_url
from app.db.database import get_db
from app.models.challan import Challan, ChallanDepartment, ChallanType
from app.models.user import User
from app.schemas.challan import (
    ChallanEditRequest,
    ChallanResponse,
    ConfirmUploadRequest,
    DeliverySubmitRequest,
    PaginatedChallanResponse,
    PickupSubmitRequest,
    PresignedUploadResponse,
)
from app.services.challan_service import edit_challan, submit_delivery, submit_pickup

router = APIRouter(prefix="/challans", tags=["Challans"])


@router.post("/pickup", response_model=ChallanResponse, status_code=201)
async def submit_pickup_endpoint(
    payload: PickupSubmitRequest,
    current_user: User = Depends(require_agent_or_above),
    db: AsyncSession = Depends(get_db),
):
    return await submit_pickup(db, payload, agent_id=current_user.id)


@router.post("/delivery", response_model=ChallanResponse, status_code=201)
async def submit_delivery_endpoint(
    payload: DeliverySubmitRequest,
    current_user: User = Depends(require_agent_or_above),
    db: AsyncSession = Depends(get_db),
):
    return await submit_delivery(db, payload, agent_id=current_user.id)


@router.patch("/{challan_id}", response_model=ChallanResponse)
async def edit_challan_endpoint(
    challan_id: uuid.UUID,
    payload: ChallanEditRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await edit_challan(
        db, challan_id, payload,
        current_user_id=current_user.id,
        current_user_role=current_user.role,
    )


@router.get("/{challan_id}", response_model=ChallanResponse)
async def get_challan_by_id(
    challan_id: uuid.UUID,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Challan)
        .where(Challan.id == challan_id)
        .options(
            selectinload(Challan.departments).selectinload(ChallanDepartment.items)
        )
    )
    challan = result.scalar_one_or_none()
    if not challan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Challan not found")
    return challan


@router.get("/hotel/{hotel_id}", response_model=PaginatedChallanResponse)
async def get_challan_history(
    hotel_id: uuid.UUID = Depends(scoped_hotel_id),
    dept_id: Optional[uuid.UUID] = Query(None),
    challan_type: Optional[ChallanType] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    base = select(Challan).where(Challan.hotel_id == hotel_id)

    if dept_id:
        base = base.join(ChallanDepartment).where(ChallanDepartment.dept_id == dept_id)
    if challan_type:
        base = base.where(Challan.challan_type == challan_type)
    if start_date:
        base = base.where(
            Challan.entry_timestamp >= datetime.combine(start_date, time.min, tzinfo=timezone.utc)
        )
    if end_date:
        base = base.where(
            Challan.entry_timestamp <= datetime.combine(end_date, time.max, tzinfo=timezone.utc)
        )

    count_result = await db.execute(select(func.count()).select_from(base.subquery()))
    total = count_result.scalar() or 0

    data_query = (
        base
        .options(
            selectinload(Challan.departments).selectinload(ChallanDepartment.items)
        )
        .order_by(Challan.entry_timestamp.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    result = await db.execute(data_query)
    challans = result.scalars().unique().all()

    return PaginatedChallanResponse(total=total, page=page, page_size=page_size, items=challans)


@router.get("/hotel/{hotel_id}/pending-deliveries", response_model=list[ChallanResponse])
async def get_pending_deliveries(
    hotel_id: uuid.UUID = Depends(scoped_hotel_id),
    db: AsyncSession = Depends(get_db),
):
    delivered_numbers = (
        select(Challan.challan_number)
        .where(
            Challan.hotel_id == hotel_id,
            Challan.challan_type == ChallanType.DELIVERY,
        )
    )
    result = await db.execute(
        select(Challan)
        .options(
            selectinload(Challan.departments).selectinload(ChallanDepartment.items)
        )
        .where(
            Challan.hotel_id == hotel_id,
            Challan.challan_type == ChallanType.PICKUP,
            Challan.challan_number.notin_(delivered_numbers),
        )
        .order_by(Challan.entry_timestamp.desc())
    )
    return result.scalars().unique().all()


@router.get("/{challan_id}/upload-url", response_model=PresignedUploadResponse)
async def get_upload_url(
    challan_id: uuid.UUID,
    extension: str = Query("jpg", pattern="^(jpg|jpeg|png|webp)$"),
    _current_user: User = Depends(require_agent_or_above),
):
    url, s3_key = generate_presigned_upload_url(challan_id, extension)
    return PresignedUploadResponse(upload_url=url, s3_key=s3_key)


@router.patch("/{challan_id}/confirm-upload", response_model=ChallanResponse)
async def confirm_upload(
    challan_id: uuid.UUID,
    body: ConfirmUploadRequest,
    _current_user: User = Depends(require_agent_or_above),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Challan).where(Challan.id == challan_id))
    challan = result.scalar_one_or_none()
    if not challan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Challan not found")

    challan.image_key = body.s3_key
    await db.commit()
    await db.refresh(challan)
    return challan
