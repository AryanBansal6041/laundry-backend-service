from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel


# ── Summary billing ──


class BillingPeriod(BaseModel):
    start: date
    end: date


class PieceLineItem(BaseModel):
    item_name: str
    quantity: int
    rate: float
    subtotal: float


class DepartmentBilling(BaseModel):
    dept_name: str
    billing_type: str
    total_weight_kg: Optional[float] = None
    rate_per_kg: Optional[float] = None
    soiled_weight_kg: Optional[float] = None
    soiled_subtotal: Optional[float] = None
    calculated_weight_kg: Optional[float] = None
    calculated_subtotal: Optional[float] = None
    fresh_weight_kg: Optional[float] = None
    fresh_subtotal: Optional[float] = None
    items: Optional[list[PieceLineItem]] = None
    subtotal: float


class HotelBilling(BaseModel):
    hotel_name: str
    departments: list[DepartmentBilling]
    damage_liability: float
    grand_total: float


class BillingResponse(BaseModel):
    period: BillingPeriod
    hotels: list[HotelBilling]


# ── Detailed (challan-wise) billing ──


class DetailedChallanItemBilling(BaseModel):
    item_name: str
    qty: int
    rate: Optional[float] = None
    subtotal: Optional[float] = None


class DetailedChallanDeptBilling(BaseModel):
    dept_name: str
    billing_type: str
    soiled_weight_kg: Optional[float] = None
    fresh_weight_kg: Optional[float] = None
    calculated_weight_kg: Optional[float] = None
    rate_per_kg: Optional[float] = None
    items: Optional[list[DetailedChallanItemBilling]] = None
    subtotal: float


class DetailedChallanBilling(BaseModel):
    challan_number: str
    challan_type: str
    entry_timestamp: datetime
    agent_name: Optional[str] = None
    departments: list[DetailedChallanDeptBilling]
    challan_total: float


class DetailedHotelBilling(BaseModel):
    hotel_name: str
    challans: list[DetailedChallanBilling]
    damage_liability: float
    grand_total: float


class DetailedBillingResponse(BaseModel):
    period: BillingPeriod
    hotels: list[DetailedHotelBilling]
