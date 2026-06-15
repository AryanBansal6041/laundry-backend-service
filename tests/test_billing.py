import pytest
from datetime import date

from app.models.department import BillingType, WeightSource
from app.models.user import UserRole

from tests.conftest import (
    auth_header,
    seed_department,
    seed_dept_item_link,
    seed_hotel,
    seed_item,
    seed_mapping,
    seed_user,
)

pytestmark = pytest.mark.asyncio(loop_scope="session")

TODAY = date.today().isoformat()


# ── Helpers ──


async def _seed_billing(db, billing_type=BillingType.WEIGHT, weight_source=WeightSource.SOILED):
    hotel = await seed_hotel(db, name="BillingHotel")
    sa = await seed_user(db, google_email="sa_bill@test.com", role=UserRole.SUPER_ADMIN)
    agent = await seed_user(db, google_email="agent_bill@test.com", role=UserRole.SERVICE_AGENT)
    await seed_mapping(db, agent.id, hotel.id)
    dept = await seed_department(db, hotel.id, "Housekeeping", billing_type, price_per_kg=3.0, weight_source=weight_source)
    item = await seed_item(db, "Bedsheet")
    await seed_dept_item_link(db, dept.id, item.id, price_per_piece=1.5, calculated_weight=0.5)
    return hotel, sa, agent, dept, item


def _pickup(hotel_id, dept_id, item_id, cn="CN-B1", qty=50, soiled_weight=25.0):
    return {
        "challan_number": cn,
        "hotel_id": str(hotel_id),
        "departments": [{
            "dept_id": str(dept_id),
            "soiled_weight": soiled_weight,
            "items": [{"item_id": str(item_id), "qty": qty, "damaged_qty": 0}],
        }],
    }


def _delivery(hotel_id, dept_id, item_id, cn="CN-B1", qty=45, fresh_weight=23.0):
    return {
        "challan_number": cn,
        "hotel_id": str(hotel_id),
        "departments": [{
            "dept_id": str(dept_id),
            "fresh_weight": fresh_weight,
            "items": [{"item_id": str(item_id), "qty": qty, "damaged_qty": 0}],
        }],
    }


# ── Summary billing tests ──


async def test_weight_billing_soiled(client, db):
    hotel, sa, agent, dept, item = await _seed_billing(db)
    headers = auth_header(agent)
    await client.post("/api/v1/challans/pickup", json=_pickup(hotel.id, dept.id, item.id), headers=headers)
    resp = await client.get(
        f"/api/v1/reports/billing?start_date={TODAY}&end_date={TODAY}",
        headers=auth_header(sa),
    )
    assert resp.status_code == 200
    data = resp.json()
    dept_data = data["hotels"][0]["departments"][0]
    assert dept_data["soiled_weight_kg"] == 25.0
    assert dept_data["soiled_subtotal"] == 75.0  # 25 * 3


async def test_weight_billing_calculated(client, db):
    hotel, sa, agent, dept, item = await _seed_billing(db, weight_source=WeightSource.CALCULATED)
    headers = auth_header(agent)
    await client.post("/api/v1/challans/pickup", json=_pickup(hotel.id, dept.id, item.id), headers=headers)
    resp = await client.get(
        f"/api/v1/reports/billing?start_date={TODAY}&end_date={TODAY}",
        headers=auth_header(sa),
    )
    data = resp.json()
    dept_data = data["hotels"][0]["departments"][0]
    assert dept_data["calculated_weight_kg"] == 25.0  # 50 * 0.5
    assert dept_data["calculated_subtotal"] == 75.0   # 25 * 3
    assert dept_data["subtotal"] == 75.0


async def test_weight_billing_fresh_mode(client, db):
    hotel, sa, agent, dept, item = await _seed_billing(db)
    headers = auth_header(agent)
    await client.post("/api/v1/challans/pickup", json=_pickup(hotel.id, dept.id, item.id), headers=headers)
    await client.post("/api/v1/challans/delivery", json=_delivery(hotel.id, dept.id, item.id, fresh_weight=23.0), headers=headers)

    resp = await client.get(
        f"/api/v1/reports/billing?start_date={TODAY}&end_date={TODAY}&weight_mode=FRESH",
        headers=auth_header(sa),
    )
    data = resp.json()
    dept_data = data["hotels"][0]["departments"][0]
    assert dept_data["fresh_weight_kg"] == 23.0
    assert dept_data["fresh_subtotal"] == 69.0  # 23 * 3
    assert dept_data["subtotal"] == 69.0


async def test_billing_always_returns_all_weights(client, db):
    hotel, sa, agent, dept, item = await _seed_billing(db)
    headers = auth_header(agent)
    await client.post("/api/v1/challans/pickup", json=_pickup(hotel.id, dept.id, item.id), headers=headers)
    await client.post("/api/v1/challans/delivery", json=_delivery(hotel.id, dept.id, item.id), headers=headers)

    resp = await client.get(
        f"/api/v1/reports/billing?start_date={TODAY}&end_date={TODAY}",
        headers=auth_header(sa),
    )
    dept_data = resp.json()["hotels"][0]["departments"][0]
    assert "soiled_weight_kg" in dept_data
    assert "calculated_weight_kg" in dept_data
    assert "fresh_weight_kg" in dept_data
    assert "soiled_subtotal" in dept_data
    assert "calculated_subtotal" in dept_data
    assert "fresh_subtotal" in dept_data


async def test_piece_billing(client, db):
    hotel, sa, agent, dept, item = await _seed_billing(db, billing_type=BillingType.PIECE, weight_source=None)
    headers = auth_header(agent)
    await client.post("/api/v1/challans/pickup", json=_pickup(hotel.id, dept.id, item.id, qty=100), headers=headers)
    resp = await client.get(
        f"/api/v1/reports/billing?start_date={TODAY}&end_date={TODAY}",
        headers=auth_header(sa),
    )
    dept_data = resp.json()["hotels"][0]["departments"][0]
    assert dept_data["billing_type"] == "PIECE"
    assert dept_data["items"][0]["quantity"] == 100
    assert dept_data["items"][0]["rate"] == 1.5
    assert dept_data["items"][0]["subtotal"] == 150.0


async def test_billing_hotel_filter(client, db):
    hotel_a = await seed_hotel(db, name="A")
    hotel_b = await seed_hotel(db, name="B")
    sa = await seed_user(db, google_email="sa_filt@test.com", role=UserRole.SUPER_ADMIN)
    agent = await seed_user(db, google_email="ag_filt@test.com", role=UserRole.SERVICE_AGENT)
    await seed_mapping(db, agent.id, hotel_a.id)
    dept_a = await seed_department(db, hotel_a.id, "D1")
    item = await seed_item(db, "Sheet")
    await seed_dept_item_link(db, dept_a.id, item.id, calculated_weight=0.5)

    await client.post(
        "/api/v1/challans/pickup",
        json=_pickup(hotel_a.id, dept_a.id, item.id, cn="CN-FA"),
        headers=auth_header(agent),
    )

    resp = await client.get(
        f"/api/v1/reports/billing?start_date={TODAY}&end_date={TODAY}&hotel_id={hotel_b.id}",
        headers=auth_header(sa),
    )
    assert resp.status_code == 200
    assert len(resp.json()["hotels"][0]["departments"]) == 0


async def test_billing_response_shape(client, db):
    hotel, sa, agent, dept, item = await _seed_billing(db)
    headers = auth_header(agent)
    await client.post("/api/v1/challans/pickup", json=_pickup(hotel.id, dept.id, item.id), headers=headers)
    resp = await client.get(
        f"/api/v1/reports/billing?start_date={TODAY}&end_date={TODAY}",
        headers=auth_header(sa),
    )
    data = resp.json()
    assert "period" in data
    assert "hotels" in data
    h = data["hotels"][0]
    assert "hotel_name" in h
    assert "departments" in h
    assert "damage_liability" in h
    assert "grand_total" in h


# ── Detailed billing tests ──


async def test_detailed_billing_structure(client, db):
    hotel, sa, agent, dept, item = await _seed_billing(db)
    headers = auth_header(agent)
    await client.post("/api/v1/challans/pickup", json=_pickup(hotel.id, dept.id, item.id, cn="CN-D1"), headers=headers)
    await client.post("/api/v1/challans/pickup", json=_pickup(hotel.id, dept.id, item.id, cn="CN-D2", qty=30, soiled_weight=15.0), headers=headers)

    resp = await client.get(
        f"/api/v1/reports/billing?start_date={TODAY}&end_date={TODAY}&view=detailed",
        headers=auth_header(sa),
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "hotels" in data
    h = data["hotels"][0]
    assert "challans" in h
    assert len(h["challans"]) == 2
    c = h["challans"][0]
    assert "challan_number" in c
    assert "challan_type" in c
    assert "departments" in c
    assert "challan_total" in c


async def test_detailed_billing_challan_totals(client, db):
    hotel, sa, agent, dept, item = await _seed_billing(db, billing_type=BillingType.PIECE, weight_source=None)
    headers = auth_header(agent)
    await client.post("/api/v1/challans/pickup", json=_pickup(hotel.id, dept.id, item.id, cn="CN-DT1", qty=100), headers=headers)

    resp = await client.get(
        f"/api/v1/reports/billing?start_date={TODAY}&end_date={TODAY}&view=detailed",
        headers=auth_header(sa),
    )
    data = resp.json()
    c = data["hotels"][0]["challans"][0]
    dept_sub = sum(d["subtotal"] for d in c["departments"])
    assert c["challan_total"] == dept_sub


async def test_detailed_billing_grand_total(client, db):
    hotel, sa, agent, dept, item = await _seed_billing(db, billing_type=BillingType.PIECE, weight_source=None)
    headers = auth_header(agent)
    await client.post("/api/v1/challans/pickup", json=_pickup(hotel.id, dept.id, item.id, cn="CN-GT1", qty=100), headers=headers)

    resp = await client.get(
        f"/api/v1/reports/billing?start_date={TODAY}&end_date={TODAY}&view=detailed",
        headers=auth_header(sa),
    )
    data = resp.json()
    h = data["hotels"][0]
    challan_sum = sum(c["challan_total"] for c in h["challans"])
    assert h["grand_total"] == challan_sum - h["damage_liability"]
