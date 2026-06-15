import uuid
from datetime import date
from typing import Optional, Union

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import require_agent_or_above
from app.db.database import get_db
from app.models.user import User
from app.schemas.reports import BillingResponse, DetailedBillingResponse
from app.services.billing_service import calculate_billing, calculate_detailed_billing

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.get("/billing", response_model=Union[BillingResponse, DetailedBillingResponse])
async def get_billing_report(
    start_date: date = Query(...),
    end_date: date = Query(...),
    hotel_id: Optional[uuid.UUID] = Query(None),
    weight_mode: Optional[str] = Query(None, pattern="^(SOILED|CALCULATED|FRESH)$"),
    view: Optional[str] = Query("summary", pattern="^(summary|detailed)$"),
    _current_user: User = Depends(require_agent_or_above),
    db: AsyncSession = Depends(get_db),
):
    if view == "detailed":
        return await calculate_detailed_billing(db, start_date, end_date, hotel_id, weight_mode)
    return await calculate_billing(db, start_date, end_date, hotel_id, weight_mode)
