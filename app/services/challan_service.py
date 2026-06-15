import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.challan import Challan, ChallanDepartment, ChallanItem, ChallanType
from app.models.inventory import LiveInventoryBalance
from app.models.user import UserRole
from app.schemas.challan import (
    ChallanEditRequest,
    DeliverySubmitRequest,
    PickupSubmitRequest,
)


async def _reload_challan(db: AsyncSession, challan_id: uuid.UUID) -> Challan:
    """Reload a challan with all nested relationships eagerly loaded."""
    result = await db.execute(
        select(Challan)
        .where(Challan.id == challan_id)
        .options(
            selectinload(Challan.departments).selectinload(ChallanDepartment.items)
        )
    )
    return result.scalar_one()


async def _get_or_create_balance(
    db: AsyncSession,
    hotel_id: uuid.UUID,
    dept_id: uuid.UUID,
    item_id: uuid.UUID,
) -> LiveInventoryBalance:
    result = await db.execute(
        select(LiveInventoryBalance).where(
            LiveInventoryBalance.hotel_id == hotel_id,
            LiveInventoryBalance.dept_id == dept_id,
            LiveInventoryBalance.item_id == item_id,
        )
    )
    balance = result.scalar_one_or_none()
    if balance is None:
        balance = LiveInventoryBalance(
            hotel_id=hotel_id,
            dept_id=dept_id,
            item_id=item_id,
            qty_in_laundry=0,
            total_damaged_by_laundry=0,
        )
        db.add(balance)
        await db.flush()
    return balance


async def _cumulative_pickup_damaged(
    db: AsyncSession,
    hotel_id: uuid.UUID,
    dept_id: uuid.UUID,
    item_id: uuid.UUID,
) -> int:
    """Sum of damaged_qty from all PICKUP challans for this hotel/dept/item."""
    result = await db.execute(
        select(func.coalesce(func.sum(ChallanItem.damaged_qty), 0))
        .join(ChallanDepartment, ChallanItem.challan_dept_id == ChallanDepartment.id)
        .join(Challan, ChallanDepartment.challan_id == Challan.id)
        .where(
            Challan.hotel_id == hotel_id,
            ChallanDepartment.dept_id == dept_id,
            Challan.challan_type == ChallanType.PICKUP,
            ChallanItem.item_id == item_id,
        )
    )
    return result.scalar() or 0


async def submit_pickup(
    db: AsyncSession,
    payload: PickupSubmitRequest,
    agent_id: uuid.UUID,
) -> Challan:
    challan = Challan(
        challan_type=ChallanType.PICKUP,
        challan_number=payload.challan_number,
        hotel_id=payload.hotel_id,
        agent_id=agent_id,
    )
    db.add(challan)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A pickup challan with number '{payload.challan_number}' already exists for this hotel",
        )

    for dept_payload in payload.departments:
        challan_dept = ChallanDepartment(
            challan_id=challan.id,
            dept_id=dept_payload.dept_id,
            soiled_weight=dept_payload.soiled_weight,
        )
        db.add(challan_dept)
        await db.flush()

        for ip in dept_payload.items:
            ci = ChallanItem(
                challan_dept_id=challan_dept.id,
                item_id=ip.item_id,
                qty=ip.qty,
                damaged_qty=ip.damaged_qty,
                applied_damage_delta=0,
            )
            db.add(ci)

            balance = await _get_or_create_balance(
                db, payload.hotel_id, dept_payload.dept_id, ip.item_id
            )
            balance.qty_in_laundry += ip.qty

    await db.commit()
    return await _reload_challan(db, challan.id)


async def submit_delivery(
    db: AsyncSession,
    payload: DeliverySubmitRequest,
    agent_id: uuid.UUID,
) -> Challan:
    pickup_exists = await db.execute(
        select(Challan.id).where(
            Challan.challan_number == payload.challan_number,
            Challan.challan_type == ChallanType.PICKUP,
            Challan.hotel_id == payload.hotel_id,
        )
    )
    if not pickup_exists.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No pickup challan found for number '{payload.challan_number}' in this hotel",
        )

    # Validate all items across all departments before creating anything
    for dept_payload in payload.departments:
        for ip in dept_payload.items:
            balance = await _get_or_create_balance(
                db, payload.hotel_id, dept_payload.dept_id, ip.item_id
            )
            if ip.qty > balance.qty_in_laundry:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Cannot deliver {ip.qty} of item {ip.item_id}; only {balance.qty_in_laundry} in laundry",
                )

    challan = Challan(
        challan_type=ChallanType.DELIVERY,
        challan_number=payload.challan_number,
        hotel_id=payload.hotel_id,
        agent_id=agent_id,
    )
    db.add(challan)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A delivery challan with number '{payload.challan_number}' already exists for this hotel",
        )

    for dept_payload in payload.departments:
        challan_dept = ChallanDepartment(
            challan_id=challan.id,
            dept_id=dept_payload.dept_id,
            fresh_weight=dept_payload.fresh_weight,
        )
        db.add(challan_dept)
        await db.flush()

        for ip in dept_payload.items:
            cumulative_pickup_dmg = await _cumulative_pickup_damaged(
                db, payload.hotel_id, dept_payload.dept_id, ip.item_id
            )
            damage_delta = max(0, ip.damaged_qty - cumulative_pickup_dmg)

            ci = ChallanItem(
                challan_dept_id=challan_dept.id,
                item_id=ip.item_id,
                qty=ip.qty,
                damaged_qty=ip.damaged_qty,
                applied_damage_delta=damage_delta,
            )
            db.add(ci)

            balance = await _get_or_create_balance(
                db, payload.hotel_id, dept_payload.dept_id, ip.item_id
            )
            balance.qty_in_laundry -= ip.qty
            balance.total_damaged_by_laundry += damage_delta

    await db.commit()
    return await _reload_challan(db, challan.id)


async def edit_challan(
    db: AsyncSession,
    challan_id: uuid.UUID,
    payload: ChallanEditRequest,
    current_user_id: uuid.UUID,
    current_user_role: UserRole,
) -> Challan:
    result = await db.execute(
        select(Challan).where(Challan.id == challan_id)
    )
    challan = result.scalar_one_or_none()
    if not challan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Challan not found")

    if current_user_role != UserRole.SUPER_ADMIN:
        age = datetime.now(timezone.utc) - challan.entry_timestamp.replace(tzinfo=timezone.utc)
        if age > timedelta(hours=24):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Challan can only be edited within 24 hours of submission",
            )

    if payload.departments is not None:
        # Phase 1: Reverse old ledger effects for all existing departments/items
        for old_dept in challan.departments:
            for old_item in old_dept.items:
                balance = await _get_or_create_balance(
                    db, challan.hotel_id, old_dept.dept_id, old_item.item_id
                )
                if challan.challan_type == ChallanType.PICKUP:
                    balance.qty_in_laundry -= old_item.qty
                elif challan.challan_type == ChallanType.DELIVERY:
                    balance.qty_in_laundry += old_item.qty
                    balance.total_damaged_by_laundry -= old_item.applied_damage_delta
                await db.delete(old_item)
            await db.delete(old_dept)

        await db.flush()

        # Phase 2: Validate delivery quantities before applying
        if challan.challan_type == ChallanType.DELIVERY:
            for dept_payload in payload.departments:
                for ip in dept_payload.items:
                    balance = await _get_or_create_balance(
                        db, challan.hotel_id, dept_payload.dept_id, ip.item_id
                    )
                    if ip.qty > balance.qty_in_laundry:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"Cannot deliver {ip.qty} of item {ip.item_id}; only {balance.qty_in_laundry} in laundry",
                        )

        # Phase 3: Apply new departments and items
        for dept_payload in payload.departments:
            challan_dept = ChallanDepartment(
                challan_id=challan.id,
                dept_id=dept_payload.dept_id,
                soiled_weight=dept_payload.soiled_weight if challan.challan_type == ChallanType.PICKUP else None,
                fresh_weight=dept_payload.fresh_weight if challan.challan_type == ChallanType.DELIVERY else None,
            )
            db.add(challan_dept)
            await db.flush()

            for ip in dept_payload.items:
                damage_delta = 0
                if challan.challan_type == ChallanType.DELIVERY:
                    cumulative_pickup_dmg = await _cumulative_pickup_damaged(
                        db, challan.hotel_id, dept_payload.dept_id, ip.item_id
                    )
                    damage_delta = max(0, ip.damaged_qty - cumulative_pickup_dmg)

                ci = ChallanItem(
                    challan_dept_id=challan_dept.id,
                    item_id=ip.item_id,
                    qty=ip.qty,
                    damaged_qty=ip.damaged_qty,
                    applied_damage_delta=damage_delta,
                )
                db.add(ci)

                balance = await _get_or_create_balance(
                    db, challan.hotel_id, dept_payload.dept_id, ip.item_id
                )
                if challan.challan_type == ChallanType.PICKUP:
                    balance.qty_in_laundry += ip.qty
                elif challan.challan_type == ChallanType.DELIVERY:
                    balance.qty_in_laundry -= ip.qty
                    balance.total_damaged_by_laundry += damage_delta

    challan.last_edited_at = datetime.now(timezone.utc)
    challan.edited_by = current_user_id

    await db.commit()
    return await _reload_challan(db, challan.id)
