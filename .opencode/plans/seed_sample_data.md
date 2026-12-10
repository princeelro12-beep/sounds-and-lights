# Plan: Insert Sample Customer and Booking Data

## Overview
Add sample customer users and bookings to the database seeding process in `app/seed/seed_data.py`. This will populate the database with realistic test data when the application starts.

## Changes Required

### 1. Update Imports in `app/seed/seed_data.py`
Add necessary imports for:
- `Booking`, `BookingAddOn`, `BookingEquipment`, `BookingExtra`, `BookingStatusHistory` from `app.models.booking`
- `CustomerUser` from `app.models.customer`
- `BookingEventType`, `BookingSource`, `BookingStatus`, `PaymentStatus` from `app.models.enums`
- `resolve_window`, `utcnow` from `app.core.time_utils`
- `generate_reference` from `app.services.booking_service`
- `compute_quote` from `app.services.pricing_service`
- `date`, `time`, `timedelta` from `datetime`

### 2. Add Sample Customer Data
Create 5 realistic customer profiles:
1. **Alice Smith** (wedding planner) - verified, active
2. **Bob Johnson** (corporate events) - active, not verified
3. **Carol Williams** (DJ/entertainment) - verified, active
4. **David Brown** (private parties) - active, not verified
5. **Emma Davis** (festival organizer) - verified, active

### 3. Add Sample Booking Data
Create 8 bookings with varied statuses and packages:
1. Alice - Wedding Package - CONFIRMED, DEPOSIT_PAID (future date)
2. Alice - Acoustic Set - COMPLETED, PAID (past date)
3. Bob - Corporate Conference AV - CONFIRMED, DEPOSIT_PAID (future date)
4. Bob - DJ Party Package - PENDING, UNPAID (future date)
5. Carol - DJ Party Package - CONFIRMED, DEPOSIT_PAID (future date)
6. David - Acoustic Set - CANCELLED, UNPAID (future date)
7. Emma - Festival/Outdoor Stage - CONFIRMED, DEPOSIT_PAID (future date)
8. Emma - Major Concert Setup - PENDING, UNPAID (future date)

### 4. Create Seeding Function
Add `seed_customers_and_bookings(session: Session) -> dict[str, int]` function that:
- Creates customer users with hashed passwords
- Creates bookings with proper pricing (using `compute_quote`)
- Creates `BookingEquipment` allocations for each booking
- Creates `BookingStatusHistory` entries
- Links bookings to customer users where appropriate

### 5. Integrate into `seed_database`
Call the new seeding function from `seed_database()` after packages are created.

## Implementation Details

### Customer Data Structure
```python
CUSTOMERS: list[dict] = [
    {
        "username": "alice_smith",
        "email": "alice.smith@eventspro.com",
        "password": "AliceEvents2024!",
        "full_name": "Alice Smith",
        "is_verified": True,
        "is_active": True,
    },
    # ... 4 more customers
]
```

### Booking Creation Process
For each booking:
1. Get the package by slug
2. Compute quote using `compute_quote()`
3. Resolve timezone-aware UTC datetimes using `resolve_window()`
4. Create `Booking` record with all required fields
5. Create `BookingEquipment` records for package items
6. Create `BookingStatusHistory` record
7. Link to customer user if applicable

### Date Strategy
- Future dates: 30-180 days from now (within 730-day limit)
- Past date for completed booking: 30 days ago
- All times in "America/New_York" timezone

## Verification
After implementation, run the application (`python run.py`) and verify:
- Customers appear in admin panel
- Bookings appear in admin panel and customer portal
- Booking details show correct pricing, status, and equipment allocations