import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.models.user import UserRole

from tests.conftest import (
    auth_header,
    seed_department,
    seed_dept_item_link,
    seed_hotel,
    seed_inventory,
    seed_item,
    seed_mapping,
    seed_user,
)

pytestmark = pytest.mark.asyncio(loop_scope="session")

CN = 10000


def _cn():
    global CN
    CN += 1
    return f"LCN-{CN:04d}"


async def _seed_full_stack(db, hotel_name=None, dept_name="Housekeeping", item_name=None):
    hotel = await seed_hotel(db, name=hotel_name or f"Hotel-{uuid.uuid4().hex[:6]}")
    dept = await seed_department(db, hotel_id=hotel.id, name=dept_name)
    item = await seed_item(db, name=item_name or f"Item-{uuid.uuid4().hex[:6]}")
    await seed_dept_item_link(db, dept_id=dept.id, item_id=item.id, calculated_weight=0.5)
    return hotel, dept, item


async def _seed_agent_for_hotel(db, hotel):
    agent = await seed_user(
        db, google_email=f"agent-{uuid.uuid4().hex[:6]}@test.com",
        role=UserRole.SERVICE_AGENT, hotel_id=hotel.id,
    )
    await seed_mapping(db, agent_id=agent.id, hotel_id=hotel.id)
    return agent


# ══════════════════════════════════════════════
# Phase 5.1 — Live Inventory Tracking
# ══════════════════════════════════════════════


async def test_live_tracking_returns_items_in_laundry(client, db):
    hotel, dept, item = await _seed_full_stack(db)
    agent = await _seed_agent_for_hotel(db, hotel)
    await seed_inventory(db, hotel_id=hotel.id, dept_id=dept.id, item_id=item.id, qty_in_laundry=45, total_damaged_by_laundry=2)

    resp = await client.get(
        f"/api/v1/live-tracking/hotel/{hotel.id}",
        headers=auth_header(agent),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["hotel_id"] == str(hotel.id)
    assert len(body["departments"]) == 1
    dept_data = body["departments"][0]
    assert dept_data["dept_name"] == dept.name
    assert dept_data["items"][0]["qty_in_laundry"] == 45
    assert dept_data["items"][0]["total_damaged_by_laundry"] == 2


async def test_live_tracking_includes_weight(client, db):
    hotel, dept, item = await _seed_full_stack(db)
    agent = await _seed_agent_for_hotel(db, hotel)
    await seed_inventory(db, hotel_id=hotel.id, dept_id=dept.id, item_id=item.id, qty_in_laundry=40)

    resp = await client.get(
        f"/api/v1/live-tracking/hotel/{hotel.id}",
        headers=auth_header(agent),
    )
    body = resp.json()
    dept_data = body["departments"][0]
    assert dept_data["total_weight_kg"] == 20.0  # 40 * 0.5
    assert dept_data["items"][0]["weight_kg"] == 20.0


async def test_live_tracking_excludes_zero_qty(client, db):
    hotel, dept, item = await _seed_full_stack(db)
    agent = await _seed_agent_for_hotel(db, hotel)
    await seed_inventory(db, hotel_id=hotel.id, dept_id=dept.id, item_id=item.id, qty_in_laundry=0)

    resp = await client.get(
        f"/api/v1/live-tracking/hotel/{hotel.id}",
        headers=auth_header(agent),
    )
    assert resp.status_code == 200
    assert resp.json()["departments"] == []


async def test_live_tracking_tenant_scoped(client, db):
    hotel1, dept1, item1 = await _seed_full_stack(db, hotel_name="Hotel A")
    await seed_inventory(db, hotel_id=hotel1.id, dept_id=dept1.id, item_id=item1.id, qty_in_laundry=50)

    hotel2 = await seed_hotel(db, name="Hotel B")
    admin2 = await seed_user(
        db, google_email=f"admin2-{uuid.uuid4().hex[:6]}@test.com",
        role=UserRole.HOTEL_ADMIN, hotel_id=hotel2.id,
    )

    resp = await client.get(
        f"/api/v1/live-tracking/hotel/{hotel1.id}",
        headers=auth_header(admin2),
    )
    assert resp.status_code == 403


# ══════════════════════════════════════════════
# Phase 5.2 — Super Admin Dashboard
# ══════════════════════════════════════════════


async def test_super_admin_dashboard_totals(client, db):
    hotel1, dept1, item1 = await _seed_full_stack(db)
    hotel2, dept2, item2 = await _seed_full_stack(db)
    await seed_inventory(db, hotel_id=hotel1.id, dept_id=dept1.id, item_id=item1.id, qty_in_laundry=30)
    await seed_inventory(db, hotel_id=hotel2.id, dept_id=dept2.id, item_id=item2.id, qty_in_laundry=20)

    admin = await seed_user(db, google_email=f"sa-{uuid.uuid4().hex[:6]}@test.com", role=UserRole.SUPER_ADMIN)

    resp = await client.get(
        "/api/v1/dashboards/super-admin",
        headers=auth_header(admin),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_items_in_laundry"] == 50
    assert body["total_hotels"] == 2


async def test_super_admin_dashboard_includes_weight(client, db):
    hotel, dept, item = await _seed_full_stack(db)
    await seed_inventory(db, hotel_id=hotel.id, dept_id=dept.id, item_id=item.id, qty_in_laundry=40)
    admin = await seed_user(db, google_email=f"sa-{uuid.uuid4().hex[:6]}@test.com", role=UserRole.SUPER_ADMIN)

    resp = await client.get(
        "/api/v1/dashboards/super-admin",
        headers=auth_header(admin),
    )
    body = resp.json()
    assert "total_weight_in_laundry_kg" in body
    assert body["total_weight_in_laundry_kg"] == 20.0  # 40 * 0.5


async def test_super_admin_dashboard_recent_challans(client, db):
    hotel, dept, item = await _seed_full_stack(db)
    agent = await _seed_agent_for_hotel(db, hotel)
    admin = await seed_user(db, google_email=f"sa-{uuid.uuid4().hex[:6]}@test.com", role=UserRole.SUPER_ADMIN)

    await client.post(
        "/api/v1/challans/pickup",
        json={
            "challan_number": _cn(),
            "hotel_id": str(hotel.id),
            "departments": [{
                "dept_id": str(dept.id),
                "items": [{"item_id": str(item.id), "qty": 10}],
            }],
        },
        headers=auth_header(agent),
    )

    resp = await client.get(
        "/api/v1/dashboards/super-admin",
        headers=auth_header(admin),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["recent_challans"]) >= 1
    assert body["recent_challans"][0]["hotel_name"] == hotel.name


async def test_dashboard_requires_super_admin(client, db):
    hotel = await seed_hotel(db, name=f"Hotel-{uuid.uuid4().hex[:6]}")
    admin = await seed_user(
        db, google_email=f"ha-{uuid.uuid4().hex[:6]}@test.com",
        role=UserRole.HOTEL_ADMIN, hotel_id=hotel.id,
    )

    resp = await client.get(
        "/api/v1/dashboards/super-admin",
        headers=auth_header(admin),
    )
    assert resp.status_code == 403


# ══════════════════════════════════════════════
# Phase 5.3 — Damage / Quality Control
# ══════════════════════════════════════════════


async def test_damage_report_per_item(client, db):
    hotel, dept, item = await _seed_full_stack(db)
    agent = await _seed_agent_for_hotel(db, hotel)
    admin = await seed_user(db, google_email=f"sa-{uuid.uuid4().hex[:6]}@test.com", role=UserRole.SUPER_ADMIN)
    cn = _cn()

    await client.post(
        "/api/v1/challans/pickup",
        json={
            "challan_number": cn,
            "hotel_id": str(hotel.id),
            "departments": [{
                "dept_id": str(dept.id),
                "items": [{"item_id": str(item.id), "qty": 50, "damaged_qty": 5}],
            }],
        },
        headers=auth_header(agent),
    )
    await client.post(
        "/api/v1/challans/delivery",
        json={
            "challan_number": cn,
            "hotel_id": str(hotel.id),
            "departments": [{
                "dept_id": str(dept.id),
                "items": [{"item_id": str(item.id), "qty": 20, "damaged_qty": 8}],
            }],
        },
        headers=auth_header(agent),
    )

    resp = await client.get(
        "/api/v1/quality-control/damages",
        headers=auth_header(admin),
    )
    assert resp.status_code == 200
    body = resp.json()
    matching = [r for r in body["challan_damage_summary"] if r["item_id"] == str(item.id)]
    assert len(matching) == 1
    assert matching[0]["net_damage"] == 3


async def test_damage_report_all_time_totals(client, db):
    hotel, dept, item = await _seed_full_stack(db)
    admin = await seed_user(db, google_email=f"sa-{uuid.uuid4().hex[:6]}@test.com", role=UserRole.SUPER_ADMIN)

    await seed_inventory(
        db, hotel_id=hotel.id, dept_id=dept.id, item_id=item.id,
        qty_in_laundry=10, total_damaged_by_laundry=7,
    )

    resp = await client.get(
        "/api/v1/quality-control/damages",
        headers=auth_header(admin),
    )
    assert resp.status_code == 200
    body = resp.json()
    matching = [r for r in body["all_time_totals"] if r["item_id"] == str(item.id)]
    assert len(matching) == 1
    assert matching[0]["total_damaged_by_laundry"] == 7


async def test_damage_report_filter_by_date(client, db):
    hotel, dept, item = await _seed_full_stack(db)
    agent = await _seed_agent_for_hotel(db, hotel)
    admin = await seed_user(db, google_email=f"sa-{uuid.uuid4().hex[:6]}@test.com", role=UserRole.SUPER_ADMIN)
    cn = _cn()

    await client.post(
        "/api/v1/challans/pickup",
        json={
            "challan_number": cn,
            "hotel_id": str(hotel.id),
            "departments": [{
                "dept_id": str(dept.id),
                "items": [{"item_id": str(item.id), "qty": 30, "damaged_qty": 2}],
            }],
        },
        headers=auth_header(agent),
    )
    await client.post(
        "/api/v1/challans/delivery",
        json={
            "challan_number": cn,
            "hotel_id": str(hotel.id),
            "departments": [{
                "dept_id": str(dept.id),
                "items": [{"item_id": str(item.id), "qty": 10, "damaged_qty": 5}],
            }],
        },
        headers=auth_header(agent),
    )

    today = datetime.now(timezone.utc).date()
    resp = await client.get(
        f"/api/v1/quality-control/damages?start_date={today}&end_date={today}",
        headers=auth_header(admin),
    )
    assert resp.status_code == 200
    body = resp.json()
    matching = [r for r in body["challan_damage_summary"] if r["item_id"] == str(item.id)]
    assert len(matching) == 1

    future = (today + timedelta(days=30)).isoformat()
    resp2 = await client.get(
        f"/api/v1/quality-control/damages?start_date={future}&end_date={future}",
        headers=auth_header(admin),
    )
    assert resp2.json()["challan_damage_summary"] == []
