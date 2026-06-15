from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user
from app.db.database import get_db
from app.models.agent_hotel import AgentHotelMapping
from app.models.hotel import Hotel
from app.models.user import User, UserRole
from app.schemas.admin import HotelResponse, UserResponse

router = APIRouter(prefix="/me", tags=["Me"])


@router.get("/profile", response_model=UserResponse)
async def get_my_profile(
    current_user: User = Depends(get_current_user),
):
    return current_user


@router.get("/hotels", response_model=list[HotelResponse])
async def get_my_hotels(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role == UserRole.SUPER_ADMIN:
        result = await db.execute(select(Hotel).order_by(Hotel.name))
        return result.scalars().all()

    if current_user.role == UserRole.HOTEL_ADMIN:
        if current_user.hotel_id:
            hotel = await db.get(Hotel, current_user.hotel_id)
            return [hotel] if hotel else []
        return []

    # SERVICE_AGENT — return mapped hotels
    result = await db.execute(
        select(Hotel)
        .join(AgentHotelMapping, AgentHotelMapping.hotel_id == Hotel.id)
        .where(AgentHotelMapping.agent_id == current_user.id)
        .order_by(Hotel.name)
    )
    return result.scalars().all()
