# LaundroTrack ERP Backend

A highly scalable, multi-tenant backend for a B2B Commercial Laundry Management System. LaundroTrack tracks the full lifecycle of laundry operations between commercial laundry facilities and the hotels they service — from daily pickups and deliveries, to live inventory ledgers, damage accountability, and automated billing.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Language | Python 3.10+ |
| Framework | FastAPI |
| ORM | SQLAlchemy 2.0 (Async) |
| Database | PostgreSQL 15 |
| Validation | Pydantic v2 |
| Migrations | Alembic |
| Auth | JWT (python-jose) + Google Sign-In |
| Testing | Pytest + httpx (async) |
| Containerization | Docker Compose |

---

## Directory Structure

```text
laundry-backend-service/
├── app/
│   ├── api/
│   │   ├── dependencies.py        # Auth guards, DB session injection, tenant scoping
│   │   └── v1/
│   │       ├── auth.py            # Google Sign-In authentication
│   │       ├── me.py             # Current user context: profile, assigned hotels
│   │       ├── admin.py           # Super admin: users (CRUD + list + update), hotels (CRUD + update), mappings (CRUD + list)
│   │       ├── setup.py           # Departments, items, pricing config
│   │       ├── challans.py        # Multi-dept challan CRUD, edit, pending, image upload, single fetch
│   │       ├── tracking.py        # Live inventory tracking (incl. per-item weight)
│   │       ├── dashboards.py      # Super admin + hotel admin dashboards
│   │       ├── quality.py         # Damage / quality control (with min_damage filter)
│   │       └── reports.py         # Billing (summary + detailed view, FRESH weight mode)
│   ├── core/
│   │   ├── config.py              # Pydantic BaseSettings from .env (incl. AWS S3)
│   │   ├── security.py            # JWT creation/validation
│   │   ├── logging_config.py      # Structured JSON logging setup
│   │   └── s3.py                  # AWS S3 presigned URL generation
│   ├── db/
│   │   ├── database.py            # AsyncEngine, async_sessionmaker, get_db
│   │   └── base_class.py          # DeclarativeBase with id/created_at/updated_at
│   ├── models/                    # SQLAlchemy ORM models
│   │   ├── user.py
│   │   ├── hotel.py
│   │   ├── agent_hotel.py
│   │   ├── department.py          # BillingType + WeightSource (SOILED/CALCULATED/FRESH) enums
│   │   ├── item.py
│   │   ├── dept_item.py           # price_per_piece + calculated_weight
│   │   ├── inventory.py
│   │   └── challan.py             # Challan, ChallanDepartment, ChallanItem (multi-dept)
│   ├── schemas/                   # Pydantic request/response models
│   │   ├── auth.py
│   │   ├── admin.py
│   │   ├── setup.py
│   │   ├── challan.py             # Multi-dept payloads: ChallanDeptPayload, nested request/response
│   │   └── reports.py             # Summary + detailed billing, fresh weight
│   ├── services/                  # Business logic
│   │   ├── challan_service.py     # submit_pickup, submit_delivery, edit_challan (multi-dept)
│   │   └── billing_service.py     # SOILED/CALCULATED/FRESH weight modes, detailed billing
│   ├── middleware.py               # Request ID middleware, error catching
│   └── main.py                    # FastAPI app, lifespan, router includes
├── tests/
│   ├── conftest.py                # Async DB fixtures, test client, seed helpers
│   ├── test_auth.py
│   ├── test_rbac.py
│   ├── test_setup.py
│   ├── test_challan.py            # Multi-dept pickup/delivery, edit, pending, damage
│   ├── test_ledger.py             # Tracking (with weight), dashboard (with weight), quality
│   ├── test_billing.py            # SOILED/CALCULATED/FRESH, detailed billing, weight_mode
│   ├── test_e2e_business_flow.py  # Full business lifecycle with multi-dept challans
│   └── test_hardening.py
├── alembic/
│   ├── env.py
│   └── versions/
├── Dockerfile
├── .dockerignore
├── alembic.ini
├── docker-compose.yml
├── pyproject.toml               # pytest / asyncio config
├── requirements.txt
├── .env.example
└── README.md
```

---

## Implementation Roadmap

### Milestone 1 — Foundation

#### Phase 1.1: Repo Scaffold

**What:** Create the full directory tree with `__init__.py` in every package.

**Deliverables:**
- All directories from the structure above exist.
- `requirements.txt` with pinned versions:
  - `fastapi`, `uvicorn[standard]`, `sqlalchemy[asyncio]`, `asyncpg`, `alembic`,
    `pydantic-settings`, `python-jose[cryptography]`, `bcrypt`,
    `python-dotenv`, `pytest`, `pytest-asyncio`, `httpx`.
- `pyproject.toml` with pytest-asyncio config (`asyncio_mode = "auto"`, session-scoped loop).
- `.env.example` with all required keys (see Environment Variables below).

**Tests:** None — structural verification only (all directories exist, imports resolve).

---

#### Phase 1.2: Docker & Local Infrastructure

**What:** Containerize the entire development stack — database, admin UI, and the backend service itself.

**Deliverables:**
- `Dockerfile` — multi-stage-ready Python image running the FastAPI app via Uvicorn.
- `.dockerignore` — excludes `venv/`, `__pycache__/`, `.git/`, etc.
- `docker-compose.yml` defining:
  - `postgres` service (PostgreSQL 15, port 5432, volume-persisted).
  - `pgadmin` service (port 5050).
  - `backend` service (builds from Dockerfile, port 8000, bind-mounted source for hot reload, depends on Postgres).
- Verify: `docker-compose up -d` starts all three containers; Swagger UI at `localhost:8000/docs`, pgAdmin at `localhost:5050`.

**Tests:** None — manual Docker verification only.

---

#### Phase 1.3: Config & Application Entrypoint

**What:** Wire up configuration loading, the async database engine, and the FastAPI app.

**Deliverables:**
- `app/core/config.py` — `Settings(BaseSettings)` loading from `.env` with fields for `DATABASE_URL`, `JWT_SECRET`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `APP_NAME`.
- `app/db/base_class.py` — `Base(DeclarativeBase)` with a mixin providing `id` (UUID primary key), `created_at`, `updated_at`.
- `app/db/database.py` — `create_async_engine`, `async_sessionmaker`, and an async `get_db` generator dependency.
- `app/main.py` — FastAPI app with lifespan (dispose engine on shutdown), includes all v1 routers.
- **Acceptance:** `uvicorn app.main:app --reload` starts cleanly, and `/docs` renders the Swagger UI.

**Tests:** None — acceptance is startup verification and Swagger UI rendering.

---

#### Phase 1.4: Alembic Setup

**What:** Initialize Alembic for async migrations.

**Deliverables:**
- `alembic init alembic` executed; `alembic/env.py` modified for async engine.
- `alembic.ini` points `sqlalchemy.url` to the env var.
- One empty migration generated and applied to prove the pipeline works.
- **Acceptance:** `alembic upgrade head` runs without errors.

**Tests:**
- `tests/conftest.py` — test infrastructure created at this point:
  - Session-scoped `test_engine` fixture that creates/drops a `laundrotrack_test` database.
  - Per-test `db` fixture with automatic table cleanup after each test.
  - `client` fixture providing an async `httpx.AsyncClient` wired to the test DB.
  - Seed helpers: `seed_user`, `seed_hotel`, `seed_mapping`, `auth_header`.

---

### Milestone 2 — Identity & Access Control

#### Phase 2.1: User Model & Migration

**What:** Create the `Users` table.

**Schema:**

| Column | Type | Notes |
|---|---|---|
| `id` | UUID | PK, default uuid4 |
| `username` | String(100) | Unique, not null |
| `password_hash` | String(255) | Not null |
| `role` | Enum | `SUPER_ADMIN`, `HOTEL_ADMIN`, `SERVICE_AGENT` |
| `phone` | String(20) | Nullable |
| `hotel_id` | UUID (FK) | Nullable; set for HOTEL_ADMIN |
| `is_active` | Boolean | Default True |

**Deliverables:**
- `app/models/user.py` with the model.
- Alembic migration generated and applied.

**Tests:** None — model is verified via migration and used in Phase 2.2 tests.

---

#### Phase 2.2: Authentication (JWT + Hashing)

**What:** Implement login and token issuance.

**Deliverables:**
- `app/core/security.py`:
  - `hash_password(plain) -> str` (bcrypt).
  - `verify_password(plain, hashed) -> bool`.
  - `create_access_token(data: dict) -> str` (python-jose, HS256, configurable expiry).
  - `decode_access_token(token: str) -> dict`.
- `app/schemas/auth.py` — `GoogleLoginRequest(id_token)`, `TokenResponse(access_token, token_type)`.
- `app/api/v1/auth.py` — `POST /api/v1/auth/google`: verifies Google ID token, looks up user by email, returns app JWT containing `user_id`, `role`, and `hotel_id`.
- **Acceptance:** Valid Google token for a registered user returns a JWT; invalid/unregistered returns 401/404.

**Tests (`tests/test_auth.py`):**
1. `test_google_login_success` — valid Google token returns 200 with `access_token` and `token_type`.
2. `test_google_login_returns_valid_jwt` — token decodes to correct `sub`, `role`, `exp`.
3. `test_google_login_user_not_found` — unknown email returns 404 "User not found".
4. `test_google_login_invalid_token` — bad Google token returns 401 "Invalid Google token".
5. `test_google_login_inactive_user` — deactivated user returns 401 "Account is inactive".
6. `test_google_login_email_not_verified` — unverified Google email returns 401.
7. `test_google_login_hotel_admin_token_contains_hotel_id` — Hotel Admin JWT includes `hotel_id` and `role`.
8. `test_google_login_case_insensitive_email` — mixed-case email correctly matches lowercase DB entry.

---

#### Phase 2.3: RBAC Dependencies

**What:** Build reusable auth guards for route protection.

**Deliverables:**
- `app/api/dependencies.py`:
  - `get_current_user` — decodes JWT, loads `Users` row, raises 401 if invalid/inactive.
  - `require_super_admin` — raises 403 if role is not `SUPER_ADMIN`.
  - `require_hotel_admin` — raises 403 if role is not `HOTEL_ADMIN` or above.
  - `require_agent_or_above` — raises 403 if role is not `SERVICE_AGENT` or above.
- **Acceptance:** Unauthenticated request returns 401; wrong-role request returns 403.

**Tests (`tests/test_rbac.py`):**
1. `test_no_token_returns_403` — request with no `Authorization` header.
2. `test_invalid_token_returns_401` — request with garbage Bearer token.
3. `test_hotel_admin_cannot_create_hotel` — Hotel Admin role blocked from `POST /admin/hotels` (403).
4. `test_hotel_admin_cannot_create_user` — Hotel Admin role blocked from `POST /admin/users` (403).
5. `test_hotel_admin_cannot_list_hotels` — Hotel Admin role blocked from `GET /admin/hotels` (403).
6. `test_agent_cannot_access_admin_endpoints` — Service Agent blocked from all admin endpoints (403).

---

#### Phase 2.4: Hotels & Agent-Hotel Mapping

**What:** CRUD for hotels and agent assignments.

**Schemas:**

`Hotels`: `id`, `name`, `address`, `contact_number`, `created_at`.

`Agent_Hotel_Mapping`: `id`, `agent_id` (FK Users), `hotel_id` (FK Hotels).

**Deliverables:**
- `app/models/hotel.py`, `app/models/agent_hotel.py`.
- `app/schemas/admin.py` — request/response schemas.
- `app/api/v1/admin.py`:
  - `POST /api/v1/admin/users` — create user (Super Admin only).
  - `GET  /api/v1/admin/users` — list users with optional `?role=` and `?is_active=` filters (Super Admin only).
  - `POST /api/v1/admin/hotels` — create hotel (Super Admin only).
  - `GET  /api/v1/admin/hotels` — list hotels.
  - `POST /api/v1/admin/mappings` — assign agent to hotel.
  - `GET  /api/v1/admin/mappings` — list all mappings with enriched `agent_email`, `agent_name`, `hotel_name` (Super Admin only).
- Alembic migration.
- **Acceptance:** Super Admin creates a hotel, creates an agent user, and maps them.

**Tests (`tests/test_rbac.py`):**
1. `test_super_admin_can_create_hotel` — 201 with correct name.
2. `test_super_admin_can_list_hotels` — 200 with seeded hotels in response.
3. `test_super_admin_can_create_user` — 201 with correct role.
4. `test_super_admin_can_create_mapping` — 201 for valid agent + hotel pair.
5. `test_duplicate_username_returns_409` — creating same username twice.
6. `test_duplicate_mapping_returns_409` — creating same agent-hotel pair twice.
7. `test_mapping_nonexistent_agent_returns_404` — random UUID as `agent_id`.
8. `test_mapping_nonexistent_hotel_returns_404` — random UUID as `hotel_id`.

---

#### Phase 2.5: Tenant Scoping

**What:** Ensure Hotel Admins can only access their own hotel's data.

**Deliverables:**
- `scoped_hotel_id(current_user, requested_hotel_id)` dependency:
  - If `SUPER_ADMIN` — returns `requested_hotel_id` as-is.
  - If `HOTEL_ADMIN` — returns `current_user.hotel_id`; raises 403 if `requested_hotel_id` does not match.
  - If `SERVICE_AGENT` — verifies mapping exists; raises 403 otherwise.
- Apply this dependency to all hotel-specific endpoints going forward.

**Tests (`tests/test_rbac.py` — added when hotel-specific endpoints exist in Phase 3+):**
1. Super Admin can access any hotel's data (pass-through).
2. Hotel Admin A requesting Hotel B's data receives 403.
3. Service Agent with mapping can access mapped hotel's data.
4. Service Agent without mapping receives 403.

---

### Milestone 3 — Configuration & Pricing

#### Phase 3.1: Department Model

**What:** Create the `Departments` table.

**Schema:**

| Column | Type | Notes |
|---|---|---|
| `id` | UUID | PK |
| `hotel_id` | UUID (FK) | Not null |
| `name` | String(100) | e.g. "Spa", "Housekeeping" |
| `billing_type` | Enum | `WEIGHT` or `PIECE` |
| `price_per_kg` | Numeric(10,2) | Used when billing_type = WEIGHT |

**Deliverables:**
- `app/models/department.py`.
- Alembic migration.

**Tests:** None — model is verified via migration and used in Phase 3.3 endpoint tests.

---

#### Phase 3.2: Items Master & Department-Item Config

**What:** Create the items catalog and per-department pricing.

**Schemas:**

`Items_Master`: `id`, `name` (e.g. "Bedsheet King Size").

`Dept_Item_Config`: `id`, `dept_id` (FK), `item_id` (FK), `price_per_piece` (Numeric).

**Deliverables:**
- `app/models/item.py`, `app/models/dept_item.py`.
- Alembic migration.

**Tests:** None — models verified via migration and used in Phase 3.3 endpoint tests.

---

#### Phase 3.3: Setup Endpoints

**What:** APIs for configuring departments and items.

**Deliverables:**
- `app/schemas/setup.py` — request/response schemas.
- `app/api/v1/setup.py`:
  - `POST /api/v1/setup/hotels/{hotel_id}/departments` — create department with billing type.
  - `POST /api/v1/setup/departments/{dept_id}/items` — link item to department with piece price.
  - `GET  /api/v1/setup/items` — list all items in Items_Master.
  - `POST /api/v1/setup/items` — add a new item to Items_Master.
  - `GET  /api/v1/setup/hotels/{hotel_id}/form-schema` — returns nested JSON:
    ```json
    {
      "hotel_id": "...",
      "departments": [
        {
          "dept_id": "...",
          "name": "Housekeeping",
          "billing_type": "WEIGHT",
          "price_per_kg": 2.00,
          "items": [
            { "item_id": "...", "name": "Bedsheet", "price_per_piece": null }
          ]
        }
      ]
    }
    ```
- **Acceptance:** Create a hotel with two departments (one WEIGHT, one PIECE), attach items, then call `form-schema` and verify the nested output.

**Tests (`tests/test_setup.py`):**
1. `test_create_department_weight` — create a WEIGHT department, verify `billing_type` and `price_per_kg`.
2. `test_create_department_piece` — create a PIECE department.
3. `test_create_item` — add item to Items_Master.
4. `test_list_items` — list all items returns seeded items.
5. `test_link_item_to_department` — link item with `price_per_piece`.
6. `test_form_schema_nested_output` — seed hotel with WEIGHT + PIECE departments, attach items, call `form-schema`, verify nested JSON structure matches spec.
7. `test_create_department_tenant_scoped` — Hotel Admin can only create departments for own hotel.

---

### Milestone 4 — Challan & Live Ledger (Core Engine)

#### Phase 4.1: Ledger & Challan Models

**What:** Create the operational tables.

**Schemas:**

`Live_Inventory_Balance`:

| Column | Type | Notes |
|---|---|---|
| `hotel_id` | UUID (FK) | Composite unique with dept_id + item_id |
| `dept_id` | UUID (FK) | |
| `item_id` | UUID (FK) | |
| `qty_in_laundry` | Integer | Current count at facility |
| `total_damaged_by_laundry` | Integer | Running total of laundry-caused damage |

`Challans`: `id`, `hotel_id`, `dept_id`, `agent_id`, `total_weight_picked`, `total_weight_delivered`, `entry_timestamp`.

`Challan_Items`: `id`, `challan_id`, `item_id`, `pickup_qty`, `pickup_damaged`, `delivery_qty`, `delivery_damaged`.

**Deliverables:**
- `app/models/inventory.py`, `app/models/challan.py`.
- Alembic migration.

**Tests:** None — models verified via migration and used in Phase 4.2/4.3 tests.

---

#### Phase 4.2: Challan Submit Service (Business Logic)

**What:** The atomic transaction engine — the heart of the system.

**Logic (inside `app/services/challan_service.py`):**

```
async def submit_challan(session, payload):
    async with session.begin():
        # 1. VALIDATE: for each item being delivered
        #    assert delivery_qty <= Live_Inventory_Balance.qty_in_laundry
        #    if violated -> raise HTTPException(400)

        # 2. INSERT: Challans header + Challan_Items rows

        # 3. UPDATE LEDGER: for each item
        #    qty_in_laundry += pickup_qty - delivery_qty
        #    total_damaged_by_laundry += max(0, delivery_damaged - pickup_damaged)

        # 4. Any failure -> automatic rollback
```

**Deliverables:**
- `app/services/challan_service.py` implementing the above.

**Tests (`tests/test_challan.py` — unit):**
1. `test_ledger_pickup_adds_qty` — pickup 100 items → `qty_in_laundry` = 100.
2. `test_ledger_delivery_subtracts_qty` — deliver 40 from 100 → `qty_in_laundry` = 60.
3. `test_damage_accounting` — `pickup_damaged=5`, `delivery_damaged=8` → `total_damaged_by_laundry` += 3.
4. `test_over_delivery_raises_400` — deliver more than `qty_in_laundry` → raises 400.
5. `test_transaction_rollback_on_failure` — after 400, ledger balance unchanged.

---

#### Phase 4.3: Challan Submit Endpoint

**What:** The REST interface for challan submission.

**Deliverables:**
- `app/schemas/challan.py`:
  - `ChallanItemPayload`: `item_id`, `pickup_qty`, `pickup_damaged`, `delivery_qty`, `delivery_damaged`.
  - `ChallanSubmitRequest`: `hotel_id`, `dept_id`, `total_weight_picked`, `total_weight_delivered`, `items: list[ChallanItemPayload]`.
  - `ChallanResponse`: full challan with items.
- `app/api/v1/challans.py`:
  - `POST /api/v1/challans/submit` — calls `submit_challan` service.
**Tests (`tests/test_challan.py` — integration via HTTP):**
1. `test_submit_pickup_updates_ledger` — POST challan with pickup, verify `qty_in_laundry` = pickup amount.
2. `test_submit_delivery_updates_ledger` — POST challan with delivery, verify `qty_in_laundry` decreased.
3. `test_over_delivery_returns_400` — attempt deliver 50 when balance is 40 → 400, balance still 40.
4. `test_damage_liability_tracked` — `pickup_damaged=5`, `delivery_damaged=8` → `total_damaged_by_laundry` += 3.
5. `test_challan_response_shape` — response includes challan header + line items.

---

#### Phase 4.4: Challan History

**What:** Query past challans.

**Deliverables:**
- `GET /api/v1/challans/hotel/{hotel_id}` — paginated list of challans with line items.
- Tenant-scoped via `scoped_hotel_id`.
- Optional query params: `dept_id`, `start_date`, `end_date`, `page`, `page_size`.

**Tests (`tests/test_challan.py`):**
1. `test_challan_history_returns_paginated_list` — seed multiple challans, verify pagination.
2. `test_challan_history_filter_by_dept` — filter by `dept_id`.
3. `test_challan_history_filter_by_date_range` — filter by `start_date` / `end_date`.
4. `test_challan_history_tenant_scoped` — Hotel Admin can only see own hotel's challans.

---

### Milestone 5 — Monitoring & Dashboards

#### Phase 5.1: Live Inventory Tracking

**What:** Real-time view of what's at the laundry.

**Deliverables:**
- `app/api/v1/tracking.py`:
  - `GET /api/v1/live-tracking/hotel/{hotel_id}` — returns all `Live_Inventory_Balance` rows where `qty_in_laundry > 0`, grouped by department.
- Tenant-scoped.
- **Response shape:**
  ```json
  {
    "hotel_id": "...",
    "departments": [
      {
        "dept_name": "Housekeeping",
        "items": [
          { "item_name": "Bedsheet", "qty_in_laundry": 45, "total_damaged_by_laundry": 2 }
        ]
      }
    ]
  }
  ```

**Tests (`tests/test_ledger.py`):**
1. `test_live_tracking_returns_items_in_laundry` — seed ledger rows, verify grouped-by-department response.
2. `test_live_tracking_excludes_zero_qty` — items with `qty_in_laundry = 0` not returned.
3. `test_live_tracking_tenant_scoped` — Hotel Admin only sees own hotel's inventory.

---

#### Phase 5.2: Super Admin Dashboard

**What:** Global operational overview.

**Deliverables:**
- `app/api/v1/dashboards.py`:
  - `GET /api/v1/dashboards/super-admin`:
    - `total_items_in_laundry`: sum of `qty_in_laundry` across all hotels.
    - `total_hotels`: count of active hotels.
    - `recent_challans`: last 10 challans globally with hotel name, agent name, timestamp.
- Requires `SUPER_ADMIN` role.

**Tests (`tests/test_ledger.py`):**
1. `test_super_admin_dashboard_totals` — verify `total_items_in_laundry` and `total_hotels` match seeded data.
2. `test_super_admin_dashboard_recent_challans` — last 10 challans with correct hotel/agent names.
3. `test_dashboard_requires_super_admin` — Hotel Admin gets 403.

---

#### Phase 5.3: Damage / Quality Control

**What:** Liability reporting.

**Deliverables:**
- `app/api/v1/quality.py`:
  - `GET /api/v1/quality-control/damages` — accepts optional `hotel_id`, `start_date`, `end_date`.
  - Returns per-item, per-hotel: `SUM(delivery_damaged) - SUM(pickup_damaged)` from `Challan_Items`.
  - Also returns all-time totals from `Live_Inventory_Balance.total_damaged_by_laundry`.

**Tests (`tests/test_ledger.py`):**
1. `test_damage_report_per_item` — seed challans with damage, verify `SUM(delivery_damaged) - SUM(pickup_damaged)` per item.
2. `test_damage_report_all_time_totals` — verify `total_damaged_by_laundry` from ledger.
3. `test_damage_report_filter_by_date` — date range filtering.
4. `test_damage_report_filter_by_hotel` — hotel filtering.

---

### Milestone 6 — Billing & Financial Reports

#### Phase 6.1: Billing Calculation Service

**What:** The invoicing engine.

**Logic (inside `app/services/billing_service.py`):**

- **WEIGHT departments:** From `Challans` in date range, sum `total_weight_picked`, multiply by `Departments.price_per_kg`.
- **PIECE departments:** From `Challan_Items` in date range, join `Dept_Item_Config`, sum `pickup_qty * price_per_piece`.
- Subtract damage liability if applicable.
- Return nested structure: Hotel -> Department -> line items -> subtotal -> grand total.

**Deliverables:**
- `app/services/billing_service.py`.

**Tests (`tests/test_billing.py` — unit):**
1. `test_weight_billing_calculation` — seed WEIGHT dept challans, verify `total_weight * price_per_kg`.
2. `test_piece_billing_calculation` — seed PIECE dept challans, verify `SUM(pickup_qty * price_per_piece)`.
3. `test_billing_mixed_departments` — hotel with both WEIGHT and PIECE depts, verify subtotals and grand total.
4. `test_billing_damage_deduction` — verify damage liability subtracted from total.

---

#### Phase 6.2: Billing Endpoint

**What:** REST interface for invoice generation.

**Deliverables:**
- `app/schemas/reports.py` — billing response schema.
- `app/api/v1/reports.py`:
  - `GET /api/v1/reports/billing?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD&hotel_id=...`
- **Response shape:**
  ```json
  {
    "period": { "start": "2026-02-01", "end": "2026-02-28" },
    "hotels": [
      {
        "hotel_name": "Grand Hotel",
        "departments": [
          {
            "dept_name": "Housekeeping",
            "billing_type": "WEIGHT",
            "total_weight_kg": 500.0,
            "rate_per_kg": 2.00,
            "subtotal": 1000.00
          },
          {
            "dept_name": "Cafe",
            "billing_type": "PIECE",
            "items": [
              { "item_name": "Napkin", "quantity": 3000, "rate": 0.50, "subtotal": 1500.00 }
            ],
            "subtotal": 1500.00
          }
        ],
        "damage_liability": 50.00,
        "grand_total": 2450.00
      }
    ]
  }
  ```
- **Acceptance:** Seed data for both weight and piece departments; verify computed totals match expected values.

**Tests (`tests/test_billing.py` — integration via HTTP):**
1. `test_billing_endpoint_weight_dept` — GET billing for date range, verify WEIGHT dept subtotal.
2. `test_billing_endpoint_piece_dept` — verify PIECE dept line items and subtotal.
3. `test_billing_endpoint_grand_total` — verify `grand_total` = sum of subtotals - damage.
4. `test_billing_endpoint_response_shape` — verify nested JSON matches documented spec.
5. `test_billing_endpoint_filter_by_hotel` — `hotel_id` param filters correctly.

---

### Milestone 8 — Challan Refactor, Billing Enhancements & Image Upload

#### Phase 8.1: Separate Pickup & Delivery Challans

**What:** Replace the single combined challan with distinct `PICKUP` and `DELIVERY` challan types, linked by a user-provided `challan_number`.

**Model Changes:**
- `Challan` table:
  - Added `challan_type` (Enum: `PICKUP`, `DELIVERY`).
  - Added `challan_number` (String, user-provided).
  - Renamed `total_weight_picked` → `soiled_weight` (only on PICKUP challans).
  - Removed `total_weight_delivered`.
  - Added `image_key`, `last_edited_at`, `edited_by`.
  - UniqueConstraint on `(challan_number, challan_type, hotel_id)`.
- `ChallanItem` table:
  - Replaced `pickup_qty`/`delivery_qty`/`pickup_damaged`/`delivery_damaged` with unified `qty`, `damaged_qty`, and `applied_damage_delta`.

**Endpoints:**
- `POST /api/v1/challans/pickup` — Submit a pickup challan.
- `POST /api/v1/challans/delivery` — Submit a delivery challan (must reference an existing pickup `challan_number`).
- `GET /api/v1/challans/hotel/{hotel_id}?challan_type=PICKUP|DELIVERY` — History with type filter.
- `GET /api/v1/challans/hotel/{hotel_id}/pending-deliveries` — Pickup challans without a matching delivery.

**Delivery Validation:**
- Delivery must reference an existing pickup challan number for the same hotel.
- Delivery quantities are validated against `LiveInventoryBalance.qty_in_laundry`.
- Items in delivery need not match pickup items exactly.

**Damage Tracking (Cumulative Comparison):**
- On delivery: `damage_delta = max(0, delivery_damaged_qty - cumulative_pickup_damaged_for_item)`.
- `applied_damage_delta` is stored on each `ChallanItem` for clean ledger reversal.

---

#### Phase 8.2: Challan Editing with Ledger Reversal

**What:** Allow agents to edit challans within 24 hours, Super Admins anytime.

**Endpoint:**
- `PATCH /api/v1/challans/{challan_id}` — Edit challan items and/or soiled weight.

**Business Rules:**
- `SERVICE_AGENT` / `HOTEL_ADMIN`: Can edit within 24 hours of `entry_timestamp`.
- `SUPER_ADMIN`: Can edit any challan at any time.
- Edit process:
  1. Reverse old ledger impact (undo qty and damage delta for each old item).
  2. Delete old `ChallanItem` rows.
  3. Validate new items (delivery quantities against current ledger).
  4. Apply new items (insert new `ChallanItem` rows, update ledger).
  5. Set `last_edited_at` and `edited_by`.

**Tests (`tests/test_challan.py`):**
1. `test_edit_pickup_updates_ledger` — Edit qty, verify ledger reflects new amount.
2. `test_edit_delivery_reverses_and_reapplies` — Edit delivery, verify old impact reversed and new impact applied.
3. `test_edit_after_24h_forbidden_for_agent` — Agent blocked after 24h; Super Admin succeeds.

---

#### Phase 8.3: Calculated Weight & Flexible Billing

**What:** Support billing by either soiled weight or calculated weight per department.

**Model Changes:**
- `Department` table: Added `weight_source` (Enum: `SOILED`, `CALCULATED`).
- `DeptItemConfig` table: Added `calculated_weight` (Numeric 10,4) — standard weight per piece.

**Billing Logic:**
- WEIGHT departments always compute **both** `soiled_subtotal` (from `Challan.soiled_weight`) and `calculated_subtotal` (from `SUM(ChallanItem.qty * DeptItemConfig.calculated_weight)`).
- The `subtotal` used for the grand total is determined by:
  1. The `weight_mode` query parameter on the billing endpoint (overrides everything).
  2. The department's `weight_source` setting (default: `SOILED`).
- Both subtotals are always included in the response for analytical comparison.

**Endpoint Changes:**
- `GET /api/v1/reports/billing?...&weight_mode=SOILED|CALCULATED` — Optional override.
- `POST /api/v1/setup/hotels/{hotel_id}/departments` — Now accepts `weight_source`.
- `POST /api/v1/setup/departments/{dept_id}/items` — Now accepts `calculated_weight`.

**Tests (`tests/test_billing.py`):**
1. `test_weight_billing_soiled` — Default billing uses soiled weight.
2. `test_weight_billing_with_calculated_weight` — `weight_mode=CALCULATED` uses item-based weight.
3. `test_billing_always_returns_both_weights` — Response includes both `soiled_*` and `calculated_*` fields.

---

#### Phase 8.4: Image Upload (S3 Presigned URLs)

**What:** Allow challan images to be uploaded via AWS S3 presigned URLs.

**New File:** `app/core/s3.py` — Generates presigned upload/download URLs.

**Config:** `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_S3_BUCKET`, `AWS_REGION` (all optional — S3 features gracefully degrade when unconfigured).

**Endpoints:**
- `GET /api/v1/challans/{challan_id}/upload-url?extension=jpg` — Returns `{ upload_url, s3_key }`.
- `PATCH /api/v1/challans/{challan_id}/confirm-upload` — Stores `s3_key` on the challan.

**Flow:**
1. Client requests presigned URL.
2. Client uploads directly to S3 using the URL.
3. Client confirms upload, backend stores the S3 key.

---

#### Phase 8.5: Updated Test Coverage

**Tests rewritten for new challan model:**

| File | Count | Covers |
|---|---|---|
| `test_auth.py` | 8 | Google Sign-In login success/failure, JWT structure, inactive user, case-insensitive email |
| `test_rbac.py` | 14 | Unauthenticated/invalid token, role guards, admin CRUD, conflicts, 404s |
| `test_setup.py` | 9 | Departments (with weight_source), items, dept-item linking (with calculated_weight), form-schema, tenant scoping |
| `test_challan.py` | 16 | Pickup/delivery submission, damage delta, edit with reversal, 24h restriction, pending deliveries, history with type filter, tenant scoping |
| `test_ledger.py` | 9 | Live tracking, dashboard totals, recent challans, damage reports (updated for new schema) |
| `test_billing.py` | 8 | SOILED/CALCULATED weight billing, weight_mode override, mixed depts, damage deduction, response shape |
| `test_hardening.py` | 3 | Unhandled exception JSON response, X-Request-ID header, request ID forwarding |
| **Total** | **67** | |

---

### Milestone 9 — Multi-Department Challans & Enhanced Billing

#### Phase 9.1: Multi-Department Challan Structure

**What:** Restructure challans to support multiple departments per challan via a new intermediary table.

**Model Changes:**
- **New `ChallanDepartment` table** (`challan_departments`):
  - `id`, `challan_id` (FK→challans), `dept_id` (FK→departments), `soiled_weight`, `fresh_weight`, `created_at`, `updated_at`.
  - UniqueConstraint on `(challan_id, dept_id)`.
- **Modified `Challan`**: Removed `dept_id` and `soiled_weight` (moved to `ChallanDepartment`). Added `departments` relationship.
- **Modified `ChallanItem`**: Replaced `challan_id` with `challan_dept_id` (FK→challan_departments). Items now belong to a department within a challan.

**Request/Response:**
- All challan payloads use nested `departments: [{ dept_id, soiled_weight, fresh_weight, items: [...] }]` structure.
- `ChallanResponse` returns `departments: [ChallanDeptResponse]` with nested items per department.
- Pending deliveries endpoint returns full department/item details for "Deliver All" auto-fill.

**Migration:** Data migration preserves existing single-department challans by creating one `ChallanDepartment` row per existing `Challan`.

---

#### Phase 9.2: Fresh Weight (Third Weight Type)

**What:** Add `FRESH` as a third weight measurement type alongside SOILED and CALCULATED.

**Model Changes:**
- Added `FRESH = "FRESH"` to `WeightSource` enum.
- `ChallanDepartment.fresh_weight` stores the delivery fresh weight per department.

**Billing Logic:**
- New `_calc_fresh_weight` helper sums `fresh_weight` from DELIVERY challan departments.
- `weight_mode=FRESH` on the billing endpoint uses fresh weight for subtotal calculation.
- All three weights (soiled, calculated, fresh) are always returned in billing responses for analytical comparison.

---

#### Phase 9.3: Dashboard Weight Metric

**What:** Add total weight metric to the super admin dashboard and per-item/dept weight to live tracking.

**Dashboard:** `total_weight_in_laundry_kg` = `SUM(qty_in_laundry * calculated_weight)` across all DeptItemConfig.

**Live Tracking:** Each item now includes `weight_kg` (qty × calculated_weight), and each department includes `total_weight_kg`.

---

#### Phase 9.4: Detailed Challan-Wise Billing

**What:** New billing view that breaks down costs per challan instead of summarizing by department.

**Endpoint:** `GET /api/v1/reports/billing?view=detailed` — returns challan-wise billing breakdown.

**Response:** `DetailedBillingResponse` with `hotels[].challans[].departments[].items[]` structure, including per-challan totals and per-hotel grand total.

---

#### Phase 9.5: Updated Test Coverage

| File | Count | Covers |
|---|---|---|
| `test_auth.py` | 8 | Google Sign-In login success/failure, JWT structure, inactive user, case-insensitive email |
| `test_rbac.py` | 14 | Unauthenticated/invalid token, role guards, admin CRUD, conflicts, 404s |
| `test_setup.py` | 10 | Departments (with FRESH weight_source), items, dept-item linking, form-schema, tenant scoping |
| `test_challan.py` | 21 | Multi-dept pickup/delivery, single-dept, damage delta, edit with reversal, multi-dept edit, 24h restriction, pending deliveries, history, tenant scoping, validation |
| `test_ledger.py` | 11 | Live tracking (with weight), dashboard (with weight metric), recent challans, damage reports |
| `test_billing.py` | 12 | SOILED/CALCULATED/FRESH weight billing, weight_mode override, detailed billing, piece billing, hotel filter, response shape |
| `test_hardening.py` | 3 | Unhandled exception JSON response, X-Request-ID header, request ID forwarding |
| `test_e2e_business_flow.py` | 17 | Full business lifecycle: setup, multi-dept pickups/deliveries, edit, billing (summary + detailed + FRESH mode), access control |
| **Total** | **94** (unit) + **17** (E2E) | |

---

### Milestone 7 — Hardening & Documentation

#### Phase 7.1: Error Handling & Logging

**What:** Consistent error responses and observability.

**Deliverables:**
- Global exception handler returning `{ "detail": "...", "status_code": ... }`.
- Structured JSON logging (stdlib or `structlog`).
- Request ID middleware for traceability.

**Tests:**
1. `test_unhandled_exception_returns_json` — force an error, verify `{ "detail": "...", "status_code": ... }` format.
2. `test_request_id_in_response_headers` — verify `X-Request-ID` header present on every response.

---

#### Phase 7.2: Full Test Suite

**What:** All tests green in a CI-like environment.

**Deliverables:**
- `tests/conftest.py`:
  - Session-scoped async test engine fixture (creates/drops `laundrotrack_test` DB).
  - Per-test cleanup via table truncation.
  - Helper factories for seeding users, hotels, departments, items, challans.
- All test files pass: `pytest --tb=short -q`.
- **Cumulative test coverage (all phases):**

| File | Count | Covers |
|---|---|---|
| `test_auth.py` | 8 | Google Sign-In login success/failure, JWT structure, inactive user, case-insensitive email |
| `test_rbac.py` | 14 | Unauthenticated/invalid token, role guards, admin CRUD, conflicts, 404s |
| `test_setup.py` | 9 | Departments (with weight_source), items, dept-item linking (with calculated_weight), form-schema, tenant scoping |
| `test_challan.py` | 16 | Pickup/delivery, damage delta, edit with reversal, 24h restriction, pending deliveries, history, tenant scoping |
| `test_ledger.py` | 9 | Live tracking, dashboard totals, recent challans, damage reports |
| `test_billing.py` | 8 | SOILED/CALCULATED weight billing, weight_mode override, mixed depts, damage deduction, response shape |
| `test_hardening.py` | 3 | Unhandled exception JSON response, X-Request-ID header, request ID forwarding |
| **Total** | **67** | |

---

#### Phase 7.3: Final Documentation

**What:** This README fully updated, plus operational docs.

**Deliverables:**
- Setup instructions finalized (see below).
- Environment variables table finalized (see below).
- Changelog section maintained.
- Swagger UI accessible at `/docs`.

---

### Milestone 10 — Google Sign-In Authentication

**What:** Replace username/password authentication with Google Sign-In. Users are now pre-registered by the admin with their Google email. The app authenticates via Google ID tokens, which the backend verifies before issuing an app JWT.

**Key changes:**

| Area | Before | After |
|---|---|---|
| User model | `username` + `password_hash` | `google_email` (unique, indexed) |
| Auth endpoint | `POST /auth/login` (username/password) | `POST /auth/google` (Google ID token) |
| User creation | `username` + `password` required | `google_email` required, no password |
| Dependencies | `bcrypt`, `passlib` | `google-auth`, `requests` |
| Security module | `hash_password()`, `verify_password()` | Removed — JWT creation/validation only |

**Schema change (Alembic migration `a3e5d1f92b47`):**
- Add `google_email` column to `users` table (backfills from `username`)
- Drop `username` and `password_hash` columns
- Create unique constraint and index on `google_email`

**Auth flow:**
1. Admin pre-registers users with their Google email via `POST /api/v1/admin/users`
2. User signs in with Google on the app, receives a Google ID token
3. App sends ID token to `POST /api/v1/auth/google`
4. Backend verifies the token with Google's public keys, extracts the email
5. Looks up user by `google_email`, returns app JWT (same format as before)

**Files changed:**
- `app/models/user.py` — `google_email` replaces `username`/`password_hash`
- `app/core/security.py` — removed `hash_password()`/`verify_password()`, kept JWT functions
- `app/core/config.py` — added `GOOGLE_CLIENT_ID` setting
- `app/schemas/auth.py` — `GoogleLoginRequest(id_token)` replaces `LoginRequest`
- `app/schemas/admin.py` — `UserCreate`/`UserResponse` use `google_email`
- `app/api/v1/auth.py` — new `POST /auth/google` endpoint, removed `/auth/login`
- `app/api/v1/admin.py` — `create_user` uses `google_email`, no password hashing
- `app/api/v1/dashboards.py` — agent name references updated
- `app/services/billing_service.py` — agent name references updated
- `requirements.txt` — added `google-auth`, `requests`; removed `bcrypt`
- `.env.example` — added `GOOGLE_CLIENT_ID`
- All test files updated — `seed_user()` uses `google_email`, auth tests mock Google token verification

---

### Milestone 11 — Admin Improvements & Hotel Dashboard

#### Phase 11.1: User & Mapping List Endpoints

**What:** Add missing list/search endpoints for admin screens.

**Deliverables:**
- `GET /api/v1/admin/users` — List all users. Optional filters: `?role=SERVICE_AGENT`, `?is_active=true`. Super Admin only.
- `GET /api/v1/admin/mappings` — List all agent-hotel mappings with enriched data (`agent_email`, `agent_name`, `hotel_name`). Super Admin only.

---

#### Phase 11.2: User Display Name

**What:** Add `display_name` field to User model so dashboards and billing show a friendly name instead of `google_email`.

**Schema change (Alembic migration `c8f2e4a19d63`):**
- Add `display_name` (String 200, nullable) column to `users` table.

**Updated endpoints:**
- `POST /api/v1/admin/users` — Now accepts optional `display_name`.
- `GET /api/v1/admin/users` — Response includes `display_name`.
- `GET /api/v1/dashboards/super-admin` — `recent_challans[].agent_name` uses `display_name` with fallback to `google_email`.
- `GET /api/v1/dashboards/hotel-admin/{hotel_id}` — Same fallback logic.
- `GET /api/v1/reports/billing?view=detailed` — `agent_name` uses `display_name` with fallback.

---

#### Phase 11.3: Hotel Admin Dashboard

**What:** Aggregated dashboard for hotel admins — replaces 3 separate API calls with a single endpoint.

**Deliverables:**
- `GET /api/v1/dashboards/hotel-admin/{hotel_id}` — Tenant-scoped. Returns:
  - `live_tracking`: inventory summary grouped by department (items, weights).
  - `recent_challans`: last 10 challans for this hotel with agent name.
  - `pending_deliveries_count`: count of pickup challans without matching delivery.
  - `pending_deliveries`: list of pending pickup challans.

---

#### Phase 11.4: Damage Report Filtering

**What:** Filter out noise in the damage report by excluding items with zero or low damage.

**Deliverables:**
- `GET /api/v1/quality-control/damages?min_damage=1` — New optional query param (default: 0). Excludes items from `challan_damage_summary` where `net_damage < min_damage`.

---

#### Phase 11.5: Duplicate Challan Error Handling

**What:** Return a proper 409 Conflict response when attempting to create a challan with a duplicate `(challan_number, challan_type, hotel_id)` combination.

**Before:** 500 Internal Server Error with SQLAlchemy IntegrityError.
**After:** 409 Conflict with message like `"A pickup challan with number 'P-001' already exists for this hotel"`.

---

#### Phase 11.6: Current User Context (My Hotels / Profile)

**What:** Allow any authenticated user to discover their assigned hotels and view their own profile. Critical for agents who need to know which hotels they can operate on.

**Deliverables:**
- `GET /api/v1/me/profile` — Returns the current user's `UserResponse`. Any authenticated user.
- `GET /api/v1/me/hotels` — Returns hotels the current user can access:
  - `SUPER_ADMIN`: all hotels.
  - `HOTEL_ADMIN`: their single assigned hotel.
  - `SERVICE_AGENT`: hotels from `agent_hotel_mappings`.

---

#### Phase 11.7: User & Hotel Update Endpoints

**What:** Allow editing users and hotels after creation.

**Deliverables:**
- `PATCH /api/v1/admin/users/{user_id}` — Update `display_name`, `phone`, `role`, `hotel_id`, `is_active`. Super Admin only. Uses `exclude_unset` so only provided fields are modified.
- `PATCH /api/v1/admin/hotels/{hotel_id}` — Update `name`, `address`, `contact_number`. Super Admin only. Same partial-update pattern.

---

#### Phase 11.8: Single Challan Fetch

**What:** Fetch a single challan by ID for deep linking and screen refresh.

**Deliverables:**
- `GET /api/v1/challans/{challan_id}` — Returns full `ChallanResponse` with nested departments and items. Authenticated users only. Returns 404 if not found.

---

#### Phase 11.9: Pagination on List Endpoints

**What:** Add `?page=` and `?page_size=` to all list endpoints for scale readiness.

**Updated endpoints (all default to `page=1`, `page_size=50`, max 200):**
- `GET /api/v1/admin/users`
- `GET /api/v1/admin/hotels`
- `GET /api/v1/admin/mappings`
- `GET /api/v1/setup/items`

Note: Challan history (`GET /challans/hotel/{id}`) already had pagination from Phase 4.4.

---

#### Phase 11.10: Billing Query Parameters (Documentation)

**What:** Document the `?view=` query parameter on the billing endpoint.

**`GET /api/v1/reports/billing` query parameters:**

| Param | Type | Default | Description |
|---|---|---|---|
| `start_date` | date | **required** | Period start (YYYY-MM-DD) |
| `end_date` | date | **required** | Period end (YYYY-MM-DD) |
| `hotel_id` | UUID | optional | Filter to a single hotel |
| `weight_mode` | string | optional | Override weight calculation: `SOILED`, `CALCULATED`, or `FRESH` |
| `view` | string | `summary` | `summary` = department-level totals; `detailed` = challan-wise breakdown with per-challan departments and items |

---

## Environment Variables

Create a `.env` file from `.env.example`. All required variables:

| Variable | Description | Example |
|---|---|---|
| `DATABASE_URL` | Async PostgreSQL connection string | `postgresql+asyncpg://user:pass@localhost:5432/laundrotrack` |
| `JWT_SECRET` | Secret key for signing JWTs | `your-secret-key-here` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Token lifetime in minutes | `60` |
| `APP_NAME` | Application display name | `LaundroTrack ERP` |
| `POSTGRES_USER` | PostgreSQL user (for docker-compose) | `laundro_user` |
| `POSTGRES_PASSWORD` | PostgreSQL password (for docker-compose) | `laundro_pass` |
| `POSTGRES_DB` | PostgreSQL database name (for docker-compose) | `laundrotrack` |
| `PGADMIN_EMAIL` | pgAdmin login email | `admin@laundrotrack.com` |
| `PGADMIN_PASSWORD` | pgAdmin login password | `admin` |
| `GOOGLE_CLIENT_ID` | Google OAuth 2.0 Client ID for token verification | `123456789.apps.googleusercontent.com` |
| `AWS_ACCESS_KEY_ID` | AWS access key (optional, for S3 image upload) | |
| `AWS_SECRET_ACCESS_KEY` | AWS secret key (optional, for S3 image upload) | |
| `AWS_S3_BUCKET` | S3 bucket name (optional) | `laundrotrack-uploads` |
| `AWS_REGION` | AWS region (default: ap-south-1) | `ap-south-1` |

---

## Setup Instructions

### Option A: Docker (recommended)

#### 1. Configure environment

```bash
cp .env.example .env
# Edit .env with your local values
```

#### 2. Start all services

```bash
docker-compose up -d
```

This starts PostgreSQL (port 5432), pgAdmin (port 5050), and the backend API (port 8000). The backend source is bind-mounted, so code changes trigger a hot reload automatically.

#### 3. Run database migrations

```bash
docker-compose exec backend alembic upgrade head
```

#### 4. Access the API

- **Swagger UI:** [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc:** [http://localhost:8000/redoc](http://localhost:8000/redoc)
- **pgAdmin:** [http://localhost:5050](http://localhost:5050)

---

### Option B: Local (without Docker for the backend)

#### 1. Start infrastructure

```bash
docker-compose up -d postgres pgadmin
```

#### 2. Create a virtual environment and install dependencies

```bash
python -m venv venv
source venv/bin/activate    # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

#### 3. Configure environment

```bash
cp .env.example .env
# Edit .env with your local values
```

#### 4. Run database migrations

```bash
alembic upgrade head
```

#### 5. Start the development server

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

#### 6. Access the API

- **Swagger UI:** [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc:** [http://localhost:8000/redoc](http://localhost:8000/redoc)
- **pgAdmin:** [http://localhost:5050](http://localhost:5050)

---

## Running Tests

```bash
# Run the full suite
pytest --tb=short -q

# Run with verbose output
pytest -v

# Run a specific test file
pytest tests/test_challan.py -v

# Run tests matching a keyword
pytest -k "ledger" -v
```

---

## API Documentation

FastAPI auto-generates interactive API documentation:

- **Swagger UI** at `/docs` — try endpoints directly from the browser.
- **ReDoc** at `/redoc` — clean, readable API reference.

All endpoints are versioned under `/api/v1/`.

---

## Changelog

| Date | Change | Migration Required |
|---|---|---|
| 2026-04-04 | Milestone 11 complete: PATCH /admin/users + /admin/hotels, GET /challans/{id}, pagination on all list endpoints, GET /admin/users + /admin/mappings, display_name on User model, hotel-admin dashboard, min_damage filter, 409 duplicate challan handling, billing ?view=detailed documented | Yes |
| 2026-03-24 | Milestone 10 complete: Google Sign-In authentication replaces username/password, google_email on users table, bcrypt removed, google-auth added, 94 tests green | Yes |
| 2026-03-24 | Milestone 9 complete: multi-department challans (ChallanDepartment table), FRESH weight type, dashboard weight metric, per-item tracking weight, detailed challan-wise billing, pending deliveries with item details, 94 tests green | Yes |
| 2026-03-10 | Milestone 8 complete: separate pickup/delivery challans, challan edit with ledger reversal, calculated weight billing, S3 image upload, pending deliveries endpoint, 67 tests green | Yes |
| 2026-03-10 | Milestone 7 complete: global exception handler, structured JSON logging, request ID middleware, 65 tests green | No |
| 2026-03-10 | Milestone 6 complete: billing calculation service (WEIGHT + PIECE), billing endpoint, damage deduction | No |
| 2026-03-10 | Milestone 5 complete: live inventory tracking, super admin dashboard, damage/quality control reports | No |
| 2026-03-10 | Milestone 4 complete: live inventory balance, challans, challan items, submit service, history endpoint | Yes |
| 2026-03-01 | Milestone 3 complete: departments, items master, dept-item config, setup endpoints | Yes |
| 2026-03-01 | Milestone 2 complete: users, hotels, agent mappings, JWT auth, RBAC | Yes |
| 2026-03-01 | Milestone 1 complete: scaffold, Docker, config, Alembic | No |
| 2026-02-28 | Initial project blueprint and README created | No |

> Update this table whenever a database schema change is made (e.g., "Added GST column to Hotels table").
