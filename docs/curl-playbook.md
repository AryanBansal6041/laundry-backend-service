# Manual cURL Test Playbook — Full Business Flow

A step-by-step curl playbook that walks through the entire business flow against a running local server, with DB inspection queries after each phase. Execute one curl at a time, inspect the DB at your pace.

---

## Prerequisites

Start the server and ensure a clean database:

```bash
# Terminal 1: Start the server
cd /Users/aryan.bansal/work2/Laundry/laundry-backend-service
source venv/bin/activate
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

```bash
# Terminal 2: Reset DB (drop and recreate all tables)
cd /Users/aryan.bansal/work2/Laundry/laundry-backend-service
source venv/bin/activate
alembic downgrade base
alembic upgrade head
```

### How to Inspect the DB

Use `psql` in Terminal 2 at any point:

```bash
# Connect to the DB
psql -U laundro_user -d laundrotrack -h localhost

# Useful psql commands:
\dt                          -- list all tables
SELECT * FROM users;         -- view users
SELECT * FROM hotels;        -- view hotels
SELECT id, google_email, role, hotel_id, is_active FROM users;  -- concise user view
SELECT * FROM agent_hotel_mappings;
SELECT * FROM departments;
SELECT * FROM items_master;
SELECT * FROM dept_item_config;
SELECT * FROM challans;
SELECT * FROM challan_items;
SELECT * FROM live_inventory_balance;
\q                           -- quit psql
```

Tip: After each phase below, run the suggested `psql` queries to see the data.

---

## Phase 1: Seed the Super Admin

There is no "create first user" API — the Super Admin must be seeded directly.

```bash
# Seed super admin via Python one-liner
cd /Users/aryan.bansal/work2/Laundry/laundry-backend-service
source venv/bin/activate
python -c "
import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from app.core.config import settings
from app.core.security import create_access_token
from app.models.user import User, UserRole

async def seed():
    engine = create_async_engine(settings.DATABASE_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession)
    async with factory() as db:
        user = User(
            google_email='superadmin@laundrotrack.com',
            role=UserRole.SUPER_ADMIN,
            is_active=True,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        token = create_access_token({
            'sub': str(user.id),
            'role': user.role.value,
            'hotel_id': None,
        })
        print(f'Super Admin created: superadmin@laundrotrack.com')
        print(f'Token: {token}')
    await engine.dispose()

asyncio.run(seed())
"
```

> **Note:** With Google Sign-In, you cannot log in via cURL. The seed script above
> prints a JWT token directly. In production, the app sends a Google ID token to
> `POST /api/v1/auth/google` and receives a JWT back.

Save the printed token:

```bash
SA_TOKEN="<paste_token_from_seed_output>"
```

### Verify it works

```bash
curl -s http://localhost:8000/health | python -m json.tool
```

### DB Check

```sql
SELECT id, google_email, role, hotel_id, is_active FROM users;
-- Expected: 1 row (superadmin@laundrotrack.com, SUPER_ADMIN)
```

---

## Phase 2: Create Hotels

### 2.1 Create Hotel Sunrise

```bash
curl -s -X POST http://localhost:8000/api/v1/admin/hotels \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SA_TOKEN" \
  -d '{"name": "Hotel Sunrise", "address": "123 Beach Road, Goa", "contact_number": "9876543210"}' | python -m json.tool
```

Save the hotel ID:

```bash
SUNRISE_ID="<paste_id_from_response>"
```

### 2.2 Create Hotel Grand

```bash
curl -s -X POST http://localhost:8000/api/v1/admin/hotels \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SA_TOKEN" \
  -d '{"name": "Hotel Grand", "address": "456 MG Road, Mumbai", "contact_number": "9876543211"}' | python -m json.tool
```

Save the hotel ID:

```bash
GRAND_ID="<paste_id_from_response>"
```

### 2.3 Verify — List All Hotels

```bash
curl -s http://localhost:8000/api/v1/admin/hotels \
  -H "Authorization: Bearer $SA_TOKEN" | python -m json.tool
```

### DB Check

```sql
SELECT id, name, address FROM hotels;
-- Expected: 2 rows (Hotel Sunrise, Hotel Grand)
```

---

## Phase 3: Create Users and Mappings

### 3.1 Create Hotel Admin for Sunrise

```bash
curl -s -X POST http://localhost:8000/api/v1/admin/users \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SA_TOKEN" \
  -d "{\"google_email\": \"admin_sunrise@hotel.com\", \"role\": \"HOTEL_ADMIN\", \"hotel_id\": \"$SUNRISE_ID\"}" | python -m json.tool
```

Save: `SUNRISE_ADMIN_ID="<paste_id>"`

### 3.2 Create Hotel Admin for Grand

```bash
curl -s -X POST http://localhost:8000/api/v1/admin/users \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SA_TOKEN" \
  -d "{\"google_email\": \"admin_grand@hotel.com\", \"role\": \"HOTEL_ADMIN\", \"hotel_id\": \"$GRAND_ID\"}" | python -m json.tool
```

Save: `GRAND_ADMIN_ID="<paste_id>"`

### 3.3 Create Service Agent for Sunrise

```bash
curl -s -X POST http://localhost:8000/api/v1/admin/users \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SA_TOKEN" \
  -d '{"google_email": "agent_sunrise@hotel.com", "role": "SERVICE_AGENT", "phone": "9000000001"}' | python -m json.tool
```

Save: `SUNRISE_AGENT_ID="<paste_id>"`

### 3.4 Create Service Agent for Grand

```bash
curl -s -X POST http://localhost:8000/api/v1/admin/users \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SA_TOKEN" \
  -d '{"google_email": "agent_grand@hotel.com", "role": "SERVICE_AGENT", "phone": "9000000002"}' | python -m json.tool
```

Save: `GRAND_AGENT_ID="<paste_id>"`

### 3.5 Map Agent to Hotel Sunrise

```bash
curl -s -X POST http://localhost:8000/api/v1/admin/mappings \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SA_TOKEN" \
  -d "{\"agent_id\": \"$SUNRISE_AGENT_ID\", \"hotel_id\": \"$SUNRISE_ID\"}" | python -m json.tool
```

### 3.6 Map Agent to Hotel Grand

```bash
curl -s -X POST http://localhost:8000/api/v1/admin/mappings \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SA_TOKEN" \
  -d "{\"agent_id\": \"$GRAND_AGENT_ID\", \"hotel_id\": \"$GRAND_ID\"}" | python -m json.tool
```

### 3.7 Get Tokens for Each User

> With Google Sign-In, you cannot log in via cURL. Generate tokens using the
> seed script approach, or use the user IDs from above to create tokens:

```bash
cd /Users/aryan.bansal/work2/Laundry/laundry-backend-service
source venv/bin/activate
python -c "
from app.core.security import create_access_token
import sys

users = [
    ('SUNRISE_ADMIN_TOKEN', '$SUNRISE_ADMIN_ID', 'HOTEL_ADMIN', '$SUNRISE_ID'),
    ('GRAND_ADMIN_TOKEN',   '$GRAND_ADMIN_ID',   'HOTEL_ADMIN', '$GRAND_ID'),
    ('SUNRISE_AGENT_TOKEN', '$SUNRISE_AGENT_ID',  'SERVICE_AGENT', None),
    ('GRAND_AGENT_TOKEN',   '$GRAND_AGENT_ID',    'SERVICE_AGENT', None),
]
for name, uid, role, hid in users:
    token = create_access_token({'sub': uid, 'role': role, 'hotel_id': hid})
    print(f'{name}=\"{token}\"')
"
```

Copy the output and paste the token variables into your shell.

### DB Check

```sql
SELECT id, google_email, role, hotel_id FROM users;
-- Expected: 5 rows

SELECT agent_id, hotel_id FROM agent_hotel_mappings;
-- Expected: 2 rows
```

---

## Phase 4: Configure Departments

### 4.1 Sunrise — Housekeeping (WEIGHT, SOILED, 3.00/kg)

```bash
curl -s -X POST "http://localhost:8000/api/v1/setup/hotels/$SUNRISE_ID/departments" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SUNRISE_ADMIN_TOKEN" \
  -d '{"name": "Housekeeping", "billing_type": "WEIGHT", "price_per_kg": 3.00, "weight_source": "SOILED"}' | python -m json.tool
```

Save: `SUNRISE_HK_DEPT="<paste_id>"`

### 4.2 Verify Tenant Scoping — Sunrise Admin tries to create dept in Grand (should fail)

```bash
curl -s -X POST "http://localhost:8000/api/v1/setup/hotels/$GRAND_ID/departments" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SUNRISE_ADMIN_TOKEN" \
  -d '{"name": "Illegal", "billing_type": "WEIGHT", "price_per_kg": 1.00}' | python -m json.tool
# Expected: 403 Forbidden
```

### 4.3 Grand — Housekeeping (WEIGHT, CALCULATED, 2.50/kg)

```bash
curl -s -X POST "http://localhost:8000/api/v1/setup/hotels/$GRAND_ID/departments" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $GRAND_ADMIN_TOKEN" \
  -d '{"name": "Housekeeping", "billing_type": "WEIGHT", "price_per_kg": 2.50, "weight_source": "CALCULATED"}' | python -m json.tool
```

Save: `GRAND_HK_DEPT="<paste_id>"`

### 4.4 Grand — Restaurant (PIECE)

```bash
curl -s -X POST "http://localhost:8000/api/v1/setup/hotels/$GRAND_ID/departments" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $GRAND_ADMIN_TOKEN" \
  -d '{"name": "Restaurant", "billing_type": "PIECE"}' | python -m json.tool
```

Save: `GRAND_REST_DEPT="<paste_id>"`

### 4.5 Grand — Spa (WEIGHT, SOILED, 4.00/kg)

```bash
curl -s -X POST "http://localhost:8000/api/v1/setup/hotels/$GRAND_ID/departments" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $GRAND_ADMIN_TOKEN" \
  -d '{"name": "Spa", "billing_type": "WEIGHT", "price_per_kg": 4.00, "weight_source": "SOILED"}' | python -m json.tool
```

Save: `GRAND_SPA_DEPT="<paste_id>"`

### DB Check

```sql
SELECT id, name, billing_type, price_per_kg, weight_source,
       (SELECT name FROM hotels WHERE id = departments.hotel_id) AS hotel
FROM departments;
-- Expected: 4 rows
```

---

## Phase 5: Create Items and Link to Departments

### 5.1 Create Items (any Hotel Admin can do this)

```bash
# Bedsheet
curl -s -X POST http://localhost:8000/api/v1/setup/items \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SUNRISE_ADMIN_TOKEN" \
  -d '{"name": "Bedsheet"}' | python -m json.tool

BEDSHEET_ID="<paste_id>"

# Towel
curl -s -X POST http://localhost:8000/api/v1/setup/items \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SUNRISE_ADMIN_TOKEN" \
  -d '{"name": "Towel"}' | python -m json.tool

TOWEL_ID="<paste_id>"

# Napkin
curl -s -X POST http://localhost:8000/api/v1/setup/items \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $GRAND_ADMIN_TOKEN" \
  -d '{"name": "Napkin"}' | python -m json.tool

NAPKIN_ID="<paste_id>"

# Bathrobe
curl -s -X POST http://localhost:8000/api/v1/setup/items \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $GRAND_ADMIN_TOKEN" \
  -d '{"name": "Bathrobe"}' | python -m json.tool

BATHROBE_ID="<paste_id>"
```

### 5.2 List All Items

```bash
curl -s http://localhost:8000/api/v1/setup/items \
  -H "Authorization: Bearer $SUNRISE_ADMIN_TOKEN" | python -m json.tool
```

### 5.3 Link Items to Departments

```bash
# Sunrise Housekeeping: Bedsheet (calc_weight=0.5)
curl -s -X POST "http://localhost:8000/api/v1/setup/departments/$SUNRISE_HK_DEPT/items" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SUNRISE_ADMIN_TOKEN" \
  -d "{\"item_id\": \"$BEDSHEET_ID\", \"calculated_weight\": 0.5}" | python -m json.tool

# Sunrise Housekeeping: Towel (calc_weight=0.3)
curl -s -X POST "http://localhost:8000/api/v1/setup/departments/$SUNRISE_HK_DEPT/items" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SUNRISE_ADMIN_TOKEN" \
  -d "{\"item_id\": \"$TOWEL_ID\", \"calculated_weight\": 0.3}" | python -m json.tool

# Grand Housekeeping: Bedsheet (calc_weight=0.5)
curl -s -X POST "http://localhost:8000/api/v1/setup/departments/$GRAND_HK_DEPT/items" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $GRAND_ADMIN_TOKEN" \
  -d "{\"item_id\": \"$BEDSHEET_ID\", \"calculated_weight\": 0.5}" | python -m json.tool

# Grand Housekeeping: Towel (calc_weight=0.3)
curl -s -X POST "http://localhost:8000/api/v1/setup/departments/$GRAND_HK_DEPT/items" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $GRAND_ADMIN_TOKEN" \
  -d "{\"item_id\": \"$TOWEL_ID\", \"calculated_weight\": 0.3}" | python -m json.tool

# Grand Restaurant: Napkin (price_per_piece=0.75)
curl -s -X POST "http://localhost:8000/api/v1/setup/departments/$GRAND_REST_DEPT/items" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $GRAND_ADMIN_TOKEN" \
  -d "{\"item_id\": \"$NAPKIN_ID\", \"price_per_piece\": 0.75}" | python -m json.tool

# Grand Spa: Bathrobe (calc_weight=1.2)
curl -s -X POST "http://localhost:8000/api/v1/setup/departments/$GRAND_SPA_DEPT/items" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $GRAND_ADMIN_TOKEN" \
  -d "{\"item_id\": \"$BATHROBE_ID\", \"calculated_weight\": 1.2}" | python -m json.tool

# Grand Spa: Towel (calc_weight=0.3)
curl -s -X POST "http://localhost:8000/api/v1/setup/departments/$GRAND_SPA_DEPT/items" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $GRAND_ADMIN_TOKEN" \
  -d "{\"item_id\": \"$TOWEL_ID\", \"calculated_weight\": 0.3}" | python -m json.tool
```

### 5.4 Verify — Form Schema for Both Hotels

```bash
# Sunrise form schema
curl -s "http://localhost:8000/api/v1/setup/hotels/$SUNRISE_ID/form-schema" \
  -H "Authorization: Bearer $SUNRISE_ADMIN_TOKEN" | python -m json.tool

# Grand form schema
curl -s "http://localhost:8000/api/v1/setup/hotels/$GRAND_ID/form-schema" \
  -H "Authorization: Bearer $GRAND_ADMIN_TOKEN" | python -m json.tool
```

### DB Check

```sql
SELECT * FROM items_master;
-- Expected: 4 rows

SELECT dic.id,
       (SELECT name FROM departments WHERE id = dic.dept_id) AS dept,
       (SELECT name FROM items_master WHERE id = dic.item_id) AS item,
       dic.price_per_piece, dic.calculated_weight
FROM dept_item_config dic;
-- Expected: 7 rows
```

---

## Phase 6: Day 1 — Pickups

### 6.1 Sunrise Agent — Pickup from Housekeeping

```bash
curl -s -X POST http://localhost:8000/api/v1/challans/pickup \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SUNRISE_AGENT_TOKEN" \
  -d "{
    \"challan_number\": \"CN-001\",
    \"hotel_id\": \"$SUNRISE_ID\",
    \"dept_id\": \"$SUNRISE_HK_DEPT\",
    \"soiled_weight\": 25.00,
    \"items\": [
      {\"item_id\": \"$BEDSHEET_ID\", \"qty\": 50, \"damaged_qty\": 2},
      {\"item_id\": \"$TOWEL_ID\", \"qty\": 30, \"damaged_qty\": 0}
    ]
  }" | python -m json.tool
```

Save: `SUNRISE_PICKUP_ID="<paste challan id>"`

### 6.2 Grand Agent — Pickup from Housekeeping

```bash
curl -s -X POST http://localhost:8000/api/v1/challans/pickup \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $GRAND_AGENT_TOKEN" \
  -d "{
    \"challan_number\": \"CN-001\",
    \"hotel_id\": \"$GRAND_ID\",
    \"dept_id\": \"$GRAND_HK_DEPT\",
    \"soiled_weight\": 35.00,
    \"items\": [
      {\"item_id\": \"$BEDSHEET_ID\", \"qty\": 80, \"damaged_qty\": 0},
      {\"item_id\": \"$TOWEL_ID\", \"qty\": 40, \"damaged_qty\": 3}
    ]
  }" | python -m json.tool
```

### 6.3 Grand Agent — Pickup from Restaurant

```bash
curl -s -X POST http://localhost:8000/api/v1/challans/pickup \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $GRAND_AGENT_TOKEN" \
  -d "{
    \"challan_number\": \"CN-002\",
    \"hotel_id\": \"$GRAND_ID\",
    \"dept_id\": \"$GRAND_REST_DEPT\",
    \"items\": [
      {\"item_id\": \"$NAPKIN_ID\", \"qty\": 500, \"damaged_qty\": 0}
    ]
  }" | python -m json.tool
```

### 6.4 Grand Agent — Pickup from Spa

```bash
curl -s -X POST http://localhost:8000/api/v1/challans/pickup \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $GRAND_AGENT_TOKEN" \
  -d "{
    \"challan_number\": \"CN-003\",
    \"hotel_id\": \"$GRAND_ID\",
    \"dept_id\": \"$GRAND_SPA_DEPT\",
    \"soiled_weight\": 30.00,
    \"items\": [
      {\"item_id\": \"$BATHROBE_ID\", \"qty\": 20, \"damaged_qty\": 1},
      {\"item_id\": \"$TOWEL_ID\", \"qty\": 15, \"damaged_qty\": 0}
    ]
  }" | python -m json.tool
```

### 6.5 Verify — Live Tracking

```bash
# Sunrise inventory
curl -s "http://localhost:8000/api/v1/live-tracking/hotel/$SUNRISE_ID" \
  -H "Authorization: Bearer $SUNRISE_AGENT_TOKEN" | python -m json.tool

# Grand inventory
curl -s "http://localhost:8000/api/v1/live-tracking/hotel/$GRAND_ID" \
  -H "Authorization: Bearer $GRAND_AGENT_TOKEN" | python -m json.tool
```

### 6.6 Verify — Super Admin Dashboard

```bash
curl -s http://localhost:8000/api/v1/dashboards/super-admin \
  -H "Authorization: Bearer $SA_TOKEN" | python -m json.tool
# Expected: total_items_in_laundry = 50+30+80+40+500+20+15 = 735
```

### 6.7 Verify — Pending Deliveries

```bash
# Sunrise pending (should show CN-001)
curl -s "http://localhost:8000/api/v1/challans/hotel/$SUNRISE_ID/pending-deliveries" \
  -H "Authorization: Bearer $SUNRISE_AGENT_TOKEN" | python -m json.tool

# Grand pending (should show CN-001, CN-002, CN-003)
curl -s "http://localhost:8000/api/v1/challans/hotel/$GRAND_ID/pending-deliveries" \
  -H "Authorization: Bearer $GRAND_AGENT_TOKEN" | python -m json.tool
```

### DB Check

```sql
SELECT id, challan_type, challan_number, soiled_weight,
       (SELECT name FROM hotels WHERE id = challans.hotel_id) AS hotel,
       (SELECT name FROM departments WHERE id = challans.dept_id) AS dept
FROM challans;
-- Expected: 4 PICKUP rows

SELECT ci.challan_id, ci.qty, ci.damaged_qty,
       (SELECT name FROM items_master WHERE id = ci.item_id) AS item
FROM challan_items ci;
-- Expected: 8 rows

SELECT lib.qty_in_laundry, lib.total_damaged_by_laundry,
       (SELECT name FROM hotels WHERE id = lib.hotel_id) AS hotel,
       (SELECT name FROM departments WHERE id = lib.dept_id) AS dept,
       (SELECT name FROM items_master WHERE id = lib.item_id) AS item
FROM live_inventory_balance lib;
-- Expected: 7 rows, all damage = 0 (no deliveries yet)
```

---

## Phase 7: Day 1 — Deliveries

### 7.1 Sunrise — Deliver CN-001 (partial: 45 of 50 bedsheets, 25 of 30 towels)

```bash
curl -s -X POST http://localhost:8000/api/v1/challans/delivery \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SUNRISE_AGENT_TOKEN" \
  -d "{
    \"challan_number\": \"CN-001\",
    \"hotel_id\": \"$SUNRISE_ID\",
    \"dept_id\": \"$SUNRISE_HK_DEPT\",
    \"items\": [
      {\"item_id\": \"$BEDSHEET_ID\", \"qty\": 45, \"damaged_qty\": 5},
      {\"item_id\": \"$TOWEL_ID\", \"qty\": 25, \"damaged_qty\": 0}
    ]
  }" | python -m json.tool
```

Save: `SUNRISE_DELIVERY_ID="<paste challan id>"`

Expected ledger after this:
- Bedsheet: 50 - 45 = 5 in laundry, damage = max(0, 5 - 2) = 3
- Towel: 30 - 25 = 5 in laundry, damage = 0

### 7.2 Grand — Deliver CN-001 Housekeeping

```bash
curl -s -X POST http://localhost:8000/api/v1/challans/delivery \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $GRAND_AGENT_TOKEN" \
  -d "{
    \"challan_number\": \"CN-001\",
    \"hotel_id\": \"$GRAND_ID\",
    \"dept_id\": \"$GRAND_HK_DEPT\",
    \"items\": [
      {\"item_id\": \"$BEDSHEET_ID\", \"qty\": 70, \"damaged_qty\": 0},
      {\"item_id\": \"$TOWEL_ID\", \"qty\": 35, \"damaged_qty\": 5}
    ]
  }" | python -m json.tool
```

Expected: Towel damage = max(0, 5 - 3) = 2

### 7.3 Grand — Deliver CN-002 Restaurant

```bash
curl -s -X POST http://localhost:8000/api/v1/challans/delivery \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $GRAND_AGENT_TOKEN" \
  -d "{
    \"challan_number\": \"CN-002\",
    \"hotel_id\": \"$GRAND_ID\",
    \"dept_id\": \"$GRAND_REST_DEPT\",
    \"items\": [
      {\"item_id\": \"$NAPKIN_ID\", \"qty\": 480, \"damaged_qty\": 20}
    ]
  }" | python -m json.tool
```

Expected: Napkin damage = max(0, 20 - 0) = 20

### 7.4 Spa CN-003 NOT delivered (intentionally left pending)

### 7.5 Verify — Live Tracking After Deliveries

```bash
curl -s "http://localhost:8000/api/v1/live-tracking/hotel/$SUNRISE_ID" \
  -H "Authorization: Bearer $SUNRISE_AGENT_TOKEN" | python -m json.tool
# Expected: Bedsheet=5, Towel=5

curl -s "http://localhost:8000/api/v1/live-tracking/hotel/$GRAND_ID" \
  -H "Authorization: Bearer $GRAND_AGENT_TOKEN" | python -m json.tool
# Expected: HK Bedsheet=10, HK Towel=5, Restaurant Napkin=20, Spa Bathrobe=20, Spa Towel=15
```

### 7.6 Verify — Pending Deliveries

```bash
curl -s "http://localhost:8000/api/v1/challans/hotel/$SUNRISE_ID/pending-deliveries" \
  -H "Authorization: Bearer $SUNRISE_AGENT_TOKEN" | python -m json.tool
# Expected: empty list (CN-001 delivered)

curl -s "http://localhost:8000/api/v1/challans/hotel/$GRAND_ID/pending-deliveries" \
  -H "Authorization: Bearer $GRAND_AGENT_TOKEN" | python -m json.tool
# Expected: 1 item (CN-003 Spa still pending)
```

### 7.7 Verify — Damage Report

```bash
curl -s "http://localhost:8000/api/v1/quality-control/damages" \
  -H "Authorization: Bearer $SA_TOKEN" | python -m json.tool
# Expected in challan_damage_summary:
#   Sunrise Bedsheet: net_damage = 3
#   Grand Towel (HK): net_damage = 2
#   Grand Napkin: net_damage = 20
```

### DB Check

```sql
SELECT lib.qty_in_laundry, lib.total_damaged_by_laundry,
       (SELECT name FROM hotels WHERE id = lib.hotel_id) AS hotel,
       (SELECT name FROM departments WHERE id = lib.dept_id) AS dept,
       (SELECT name FROM items_master WHERE id = lib.item_id) AS item
FROM live_inventory_balance lib
ORDER BY hotel, dept, item;
```

---

## Phase 8: Edit a Delivery Challan

Edit the Sunrise CN-001 delivery — change Bedsheet from 45 delivered (5 damaged) to 48 delivered (4 damaged).

```bash
curl -s -X PATCH "http://localhost:8000/api/v1/challans/$SUNRISE_DELIVERY_ID" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SUNRISE_AGENT_TOKEN" \
  -d "{
    \"items\": [
      {\"item_id\": \"$BEDSHEET_ID\", \"qty\": 48, \"damaged_qty\": 4},
      {\"item_id\": \"$TOWEL_ID\", \"qty\": 25, \"damaged_qty\": 0}
    ]
  }" | python -m json.tool
# Expected: last_edited_at and edited_by should be populated
```

### Verify — Ledger After Edit

```bash
curl -s "http://localhost:8000/api/v1/live-tracking/hotel/$SUNRISE_ID" \
  -H "Authorization: Bearer $SUNRISE_AGENT_TOKEN" | python -m json.tool
# Expected: Bedsheet = 50 - 48 = 2 (was 5), damage = max(0, 4-2) = 2 (was 3)
#           Towel = 5 (unchanged)
```

### DB Check

```sql
-- Check the edited challan
SELECT id, challan_number, challan_type, last_edited_at, edited_by
FROM challans WHERE last_edited_at IS NOT NULL;

-- Check updated ledger
SELECT lib.qty_in_laundry, lib.total_damaged_by_laundry,
       (SELECT name FROM items_master WHERE id = lib.item_id) AS item
FROM live_inventory_balance lib
WHERE lib.hotel_id IN (SELECT id FROM hotels WHERE name = 'Hotel Sunrise');
-- Expected: Bedsheet qty=2, damage=2; Towel qty=5, damage=0
```

---

## Phase 9: Day 2 — Another Pickup/Delivery Cycle

### 9.1 Sunrise Day 2 Pickup

```bash
curl -s -X POST http://localhost:8000/api/v1/challans/pickup \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SUNRISE_AGENT_TOKEN" \
  -d "{
    \"challan_number\": \"CN-004\",
    \"hotel_id\": \"$SUNRISE_ID\",
    \"dept_id\": \"$SUNRISE_HK_DEPT\",
    \"soiled_weight\": 20.00,
    \"items\": [
      {\"item_id\": \"$BEDSHEET_ID\", \"qty\": 40, \"damaged_qty\": 1},
      {\"item_id\": \"$TOWEL_ID\", \"qty\": 25, \"damaged_qty\": 0}
    ]
  }" | python -m json.tool
```

### 9.2 Deliver Yesterday's Pending Spa CN-003

```bash
curl -s -X POST http://localhost:8000/api/v1/challans/delivery \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $GRAND_AGENT_TOKEN" \
  -d "{
    \"challan_number\": \"CN-003\",
    \"hotel_id\": \"$GRAND_ID\",
    \"dept_id\": \"$GRAND_SPA_DEPT\",
    \"items\": [
      {\"item_id\": \"$BATHROBE_ID\", \"qty\": 18, \"damaged_qty\": 2},
      {\"item_id\": \"$TOWEL_ID\", \"qty\": 15, \"damaged_qty\": 0}
    ]
  }" | python -m json.tool
# Bathrobe damage: max(0, 2 - 1) = 1
```

### 9.3 Grand Day 2 Fresh Pickup for Spa

```bash
curl -s -X POST http://localhost:8000/api/v1/challans/pickup \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $GRAND_AGENT_TOKEN" \
  -d "{
    \"challan_number\": \"CN-005\",
    \"hotel_id\": \"$GRAND_ID\",
    \"dept_id\": \"$GRAND_SPA_DEPT\",
    \"soiled_weight\": 28.00,
    \"items\": [
      {\"item_id\": \"$BATHROBE_ID\", \"qty\": 15, \"damaged_qty\": 0},
      {\"item_id\": \"$TOWEL_ID\", \"qty\": 10, \"damaged_qty\": 0}
    ]
  }" | python -m json.tool
```

### 9.4 Sunrise Day 2 Delivery

```bash
curl -s -X POST http://localhost:8000/api/v1/challans/delivery \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SUNRISE_AGENT_TOKEN" \
  -d "{
    \"challan_number\": \"CN-004\",
    \"hotel_id\": \"$SUNRISE_ID\",
    \"dept_id\": \"$SUNRISE_HK_DEPT\",
    \"items\": [
      {\"item_id\": \"$BEDSHEET_ID\", \"qty\": 38, \"damaged_qty\": 4},
      {\"item_id\": \"$TOWEL_ID\", \"qty\": 22, \"damaged_qty\": 0}
    ]
  }" | python -m json.tool
# Bedsheet damage: cumulative pickup damaged = 2+1 = 3, delivery damaged = 4
# delta = max(0, 4 - 3) = 1
```

### 9.5 Verify — Challan History with Filters

```bash
# All Sunrise challans
curl -s "http://localhost:8000/api/v1/challans/hotel/$SUNRISE_ID" \
  -H "Authorization: Bearer $SUNRISE_AGENT_TOKEN" | python -m json.tool

# Only PICKUP challans for Grand
curl -s "http://localhost:8000/api/v1/challans/hotel/$GRAND_ID?challan_type=PICKUP" \
  -H "Authorization: Bearer $GRAND_AGENT_TOKEN" | python -m json.tool

# Grand pending deliveries (CN-005 should be pending)
curl -s "http://localhost:8000/api/v1/challans/hotel/$GRAND_ID/pending-deliveries" \
  -H "Authorization: Bearer $GRAND_AGENT_TOKEN" | python -m json.tool
```

### DB Check

```sql
SELECT challan_type, challan_number, soiled_weight,
       (SELECT name FROM hotels WHERE id = challans.hotel_id) AS hotel,
       (SELECT name FROM departments WHERE id = challans.dept_id) AS dept
FROM challans ORDER BY entry_timestamp;
-- Expected: 11 rows total (6 PICKUP + 5 DELIVERY)
```

---

## Phase 10: Billing Reports

Use today's date for the range:

```bash
TODAY=$(date +%Y-%m-%d)
```

### 10.1 Full Billing Report (all hotels, default weight mode)

```bash
curl -s "http://localhost:8000/api/v1/reports/billing?start_date=$TODAY&end_date=$TODAY" \
  -H "Authorization: Bearer $SA_TOKEN" | python -m json.tool
```

Expected:
- **Hotel Sunrise** (Housekeeping, WEIGHT, SOILED): soiled_weight = 25 + 20 = 45kg, rate = 3.00, subtotal = 135.00
- **Hotel Grand** (Housekeeping, WEIGHT, CALCULATED): calculated_weight = (80+40)*0.5 + (40+0)*0.3 = 72kg, check `calculated_subtotal`
- **Hotel Grand** (Restaurant, PIECE): 500 napkins * 0.75 = 375.00
- **Hotel Grand** (Spa, WEIGHT, SOILED): soiled_weight = 30 + 28 = 58kg, rate = 4.00, subtotal = 232.00
- Both hotels have `damage_liability` subtracted from `grand_total`

### 10.2 Override to CALCULATED Weight

```bash
curl -s "http://localhost:8000/api/v1/reports/billing?start_date=$TODAY&end_date=$TODAY&hotel_id=$SUNRISE_ID&weight_mode=CALCULATED" \
  -H "Authorization: Bearer $SA_TOKEN" | python -m json.tool
# Sunrise HK calculated_weight = (50+40)*0.5 + (30+25)*0.3 = 45 + 16.5 = 61.5kg
# subtotal (overridden) = 61.5 * 3.00 = 184.50
```

### 10.3 Override to SOILED for Grand

```bash
curl -s "http://localhost:8000/api/v1/reports/billing?start_date=$TODAY&end_date=$TODAY&hotel_id=$GRAND_ID&weight_mode=SOILED" \
  -H "Authorization: Bearer $SA_TOKEN" | python -m json.tool
# Grand HK normally uses CALCULATED, but this overrides to use soiled_weight = 35kg
```

### 10.4 Filter by Single Hotel

```bash
curl -s "http://localhost:8000/api/v1/reports/billing?start_date=$TODAY&end_date=$TODAY&hotel_id=$SUNRISE_ID" \
  -H "Authorization: Bearer $SA_TOKEN" | python -m json.tool
# Should return only Hotel Sunrise
```

---

## Phase 11: Access Control Checks

### 11.1 Sunrise Admin tries to see Grand's data

```bash
curl -s "http://localhost:8000/api/v1/challans/hotel/$GRAND_ID" \
  -H "Authorization: Bearer $SUNRISE_ADMIN_TOKEN" | python -m json.tool
# Expected: 403
```

### 11.2 Agent tries Super Admin dashboard

```bash
curl -s http://localhost:8000/api/v1/dashboards/super-admin \
  -H "Authorization: Bearer $SUNRISE_AGENT_TOKEN" | python -m json.tool
# Expected: 403
```

### 11.3 Sunrise Agent tries Grand's live tracking

```bash
curl -s "http://localhost:8000/api/v1/live-tracking/hotel/$GRAND_ID" \
  -H "Authorization: Bearer $SUNRISE_AGENT_TOKEN" | python -m json.tool
# Expected: 403
```

### 11.4 Over-delivery attempt

```bash
curl -s -X POST http://localhost:8000/api/v1/challans/delivery \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SUNRISE_AGENT_TOKEN" \
  -d "{
    \"challan_number\": \"CN-004\",
    \"hotel_id\": \"$SUNRISE_ID\",
    \"dept_id\": \"$SUNRISE_HK_DEPT\",
    \"items\": [
      {\"item_id\": \"$BEDSHEET_ID\", \"qty\": 99999}
    ]
  }" | python -m json.tool
# Expected: 400 or 500 (CN-004 already has a delivery, and qty exceeds ledger)
```

---

## Quick Reference: All GET Endpoints for Checking State

```bash
# Health
curl -s http://localhost:8000/health | python -m json.tool

# List hotels
curl -s http://localhost:8000/api/v1/admin/hotels -H "Authorization: Bearer $SA_TOKEN" | python -m json.tool

# List items
curl -s http://localhost:8000/api/v1/setup/items -H "Authorization: Bearer $SA_TOKEN" | python -m json.tool

# Form schema per hotel
curl -s "http://localhost:8000/api/v1/setup/hotels/$SUNRISE_ID/form-schema" -H "Authorization: Bearer $SUNRISE_ADMIN_TOKEN" | python -m json.tool
curl -s "http://localhost:8000/api/v1/setup/hotels/$GRAND_ID/form-schema" -H "Authorization: Bearer $GRAND_ADMIN_TOKEN" | python -m json.tool

# Live tracking per hotel
curl -s "http://localhost:8000/api/v1/live-tracking/hotel/$SUNRISE_ID" -H "Authorization: Bearer $SUNRISE_AGENT_TOKEN" | python -m json.tool
curl -s "http://localhost:8000/api/v1/live-tracking/hotel/$GRAND_ID" -H "Authorization: Bearer $GRAND_AGENT_TOKEN" | python -m json.tool

# Super admin dashboard
curl -s http://localhost:8000/api/v1/dashboards/super-admin -H "Authorization: Bearer $SA_TOKEN" | python -m json.tool

# Challan history per hotel
curl -s "http://localhost:8000/api/v1/challans/hotel/$SUNRISE_ID" -H "Authorization: Bearer $SUNRISE_AGENT_TOKEN" | python -m json.tool
curl -s "http://localhost:8000/api/v1/challans/hotel/$GRAND_ID" -H "Authorization: Bearer $GRAND_AGENT_TOKEN" | python -m json.tool

# Pending deliveries
curl -s "http://localhost:8000/api/v1/challans/hotel/$SUNRISE_ID/pending-deliveries" -H "Authorization: Bearer $SUNRISE_AGENT_TOKEN" | python -m json.tool
curl -s "http://localhost:8000/api/v1/challans/hotel/$GRAND_ID/pending-deliveries" -H "Authorization: Bearer $GRAND_AGENT_TOKEN" | python -m json.tool

# Damage report
curl -s "http://localhost:8000/api/v1/quality-control/damages" -H "Authorization: Bearer $SA_TOKEN" | python -m json.tool

# Billing
curl -s "http://localhost:8000/api/v1/reports/billing?start_date=$TODAY&end_date=$TODAY" -H "Authorization: Bearer $SA_TOKEN" | python -m json.tool
```
