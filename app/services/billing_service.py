import uuid
from datetime import date, datetime, time, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.challan import Challan, ChallanDepartment, ChallanItem, ChallanType
from app.models.department import BillingType, Department, WeightSource
from app.models.dept_item import DeptItemConfig
from app.models.hotel import Hotel
from app.models.inventory import LiveInventoryBalance
from app.models.item import ItemsMaster
from app.models.user import User


async def _calc_soiled_weight(
    db: AsyncSession, hotel_id: uuid.UUID, dept_id: uuid.UUID,
    ts_start: datetime, ts_end: datetime,
) -> Decimal:
    result = await db.execute(
        select(func.coalesce(func.sum(ChallanDepartment.soiled_weight), Decimal("0")))
        .join(Challan, ChallanDepartment.challan_id == Challan.id)
        .where(
            Challan.hotel_id == hotel_id,
            ChallanDepartment.dept_id == dept_id,
            Challan.challan_type == ChallanType.PICKUP,
            Challan.entry_timestamp >= ts_start,
            Challan.entry_timestamp <= ts_end,
        )
    )
    return result.scalar() or Decimal("0")


async def _calc_calculated_weight(
    db: AsyncSession, hotel_id: uuid.UUID, dept_id: uuid.UUID,
    ts_start: datetime, ts_end: datetime,
) -> Decimal:
    result = await db.execute(
        select(
            func.coalesce(
                func.sum(ChallanItem.qty * DeptItemConfig.calculated_weight),
                Decimal("0"),
            )
        )
        .join(ChallanDepartment, ChallanItem.challan_dept_id == ChallanDepartment.id)
        .join(Challan, ChallanDepartment.challan_id == Challan.id)
        .join(DeptItemConfig, (
            (DeptItemConfig.dept_id == ChallanDepartment.dept_id)
            & (DeptItemConfig.item_id == ChallanItem.item_id)
        ))
        .where(
            Challan.hotel_id == hotel_id,
            ChallanDepartment.dept_id == dept_id,
            Challan.challan_type == ChallanType.PICKUP,
            Challan.entry_timestamp >= ts_start,
            Challan.entry_timestamp <= ts_end,
        )
    )
    return result.scalar() or Decimal("0")


async def _calc_fresh_weight(
    db: AsyncSession, hotel_id: uuid.UUID, dept_id: uuid.UUID,
    ts_start: datetime, ts_end: datetime,
) -> Decimal:
    """Sum fresh_weight from DELIVERY challan_departments within date range."""
    result = await db.execute(
        select(func.coalesce(func.sum(ChallanDepartment.fresh_weight), Decimal("0")))
        .join(Challan, ChallanDepartment.challan_id == Challan.id)
        .where(
            Challan.hotel_id == hotel_id,
            ChallanDepartment.dept_id == dept_id,
            Challan.challan_type == ChallanType.DELIVERY,
            Challan.entry_timestamp >= ts_start,
            Challan.entry_timestamp <= ts_end,
        )
    )
    return result.scalar() or Decimal("0")


async def calculate_billing(
    db: AsyncSession,
    start_date: date,
    end_date: date,
    hotel_id: uuid.UUID | None = None,
    weight_mode: Optional[str] = None,
) -> dict:
    ts_start = datetime.combine(start_date, time.min, tzinfo=timezone.utc)
    ts_end = datetime.combine(end_date, time.max, tzinfo=timezone.utc)

    hotel_query = select(Hotel)
    if hotel_id:
        hotel_query = hotel_query.where(Hotel.id == hotel_id)
    hotel_result = await db.execute(hotel_query)
    hotels = hotel_result.scalars().all()

    hotel_reports = []
    for hotel in hotels:
        dept_result = await db.execute(
            select(Department).where(Department.hotel_id == hotel.id)
        )
        departments = dept_result.scalars().all()

        dept_reports = []
        hotel_grand_total = Decimal("0")

        for dept in departments:
            if dept.billing_type == BillingType.WEIGHT:
                soiled_w = await _calc_soiled_weight(db, hotel.id, dept.id, ts_start, ts_end)
                calc_w = await _calc_calculated_weight(db, hotel.id, dept.id, ts_start, ts_end)
                fresh_w = await _calc_fresh_weight(db, hotel.id, dept.id, ts_start, ts_end)
                rate = dept.price_per_kg or Decimal("0")

                effective_mode = weight_mode or (dept.weight_source.value if dept.weight_source else "SOILED")
                if effective_mode == "CALCULATED":
                    subtotal = calc_w * rate
                    effective_weight = calc_w
                elif effective_mode == "FRESH":
                    subtotal = fresh_w * rate
                    effective_weight = fresh_w
                else:
                    subtotal = soiled_w * rate
                    effective_weight = soiled_w

                dept_reports.append({
                    "dept_name": dept.name,
                    "billing_type": "WEIGHT",
                    "total_weight_kg": float(effective_weight),
                    "rate_per_kg": float(rate),
                    "soiled_weight_kg": float(soiled_w),
                    "soiled_subtotal": float(soiled_w * rate),
                    "calculated_weight_kg": float(calc_w),
                    "calculated_subtotal": float(calc_w * rate),
                    "fresh_weight_kg": float(fresh_w),
                    "fresh_subtotal": float(fresh_w * rate),
                    "subtotal": float(subtotal),
                })
                hotel_grand_total += subtotal

            elif dept.billing_type == BillingType.PIECE:
                item_result = await db.execute(
                    select(
                        ItemsMaster.name.label("item_name"),
                        func.coalesce(func.sum(ChallanItem.qty), 0).label("quantity"),
                        DeptItemConfig.price_per_piece,
                    )
                    .join(ChallanDepartment, ChallanItem.challan_dept_id == ChallanDepartment.id)
                    .join(Challan, ChallanDepartment.challan_id == Challan.id)
                    .join(DeptItemConfig, (
                        (DeptItemConfig.dept_id == ChallanDepartment.dept_id)
                        & (DeptItemConfig.item_id == ChallanItem.item_id)
                    ))
                    .join(ItemsMaster, ChallanItem.item_id == ItemsMaster.id)
                    .where(
                        Challan.hotel_id == hotel.id,
                        ChallanDepartment.dept_id == dept.id,
                        Challan.challan_type == ChallanType.PICKUP,
                        Challan.entry_timestamp >= ts_start,
                        Challan.entry_timestamp <= ts_end,
                    )
                    .group_by(ItemsMaster.name, DeptItemConfig.price_per_piece)
                )
                rows = item_result.all()
                line_items = []
                dept_subtotal = Decimal("0")
                for row in rows:
                    r = row.price_per_piece or Decimal("0")
                    item_sub = Decimal(str(row.quantity)) * r
                    line_items.append({
                        "item_name": row.item_name,
                        "quantity": row.quantity,
                        "rate": float(r),
                        "subtotal": float(item_sub),
                    })
                    dept_subtotal += item_sub

                dept_reports.append({
                    "dept_name": dept.name,
                    "billing_type": "PIECE",
                    "items": line_items,
                    "subtotal": float(dept_subtotal),
                })
                hotel_grand_total += dept_subtotal

        damage_result = await db.execute(
            select(func.coalesce(func.sum(LiveInventoryBalance.total_damaged_by_laundry), 0))
            .where(LiveInventoryBalance.hotel_id == hotel.id)
        )
        damage_liability = float(damage_result.scalar() or 0)
        grand_total = float(hotel_grand_total) - damage_liability

        hotel_reports.append({
            "hotel_name": hotel.name,
            "departments": dept_reports,
            "damage_liability": damage_liability,
            "grand_total": grand_total,
        })

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "hotels": hotel_reports,
    }


async def calculate_detailed_billing(
    db: AsyncSession,
    start_date: date,
    end_date: date,
    hotel_id: uuid.UUID | None = None,
    weight_mode: Optional[str] = None,
) -> dict:
    """Challan-wise billing breakdown — one entry per PICKUP challan."""
    ts_start = datetime.combine(start_date, time.min, tzinfo=timezone.utc)
    ts_end = datetime.combine(end_date, time.max, tzinfo=timezone.utc)

    hotel_query = select(Hotel)
    if hotel_id:
        hotel_query = hotel_query.where(Hotel.id == hotel_id)
    hotel_result = await db.execute(hotel_query)
    hotels = hotel_result.scalars().all()

    hotel_reports = []
    for hotel in hotels:
        challan_query = (
            select(Challan)
            .where(
                Challan.hotel_id == hotel.id,
                Challan.challan_type == ChallanType.PICKUP,
                Challan.entry_timestamp >= ts_start,
                Challan.entry_timestamp <= ts_end,
            )
            .options(
                selectinload(Challan.departments).selectinload(ChallanDepartment.items)
            )
            .order_by(Challan.entry_timestamp.asc())
        )
        challan_result = await db.execute(challan_query)
        challans = challan_result.scalars().unique().all()

        # Load departments config for this hotel
        dept_result = await db.execute(
            select(Department).where(Department.hotel_id == hotel.id)
        )
        dept_map = {d.id: d for d in dept_result.scalars().all()}

        # Load dept-item config for rate lookups
        dic_result = await db.execute(
            select(DeptItemConfig).join(Department).where(Department.hotel_id == hotel.id)
        )
        dic_rows = dic_result.scalars().all()
        dic_map = {(d.dept_id, d.item_id): d for d in dic_rows}

        # Load item names
        item_result = await db.execute(select(ItemsMaster))
        item_map = {i.id: i.name for i in item_result.scalars().all()}

        # Load agent names for this hotel's challans
        agent_ids = {c.agent_id for c in challans}
        agent_map = {}
        if agent_ids:
            agent_result = await db.execute(
                select(User.id, User.display_name, User.google_email).where(User.id.in_(agent_ids))
            )
            agent_map = {row.id: (row.display_name or row.google_email) for row in agent_result.all()}

        challan_reports = []
        hotel_grand_total = Decimal("0")

        for challan in challans:
            dept_reports = []
            challan_total = Decimal("0")

            for cd in challan.departments:
                dept = dept_map.get(cd.dept_id)
                if not dept:
                    continue

                effective_mode = weight_mode or (dept.weight_source.value if dept.weight_source else "SOILED")

                if dept.billing_type == BillingType.WEIGHT:
                    rate = dept.price_per_kg or Decimal("0")
                    soiled_w = cd.soiled_weight or Decimal("0")

                    # Calculated weight = sum(item.qty * config.calculated_weight)
                    calc_w = Decimal("0")
                    for ci in cd.items:
                        dic = dic_map.get((cd.dept_id, ci.item_id))
                        if dic and dic.calculated_weight:
                            calc_w += ci.qty * dic.calculated_weight

                    # Fresh weight from matching delivery challan
                    fresh_w = Decimal("0")
                    delivery_dept_result = await db.execute(
                        select(ChallanDepartment.fresh_weight)
                        .join(Challan, ChallanDepartment.challan_id == Challan.id)
                        .where(
                            Challan.challan_number == challan.challan_number,
                            Challan.hotel_id == hotel.id,
                            Challan.challan_type == ChallanType.DELIVERY,
                            ChallanDepartment.dept_id == cd.dept_id,
                        )
                    )
                    delivery_fresh = delivery_dept_result.scalar_one_or_none()
                    if delivery_fresh:
                        fresh_w = delivery_fresh

                    if effective_mode == "CALCULATED":
                        subtotal = calc_w * rate
                    elif effective_mode == "FRESH":
                        subtotal = fresh_w * rate
                    else:
                        subtotal = soiled_w * rate

                    item_details = []
                    for ci in cd.items:
                        item_details.append({
                            "item_name": item_map.get(ci.item_id, "Unknown"),
                            "qty": ci.qty,
                            "rate": None,
                            "subtotal": None,
                        })

                    dept_reports.append({
                        "dept_name": dept.name,
                        "billing_type": "WEIGHT",
                        "soiled_weight_kg": float(soiled_w),
                        "fresh_weight_kg": float(fresh_w),
                        "calculated_weight_kg": float(calc_w),
                        "rate_per_kg": float(rate),
                        "items": item_details,
                        "subtotal": float(subtotal),
                    })
                    challan_total += subtotal

                elif dept.billing_type == BillingType.PIECE:
                    item_details = []
                    dept_subtotal = Decimal("0")
                    for ci in cd.items:
                        dic = dic_map.get((cd.dept_id, ci.item_id))
                        r = dic.price_per_piece if dic and dic.price_per_piece else Decimal("0")
                        item_sub = ci.qty * r
                        item_details.append({
                            "item_name": item_map.get(ci.item_id, "Unknown"),
                            "qty": ci.qty,
                            "rate": float(r),
                            "subtotal": float(item_sub),
                        })
                        dept_subtotal += item_sub

                    dept_reports.append({
                        "dept_name": dept.name,
                        "billing_type": "PIECE",
                        "items": item_details,
                        "subtotal": float(dept_subtotal),
                    })
                    challan_total += dept_subtotal

            challan_reports.append({
                "challan_number": challan.challan_number,
                "challan_type": challan.challan_type.value,
                "entry_timestamp": challan.entry_timestamp.isoformat(),
                "agent_name": agent_map.get(challan.agent_id),
                "departments": dept_reports,
                "challan_total": float(challan_total),
            })
            hotel_grand_total += challan_total

        damage_result = await db.execute(
            select(func.coalesce(func.sum(LiveInventoryBalance.total_damaged_by_laundry), 0))
            .where(LiveInventoryBalance.hotel_id == hotel.id)
        )
        damage_liability = float(damage_result.scalar() or 0)
        grand_total = float(hotel_grand_total) - damage_liability

        hotel_reports.append({
            "hotel_name": hotel.name,
            "challans": challan_reports,
            "damage_liability": damage_liability,
            "grand_total": grand_total,
        })

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "hotels": hotel_reports,
    }
