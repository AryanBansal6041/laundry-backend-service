# Code Audit — Issues Found

Post-Milestone 8 review of the codebase after E2E testing.

---

## P0 — Critical (Production blockers)

### 1. No tenant scoping on challan submission endpoints

**Files:** `app/api/v1/challans.py` (lines 29–44), `app/services/challan_service.py`

The `POST /challans/pickup`, `POST /challans/delivery`, and `PATCH /challans/{id}` endpoints accept `hotel_id` from the **request body** and never verify the caller has access to that hotel. A Sunrise agent could submit a pickup for Grand by putting Grand's `hotel_id` in the payload.

The GET endpoints (`/hotel/{hotel_id}`, `/hotel/{hotel_id}/pending-deliveries`) correctly use the `scoped_hotel_id` dependency, but the mutation endpoints bypass it entirely.

**Fix:** Validate `payload.hotel_id` against the user's access (same logic as `scoped_hotel_id`) before processing. For the edit endpoint, verify the challan's `hotel_id` matches the user's scope.

---

### 2. Race condition on concurrent balance creation

**File:** `app/services/challan_service.py` (lines 18–42)

`_get_or_create_balance` does a `SELECT` then conditionally `INSERT`. Two concurrent requests for the same hotel/dept/item can both read `None`, both insert, and the second will crash with a `UniqueConstraint` violation (`IntegrityError`).

**Fix:** Either use `SELECT ... FOR UPDATE` with a retry loop, or use PostgreSQL's `INSERT ... ON CONFLICT DO NOTHING` followed by a `SELECT`, or wrap in a serializable transaction.

---

## P1 — High (Data integrity risks)

### 3. No input validation on qty and damaged_qty

**File:** `app/schemas/challan.py` (lines 12–15)

```python
class ChallanItemPayload(BaseModel):
    item_id: uuid.UUID
    qty: int
    damaged_qty: int = 0
```

No `ge=0` or `ge=1` constraints. A user could submit `qty: -5` or `damaged_qty: -10`, which would corrupt the ledger by adding/subtracting negative quantities.

**Fix:** Add `qty: int = Field(ge=1)` and `damaged_qty: int = Field(ge=0)`.

---

### 4. No dept/hotel/item relationship validation on submission

**Files:** `app/services/challan_service.py` (`submit_pickup`, `submit_delivery`)

The `dept_id` from the payload is used directly without verifying:
- The department exists
- The department belongs to the specified `hotel_id`
- The items in the payload are linked to that department via `dept_item_config`

An agent could submit a challan with mismatched hotel/department or with items that aren't configured for that department, leading to orphaned ledger entries and broken billing calculations.

**Fix:** Query `Department` to verify it exists and belongs to `hotel_id`. Optionally validate each `item_id` exists in `dept_item_config` for that department.

---

### 5. No ownership check on confirm-upload

**File:** `app/api/v1/challans.py` (lines 138–154)

Any authenticated agent/admin can attach any `s3_key` to any challan by UUID. No check that the caller owns the challan or has access to its hotel.

**Fix:** After fetching the challan, verify the user has access to `challan.hotel_id` using the same scoping logic as other endpoints.

---

## P2 — Medium (Logic concerns)

### 6. Cumulative damage is scoped across ALL challans, not per challan_number

**File:** `app/services/challan_service.py` (lines 45–62)

`_cumulative_pickup_damaged` sums `damaged_qty` across **all** PICKUP challans for a hotel/dept/item — not just the one linked to the current delivery's `challan_number`. Example:

- CN-001 pickup: 2 damaged bedsheets
- CN-004 pickup: 1 damaged bedsheet
- CN-001 delivery claims 4 damaged → `max(0, 4 - 3) = 1` instead of `max(0, 4 - 2) = 2`

Damage reported on one pickup suppresses damage attribution on an unrelated delivery. This may be intentional (laundry-wide damage tracking) but is worth confirming against business requirements.

**Fix (if it's a bug):** Add `.where(Challan.challan_number == challan_number)` to scope per challan pair, or redesign damage tracking to be per-challan rather than cumulative.

---

### 7. Edit reversal can push ledger negative

**File:** `app/services/challan_service.py` (lines 186–195)

When reversing a pickup edit, `qty_in_laundry -= old_item.qty` could go negative if items were already delivered between the original submission and the edit. Similarly `total_damaged_by_laundry` could go negative. There are no DB-level `CHECK` constraints preventing this.

**Fix:** Add a guard: if `balance.qty_in_laundry < old_item.qty` after reversal, reject the edit with a 400 error. Also consider adding `CHECK (qty_in_laundry >= 0)` at the database level.

---

### 8. Damage liability is a raw count, not a monetary value

**File:** `app/services/billing_service.py` (lines 156–161)

```python
damage_liability = float(damage_result.scalar() or 0)
grand_total = float(hotel_grand_total) - damage_liability
```

`damage_liability` is the **count of damaged items** (e.g., 23), subtracted directly from a **monetary amount** (e.g., ₹737). Subtracting 23 items from ₹737 gives ₹714, which mixes units. Damage liability should be a monetary value (count × replacement cost per item) or handled as a separate line item rather than subtracted from the billing total.

**Fix:** Either multiply damage counts by a per-item replacement cost, or report `damage_liability` as informational only (don't subtract from `grand_total`), and let the business decide the deduction.

---

## P3 — Low (Polish / UX)

### 9. Silent auth failure doesn't distinguish expired vs invalid tokens

**File:** `app/core/security.py` (lines 26–30)

```python
def decode_access_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.JWT_SECRET, algorithms=[ALGORITHM])
    except JWTError:
        return {}
```

All JWT errors (expired, tampered, malformed) return `{}`, leading to a generic "Invalid token" 401. Users can't tell if their token expired (re-login) vs was tampered (security issue).

**Fix:** Catch `ExpiredSignatureError` separately and return a distinct error message like "Token expired, please re-login."

---

### 10. damaged_qty can exceed qty

**File:** `app/schemas/challan.py`

Nothing prevents `damaged_qty: 50, qty: 10`. Delivering 10 items but claiming 50 are damaged doesn't make physical sense.

**Fix:** Add a Pydantic model validator:

```python
@model_validator(mode="after")
def check_damaged_lte_qty(self):
    if self.damaged_qty > self.qty:
        raise ValueError("damaged_qty cannot exceed qty")
    return self
```

---

## Summary

| Priority | # | Issue | Type |
|----------|---|-------|------|
| P0 | 1 | No tenant scoping on pickup/delivery/edit | Security |
| P0 | 2 | Race condition on balance creation | Data integrity |
| P1 | 3 | No input validation on qty/damaged_qty | Data integrity |
| P1 | 4 | No dept/hotel/item relationship validation | Data integrity |
| P1 | 5 | No ownership check on confirm-upload | Security |
| P2 | 6 | Cumulative damage scoped across all challans | Logic |
| P2 | 7 | Edit reversal can push ledger negative | Logic |
| P2 | 8 | Damage liability is count not monetary | Business logic |
| P3 | 9 | Silent auth failure (expired vs invalid) | UX |
| P3 | 10 | damaged_qty can exceed qty | Validation |
