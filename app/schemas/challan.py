import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field


# ── Item payload (shared by pickup, delivery, edit) ──


class ChallanItemPayload(BaseModel):
    item_id: uuid.UUID
    qty: int = Field(ge=1)
    damaged_qty: int = Field(default=0, ge=0)


# ── Department payload (multi-dept) ──


class ChallanDeptPayload(BaseModel):
    dept_id: uuid.UUID
    soiled_weight: Optional[Decimal] = None
    fresh_weight: Optional[Decimal] = None
    items: list[ChallanItemPayload]


# ── Submit ──


class PickupSubmitRequest(BaseModel):
    challan_number: str
    hotel_id: uuid.UUID
    departments: list[ChallanDeptPayload]


class DeliverySubmitRequest(BaseModel):
    challan_number: str
    hotel_id: uuid.UUID
    departments: list[ChallanDeptPayload]


# ── Edit ──


class ChallanEditRequest(BaseModel):
    departments: Optional[list[ChallanDeptPayload]] = None


# ── Response ──


class ChallanItemResponse(BaseModel):
    id: uuid.UUID
    item_id: uuid.UUID
    qty: int
    damaged_qty: int

    model_config = {"from_attributes": True}


class ChallanDeptResponse(BaseModel):
    id: uuid.UUID
    dept_id: uuid.UUID
    soiled_weight: Optional[Decimal] = None
    fresh_weight: Optional[Decimal] = None
    items: list[ChallanItemResponse]

    model_config = {"from_attributes": True}


class ChallanResponse(BaseModel):
    id: uuid.UUID
    challan_type: str
    challan_number: str
    hotel_id: uuid.UUID
    agent_id: uuid.UUID
    image_key: Optional[str] = None
    entry_timestamp: datetime
    last_edited_at: Optional[datetime] = None
    edited_by: Optional[uuid.UUID] = None
    departments: list[ChallanDeptResponse]

    model_config = {"from_attributes": True}


# ── History ──


class PaginatedChallanResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[ChallanResponse]


# ── Upload ──


class PresignedUploadResponse(BaseModel):
    upload_url: str
    s3_key: str


class ConfirmUploadRequest(BaseModel):
    s3_key: str
