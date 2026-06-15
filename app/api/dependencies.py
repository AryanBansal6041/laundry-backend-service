import uuid

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token
from app.db.database import get_db
from app.models.agent_hotel import AgentHotelMapping
from app.models.user import User, UserRole

bearer_scheme = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    payload = decode_access_token(credentials.credentials)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    result = await db.execute(select(User).where(User.id == uuid.UUID(user_id)))
    user = result.scalar_one_or_none()

    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")

    return user


async def require_super_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    if current_user.role != UserRole.SUPER_ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Super Admin access required")
    return current_user


async def require_hotel_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    if current_user.role not in (UserRole.SUPER_ADMIN, UserRole.HOTEL_ADMIN):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Hotel Admin access required")
    return current_user


async def require_agent_or_above(
    current_user: User = Depends(get_current_user),
) -> User:
    if current_user.role not in (UserRole.SUPER_ADMIN, UserRole.HOTEL_ADMIN, UserRole.SERVICE_AGENT):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
    return current_user


async def scoped_hotel_id(
    hotel_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> uuid.UUID:
    if current_user.role == UserRole.SUPER_ADMIN:
        return hotel_id

    if current_user.role == UserRole.HOTEL_ADMIN:
        if current_user.hotel_id != hotel_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: hotel mismatch",
            )
        return current_user.hotel_id

    if current_user.role == UserRole.SERVICE_AGENT:
        result = await db.execute(
            select(AgentHotelMapping).where(
                AgentHotelMapping.agent_id == current_user.id,
                AgentHotelMapping.hotel_id == hotel_id,
            )
        )
        if not result.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: no mapping to this hotel",
            )
        return hotel_id

    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unknown role")
