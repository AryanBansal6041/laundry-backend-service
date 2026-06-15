import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel

from app.models.department import BillingType, WeightSource


# ── Departments ──


class DepartmentCreateRequest(BaseModel):
    name: str
    billing_type: BillingType
    price_per_kg: Optional[Decimal] = None
    weight_source: Optional[WeightSource] = None


class DepartmentResponse(BaseModel):
    id: uuid.UUID
    hotel_id: uuid.UUID
    name: str
    billing_type: BillingType
    price_per_kg: Optional[Decimal]
    weight_source: Optional[WeightSource]
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Items Master ──


class ItemCreateRequest(BaseModel):
    name: str


class ItemResponse(BaseModel):
    id: uuid.UUID
    name: str
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Dept-Item Linking ──


class DeptItemLinkRequest(BaseModel):
    item_id: uuid.UUID
    price_per_piece: Optional[Decimal] = None
    calculated_weight: Optional[Decimal] = None


class DeptItemLinkResponse(BaseModel):
    id: uuid.UUID
    dept_id: uuid.UUID
    item_id: uuid.UUID
    price_per_piece: Optional[Decimal]
    calculated_weight: Optional[Decimal]
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Form Schema (nested) ──


class FormSchemaItem(BaseModel):
    item_id: uuid.UUID
    name: str
    price_per_piece: Optional[Decimal]
    calculated_weight: Optional[Decimal]


class FormSchemaDepartment(BaseModel):
    dept_id: uuid.UUID
    name: str
    billing_type: BillingType
    price_per_kg: Optional[Decimal]
    weight_source: Optional[WeightSource]
    items: list[FormSchemaItem]


class FormSchemaResponse(BaseModel):
    hotel_id: uuid.UUID
    departments: list[FormSchemaDepartment]
