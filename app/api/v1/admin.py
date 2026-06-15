import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import require_super_admin
from app.db.database import get_db
from app.models.agent_hotel import AgentHotelMapping
from app.models.hotel import Hotel
from app.models.user import User, UserRole
from app.schemas.admin import (
    HotelCreateRequest,
    HotelResponse,
    HotelUpdateRequest,
    MappingCreateRequest,
    MappingDetailResponse,
    MappingResponse,
    UserCreateRequest,
    UserResponse,
    UserUpdateRequest,
)

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    body: UserCreateRequest,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    existing = await db.execute(
        select(User).where(User.google_email == body.google_email.lower())
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User with this email already exists")

    user = User(
        google_email=body.google_email.lower(),
        display_name=body.display_name,
        role=body.role,
        phone=body.phone,
        hotel_id=body.hotel_id,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@router.get("/users", response_model=list[UserResponse])
async def list_users(
    role: Optional[UserRole] = Query(None),
    is_active: Optional[bool] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    query = select(User).order_by(User.created_at.desc())
    if role is not None:
        query = query.where(User.role == role)
    if is_active is not None:
        query = query.where(User.is_active == is_active)
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    return result.scalars().all()


@router.patch("/users/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: uuid.UUID,
    body: UserUpdateRequest,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    update_data = body.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(user, field, value)

    await db.commit()
    await db.refresh(user)
    return user


@router.post("/hotels", response_model=HotelResponse, status_code=status.HTTP_201_CREATED)
async def create_hotel(
    body: HotelCreateRequest,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    hotel = Hotel(name=body.name, address=body.address, contact_number=body.contact_number)
    db.add(hotel)
    await db.commit()
    await db.refresh(hotel)
    return hotel


@router.get("/hotels", response_model=list[HotelResponse])
async def list_hotels(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    query = select(Hotel).order_by(Hotel.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    return result.scalars().all()


@router.patch("/hotels/{hotel_id}", response_model=HotelResponse)
async def update_hotel(
    hotel_id: uuid.UUID,
    body: HotelUpdateRequest,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    hotel = await db.get(Hotel, hotel_id)
    if not hotel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")

    update_data = body.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(hotel, field, value)

    await db.commit()
    await db.refresh(hotel)
    return hotel


@router.post("/mappings", response_model=MappingResponse, status_code=status.HTTP_201_CREATED)
async def create_mapping(
    body: MappingCreateRequest,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    agent = await db.get(User, body.agent_id)
    if not agent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")

    hotel = await db.get(Hotel, body.hotel_id)
    if not hotel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")

    existing = await db.execute(
        select(AgentHotelMapping).where(
            AgentHotelMapping.agent_id == body.agent_id,
            AgentHotelMapping.hotel_id == body.hotel_id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Mapping already exists")

    mapping = AgentHotelMapping(agent_id=body.agent_id, hotel_id=body.hotel_id)
    db.add(mapping)
    await db.commit()
    await db.refresh(mapping)
    return mapping


@router.get("/mappings", response_model=list[MappingDetailResponse])
async def list_mappings(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    result = await db.execute(
        select(
            AgentHotelMapping.id,
            AgentHotelMapping.agent_id,
            AgentHotelMapping.hotel_id,
            AgentHotelMapping.created_at,
            User.google_email.label("agent_email"),
            User.display_name.label("agent_name"),
            Hotel.name.label("hotel_name"),
        )
        .join(User, AgentHotelMapping.agent_id == User.id)
        .join(Hotel, AgentHotelMapping.hotel_id == Hotel.id)
        .order_by(AgentHotelMapping.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return [
        MappingDetailResponse(
            id=row.id,
            agent_id=row.agent_id,
            hotel_id=row.hotel_id,
            agent_email=row.agent_email,
            agent_name=row.agent_name,
            hotel_name=row.hotel_name,
            created_at=row.created_at,
        )
        for row in result.all()
    ]
