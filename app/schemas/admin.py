import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.user import UserRole


# ── Users ──


class UserCreateRequest(BaseModel):
    google_email: str
    display_name: str | None = None
    role: UserRole
    phone: str | None = None
    hotel_id: uuid.UUID | None = None


class UserResponse(BaseModel):
    id: uuid.UUID
    google_email: str
    display_name: str | None
    role: UserRole
    phone: str | None
    hotel_id: uuid.UUID | None
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class UserUpdateRequest(BaseModel):
    display_name: str | None = None
    role: UserRole | None = None
    phone: str | None = None
    hotel_id: uuid.UUID | None = None
    is_active: bool | None = None


# ── Hotels ──


class HotelCreateRequest(BaseModel):
    name: str
    address: str | None = None
    contact_number: str | None = None


class HotelUpdateRequest(BaseModel):
    name: str | None = None
    address: str | None = None
    contact_number: str | None = None


class HotelResponse(BaseModel):
    id: uuid.UUID
    name: str
    address: str | None
    contact_number: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Agent-Hotel Mapping ──


class MappingCreateRequest(BaseModel):
    agent_id: uuid.UUID
    hotel_id: uuid.UUID


class MappingResponse(BaseModel):
    id: uuid.UUID
    agent_id: uuid.UUID
    hotel_id: uuid.UUID
    created_at: datetime

    model_config = {"from_attributes": True}


class MappingDetailResponse(BaseModel):
    id: uuid.UUID
    agent_id: uuid.UUID
    hotel_id: uuid.UUID
    agent_email: str
    agent_name: str | None
    hotel_name: str
    created_at: datetime
