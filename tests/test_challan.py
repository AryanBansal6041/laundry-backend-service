import pytest
from sqlalchemy import select

from app.models.challan import ChallanDepartment, ChallanItem
from app.models.inventory import LiveInventoryBalance

from tests.conftest import (
    auth_header,
    seed_department,
    seed_dept_item_link,
    seed_hotel,
    seed_item,
    seed_mapping,
    seed_user,
)
from app.models.department import BillingType, WeightSource
from app.models.user import UserRole

pytestmark = pytest.mark.asyncio(loop_scope="session")


# ── Helpers ──


async def _seed_full(db, billing_type=BillingType.WEIGHT):
    hotel = await seed_hotel(db, name="H1")
    agent = await seed_user(db, google_email="agent1@test.com", role=UserRole.SERVICE_AGENT)
    sa = await seed_user(db, google_email="sa@test.com", role=UserRole.SUPER_ADMIN)
    await seed_mapping(db, agent.id, hotel.id)
    dept = await seed_department(db, hotel.id, "Housekeeping", billing_type=billing_type, price_per_kg=3.0)
    item = await seed_item(db, "Bedsheet")
    await seed_dept_item_link(db, dept.id, item.id, price_per_piece=1.5, calculated_weight=0.5)
    return hotel, agent, sa, dept, item


async def _seed_multi_dept(db):
    """Seed hotel with 2 departments and 1 item each."""
    hotel = await seed_hotel(db, name="MultiDept")
    agent = await seed_user(db, google_email="agent_md@test.com", role=UserRole.SERVICE_AGENT)
    sa = await seed_user(db, google_email="sa_md@test.com", role=UserRole.SUPER_ADMIN)
    await seed_mapping(db, agent.id, hotel.id)
    dept_hk = await seed_department(db, hotel.id, "Housekeeping", BillingType.WEIGHT, price_per_kg=3.0)
    dept_rest = await seed_department(db, hotel.id, "Restaurant", BillingType.PIECE, price_per_kg=None, weight_source=None)
    item_bed = await seed_item(db, "Bedsheet")
    item_nap = await seed_item(db, "Napkin")
    await seed_dept_item_link(db, dept_hk.id, item_bed.id, calculated_weight=0.5)
    await seed_dept_item_link(db, dept_rest.id, item_nap.id, price_per_piece=0.75)
    return hotel, agent, sa, dept_hk, dept_rest, item_bed, item_nap


def _pickup_payload(hotel_id, dept_id, item_id, cn="CN-001", qty=50, damaged=2, soiled_weight=25.0):
    return {
        "challan_number": cn,
        "hotel_id": str(hotel_id),
        "departments": [{
            "dept_id": str(dept_id),
            "soiled_weight": soiled_weight,
            "items": [{"item_id": str(item_id), "qty": qty, "damaged_qty": damaged}],
        }],
    }


def _delivery_payload(hotel_id, dept_id, item_id, cn="CN-001", qty=45, damaged=5, fresh_weight=24.0):
    return {
        "challan_number": cn,
        "hotel_id": str(hotel_id),
        "departments": [{
            "dept_id": str(dept_id),
            "fresh_weight": fresh_weight,
            "items": [{"item_id": str(item_id), "qty": qty, "damaged_qty": damaged}],
        }],
    }


def _multi_dept_pickup(hotel_id, dept_hk, dept_rest, item_bed, item_nap, cn="CN-MD-001"):
    return {
        "challan_number": cn,
        "hotel_id": str(hotel_id),
        "departments": [
            {
                "dept_id": str(dept_hk),
                "soiled_weight": 25.5,
                "items": [{"item_id": str(item_bed), "qty": 50, "damaged_qty": 2}],
            },
            {
                "dept_id": str(dept_rest),
                "items": [{"item_id": str(item_nap), "qty": 500, "damaged_qty": 0}],
            },
        ],
    }


# ── Pickup tests ──


async def test_pickup_adds_qty_to_ledger(client, db):
    hotel, agent, _, dept, item = await _seed_full(db)
    headers = auth_header(agent)
    resp = await client.post("/api/v1/challans/pickup", json=_pickup_payload(hotel.id, dept.id, item.id), headers=headers)
    assert resp.status_code == 201
    r = await db.execute(
        select(LiveInventoryBalance).where(
            LiveInventoryBalance.hotel_id == hotel.id,
            LiveInventoryBalance.item_id == item.id,
        )
    )
    bal = r.scalar_one()
    assert bal.qty_in_laundry == 50


async def test_pickup_response_shape(client, db):
    hotel, agent, _, dept, item = await _seed_full(db)
    headers = auth_header(agent)
    resp = await client.post("/api/v1/challans/pickup", json=_pickup_payload(hotel.id, dept.id, item.id), headers=headers)
    data = resp.json()
    assert data["challan_type"] == "PICKUP"
    assert data["challan_number"] == "CN-001"
    assert len(data["departments"]) == 1
    assert data["departments"][0]["dept_id"] == str(dept.id)
    assert data["departments"][0]["soiled_weight"] == "25.0"
    assert len(data["departments"][0]["items"]) == 1
    assert data["departments"][0]["items"][0]["qty"] == 50


async def test_duplicate_pickup_rejected(client, db):
    hotel, agent, _, dept, item = await _seed_full(db)
    headers = auth_header(agent)
    payload = _pickup_payload(hotel.id, dept.id, item.id)
    await client.post("/api/v1/challans/pickup", json=payload, headers=headers)
    resp = await client.post("/api/v1/challans/pickup", json=payload, headers=headers)
    assert resp.status_code == 500


# ── Multi-department pickup tests ──


async def test_multi_dept_pickup(client, db):
    hotel, agent, _, dept_hk, dept_rest, item_bed, item_nap = await _seed_multi_dept(db)
    headers = auth_header(agent)
    payload = _multi_dept_pickup(hotel.id, dept_hk.id, dept_rest.id, item_bed.id, item_nap.id)
    resp = await client.post("/api/v1/challans/pickup", json=payload, headers=headers)
    assert resp.status_code == 201
    data = resp.json()
    assert len(data["departments"]) == 2

    # Verify ledger for both departments
    r1 = await db.execute(
        select(LiveInventoryBalance).where(
            LiveInventoryBalance.hotel_id == hotel.id,
            LiveInventoryBalance.dept_id == dept_hk.id,
            LiveInventoryBalance.item_id == item_bed.id,
        )
    )
    assert r1.scalar_one().qty_in_laundry == 50

    r2 = await db.execute(
        select(LiveInventoryBalance).where(
            LiveInventoryBalance.hotel_id == hotel.id,
            LiveInventoryBalance.dept_id == dept_rest.id,
            LiveInventoryBalance.item_id == item_nap.id,
        )
    )
    assert r2.scalar_one().qty_in_laundry == 500


async def test_multi_dept_delivery(client, db):
    hotel, agent, _, dept_hk, dept_rest, item_bed, item_nap = await _seed_multi_dept(db)
    headers = auth_header(agent)

    # Pickup first
    pickup = _multi_dept_pickup(hotel.id, dept_hk.id, dept_rest.id, item_bed.id, item_nap.id)
    await client.post("/api/v1/challans/pickup", json=pickup, headers=headers)

    # Delivery
    delivery = {
        "challan_number": "CN-MD-001",
        "hotel_id": str(hotel.id),
        "departments": [
            {
                "dept_id": str(dept_hk.id),
                "fresh_weight": 24.0,
                "items": [{"item_id": str(item_bed.id), "qty": 45, "damaged_qty": 5}],
            },
            {
                "dept_id": str(dept_rest.id),
                "items": [{"item_id": str(item_nap.id), "qty": 480, "damaged_qty": 20}],
            },
        ],
    }
    resp = await client.post("/api/v1/challans/delivery", json=delivery, headers=headers)
    assert resp.status_code == 201
    data = resp.json()
    assert len(data["departments"]) == 2

    r1 = await db.execute(
        select(LiveInventoryBalance).where(
            LiveInventoryBalance.hotel_id == hotel.id,
            LiveInventoryBalance.dept_id == dept_hk.id,
            LiveInventoryBalance.item_id == item_bed.id,
        )
    )
    bal_hk = r1.scalar_one()
    assert bal_hk.qty_in_laundry == 5

    r2 = await db.execute(
        select(LiveInventoryBalance).where(
            LiveInventoryBalance.hotel_id == hotel.id,
            LiveInventoryBalance.dept_id == dept_rest.id,
            LiveInventoryBalance.item_id == item_nap.id,
        )
    )
    bal_rest = r2.scalar_one()
    assert bal_rest.qty_in_laundry == 20


async def test_multi_dept_over_delivery_rejected(client, db):
    """Over-delivery in one dept rejects the entire request."""
    hotel, agent, _, dept_hk, dept_rest, item_bed, item_nap = await _seed_multi_dept(db)
    headers = auth_header(agent)

    pickup = _multi_dept_pickup(hotel.id, dept_hk.id, dept_rest.id, item_bed.id, item_nap.id)
    await client.post("/api/v1/challans/pickup", json=pickup, headers=headers)

    delivery = {
        "challan_number": "CN-MD-001",
        "hotel_id": str(hotel.id),
        "departments": [
            {
                "dept_id": str(dept_hk.id),
                "items": [{"item_id": str(item_bed.id), "qty": 999, "damaged_qty": 0}],
            },
            {
                "dept_id": str(dept_rest.id),
                "items": [{"item_id": str(item_nap.id), "qty": 480, "damaged_qty": 0}],
            },
        ],
    }
    resp = await client.post("/api/v1/challans/delivery", json=delivery, headers=headers)
    assert resp.status_code == 400


# ── Delivery tests ──


async def test_delivery_subtracts_qty(client, db):
    hotel, agent, _, dept, item = await _seed_full(db)
    headers = auth_header(agent)
    await client.post("/api/v1/challans/pickup", json=_pickup_payload(hotel.id, dept.id, item.id), headers=headers)
    resp = await client.post("/api/v1/challans/delivery", json=_delivery_payload(hotel.id, dept.id, item.id), headers=headers)
    assert resp.status_code == 201
    r = await db.execute(
        select(LiveInventoryBalance).where(
            LiveInventoryBalance.hotel_id == hotel.id,
            LiveInventoryBalance.item_id == item.id,
        )
    )
    assert r.scalar_one().qty_in_laundry == 5


async def test_delivery_requires_pickup(client, db):
    hotel, agent, _, dept, item = await _seed_full(db)
    headers = auth_header(agent)
    resp = await client.post("/api/v1/challans/delivery", json=_delivery_payload(hotel.id, dept.id, item.id), headers=headers)
    assert resp.status_code == 400


async def test_over_delivery_rejected(client, db):
    hotel, agent, _, dept, item = await _seed_full(db)
    headers = auth_header(agent)
    await client.post("/api/v1/challans/pickup", json=_pickup_payload(hotel.id, dept.id, item.id, qty=30), headers=headers)
    resp = await client.post("/api/v1/challans/delivery", json=_delivery_payload(hotel.id, dept.id, item.id, qty=50), headers=headers)
    assert resp.status_code == 400


async def test_delivery_fresh_weight_stored(client, db):
    hotel, agent, _, dept, item = await _seed_full(db)
    headers = auth_header(agent)
    await client.post("/api/v1/challans/pickup", json=_pickup_payload(hotel.id, dept.id, item.id), headers=headers)
    resp = await client.post(
        "/api/v1/challans/delivery",
        json=_delivery_payload(hotel.id, dept.id, item.id, fresh_weight=23.5),
        headers=headers,
    )
    data = resp.json()
    assert data["departments"][0]["fresh_weight"] == "23.5"


async def test_damage_delta_computed(client, db):
    hotel, agent, _, dept, item = await _seed_full(db)
    headers = auth_header(agent)
    await client.post("/api/v1/challans/pickup", json=_pickup_payload(hotel.id, dept.id, item.id, damaged=2), headers=headers)
    resp = await client.post("/api/v1/challans/delivery", json=_delivery_payload(hotel.id, dept.id, item.id, damaged=5), headers=headers)
    assert resp.status_code == 201
    r = await db.execute(
        select(LiveInventoryBalance).where(
            LiveInventoryBalance.hotel_id == hotel.id,
            LiveInventoryBalance.item_id == item.id,
        )
    )
    bal = r.scalar_one()
    assert bal.total_damaged_by_laundry == 3  # max(0, 5-2) = 3


async def test_no_extra_damage_when_pickup_damaged_higher(client, db):
    hotel, agent, _, dept, item = await _seed_full(db)
    headers = auth_header(agent)
    await client.post("/api/v1/challans/pickup", json=_pickup_payload(hotel.id, dept.id, item.id, damaged=10), headers=headers)
    resp = await client.post("/api/v1/challans/delivery", json=_delivery_payload(hotel.id, dept.id, item.id, damaged=5), headers=headers)
    assert resp.status_code == 201
    r = await db.execute(
        select(LiveInventoryBalance).where(
            LiveInventoryBalance.hotel_id == hotel.id,
            LiveInventoryBalance.item_id == item.id,
        )
    )
    assert r.scalar_one().total_damaged_by_laundry == 0  # max(0, 5-10) = 0


# ── History & pending ──


async def test_paginated_history(client, db):
    hotel, agent, _, dept, item = await _seed_full(db)
    headers = auth_header(agent)
    for i in range(3):
        await client.post(
            "/api/v1/challans/pickup",
            json=_pickup_payload(hotel.id, dept.id, item.id, cn=f"CN-{i}", qty=10),
            headers=headers,
        )
    resp = await client.get(f"/api/v1/challans/hotel/{hotel.id}?page=1&page_size=2", headers=headers)
    data = resp.json()
    assert data["total"] == 3
    assert len(data["items"]) == 2


async def test_filter_by_type(client, db):
    hotel, agent, _, dept, item = await _seed_full(db)
    headers = auth_header(agent)
    await client.post("/api/v1/challans/pickup", json=_pickup_payload(hotel.id, dept.id, item.id), headers=headers)
    await client.post("/api/v1/challans/delivery", json=_delivery_payload(hotel.id, dept.id, item.id), headers=headers)
    resp = await client.get(f"/api/v1/challans/hotel/{hotel.id}?challan_type=PICKUP", headers=headers)
    assert resp.json()["total"] == 1


async def test_tenant_scoping_on_history(client, db):
    hotel_a = await seed_hotel(db, name="A")
    hotel_b = await seed_hotel(db, name="B")
    admin_a = await seed_user(db, google_email="admin_a@test.com", role=UserRole.HOTEL_ADMIN, hotel_id=hotel_a.id)
    resp = await client.get(f"/api/v1/challans/hotel/{hotel_b.id}", headers=auth_header(admin_a))
    assert resp.status_code == 403


async def test_pending_deliveries(client, db):
    hotel, agent, _, dept, item = await _seed_full(db)
    headers = auth_header(agent)
    await client.post("/api/v1/challans/pickup", json=_pickup_payload(hotel.id, dept.id, item.id, cn="CN-P1"), headers=headers)
    await client.post("/api/v1/challans/pickup", json=_pickup_payload(hotel.id, dept.id, item.id, cn="CN-P2", qty=10), headers=headers)
    # Deliver only CN-P1
    await client.post("/api/v1/challans/delivery", json=_delivery_payload(hotel.id, dept.id, item.id, cn="CN-P1", qty=45), headers=headers)
    resp = await client.get(f"/api/v1/challans/hotel/{hotel.id}/pending-deliveries", headers=headers)
    data = resp.json()
    assert len(data) == 1
    assert data[0]["challan_number"] == "CN-P2"
    # Verify departments and items are included
    assert len(data[0]["departments"]) == 1
    assert len(data[0]["departments"][0]["items"]) == 1


# ── Edit tests ──


async def test_edit_pickup_updates_ledger(client, db):
    hotel, agent, sa, dept, item = await _seed_full(db)
    headers = auth_header(sa)
    resp = await client.post("/api/v1/challans/pickup", json=_pickup_payload(hotel.id, dept.id, item.id, qty=50), headers=headers)
    challan_id = resp.json()["id"]

    edit = {
        "departments": [{
            "dept_id": str(dept.id),
            "soiled_weight": 30.0,
            "items": [{"item_id": str(item.id), "qty": 80, "damaged_qty": 0}],
        }],
    }
    resp2 = await client.patch(f"/api/v1/challans/{challan_id}", json=edit, headers=headers)
    assert resp2.status_code == 200

    r = await db.execute(
        select(LiveInventoryBalance)
        .where(
            LiveInventoryBalance.hotel_id == hotel.id,
            LiveInventoryBalance.item_id == item.id,
        )
        .execution_options(populate_existing=True)
    )
    assert r.scalar_one().qty_in_laundry == 80


async def test_edit_delivery_reverses_and_reapplies(client, db):
    hotel, agent, sa, dept, item = await _seed_full(db)
    headers = auth_header(sa)
    await client.post("/api/v1/challans/pickup", json=_pickup_payload(hotel.id, dept.id, item.id, qty=100, damaged=2), headers=headers)
    resp = await client.post("/api/v1/challans/delivery", json=_delivery_payload(hotel.id, dept.id, item.id, qty=40, damaged=5), headers=headers)
    challan_id = resp.json()["id"]

    edit = {
        "departments": [{
            "dept_id": str(dept.id),
            "fresh_weight": 20.0,
            "items": [{"item_id": str(item.id), "qty": 30, "damaged_qty": 7}],
        }],
    }
    resp2 = await client.patch(f"/api/v1/challans/{challan_id}", json=edit, headers=headers)
    assert resp2.status_code == 200

    r = await db.execute(
        select(LiveInventoryBalance)
        .where(
            LiveInventoryBalance.hotel_id == hotel.id,
            LiveInventoryBalance.item_id == item.id,
        )
        .execution_options(populate_existing=True)
    )
    bal = r.scalar_one()
    assert bal.qty_in_laundry == 70  # 100 - 30 = 70
    assert bal.total_damaged_by_laundry == 5  # max(0, 7-2)


async def test_edit_24h_rule(client, db):
    hotel, agent, _, dept, item = await _seed_full(db)
    headers_agent = auth_header(agent)
    resp = await client.post("/api/v1/challans/pickup", json=_pickup_payload(hotel.id, dept.id, item.id), headers=headers_agent)
    challan_id = resp.json()["id"]

    # Agent can edit within 24h
    edit = {
        "departments": [{
            "dept_id": str(dept.id),
            "soiled_weight": 30.0,
            "items": [{"item_id": str(item.id), "qty": 55, "damaged_qty": 1}],
        }],
    }
    resp2 = await client.patch(f"/api/v1/challans/{challan_id}", json=edit, headers=headers_agent)
    assert resp2.status_code == 200


async def test_multi_dept_edit(client, db):
    hotel, agent, sa, dept_hk, dept_rest, item_bed, item_nap = await _seed_multi_dept(db)
    headers = auth_header(sa)

    pickup = _multi_dept_pickup(hotel.id, dept_hk.id, dept_rest.id, item_bed.id, item_nap.id)
    resp = await client.post("/api/v1/challans/pickup", json=pickup, headers=headers)
    challan_id = resp.json()["id"]

    # Edit: change HK qty 50->60, Restaurant qty 500->400
    edit = {
        "departments": [
            {
                "dept_id": str(dept_hk.id),
                "soiled_weight": 30.0,
                "items": [{"item_id": str(item_bed.id), "qty": 60, "damaged_qty": 3}],
            },
            {
                "dept_id": str(dept_rest.id),
                "items": [{"item_id": str(item_nap.id), "qty": 400, "damaged_qty": 0}],
            },
        ],
    }
    resp2 = await client.patch(f"/api/v1/challans/{challan_id}", json=edit, headers=headers)
    assert resp2.status_code == 200

    r1 = await db.execute(
        select(LiveInventoryBalance)
        .where(
            LiveInventoryBalance.hotel_id == hotel.id,
            LiveInventoryBalance.dept_id == dept_hk.id,
            LiveInventoryBalance.item_id == item_bed.id,
        )
        .execution_options(populate_existing=True)
    )
    assert r1.scalar_one().qty_in_laundry == 60

    r2 = await db.execute(
        select(LiveInventoryBalance)
        .where(
            LiveInventoryBalance.hotel_id == hotel.id,
            LiveInventoryBalance.dept_id == dept_rest.id,
            LiveInventoryBalance.item_id == item_nap.id,
        )
        .execution_options(populate_existing=True)
    )
    assert r2.scalar_one().qty_in_laundry == 400


# ── Validation tests ──


async def test_qty_must_be_positive(client, db):
    hotel, agent, _, dept, item = await _seed_full(db)
    headers = auth_header(agent)
    payload = {
        "challan_number": "CN-BAD",
        "hotel_id": str(hotel.id),
        "departments": [{
            "dept_id": str(dept.id),
            "items": [{"item_id": str(item.id), "qty": 0, "damaged_qty": 0}],
        }],
    }
    resp = await client.post("/api/v1/challans/pickup", json=payload, headers=headers)
    assert resp.status_code == 422
