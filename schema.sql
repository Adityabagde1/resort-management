-- ============================================
-- THS MYSTIC BLOOM RESORT — DATABASE SCHEMA
-- PostgreSQL
-- ============================================

-- Drop existing tables (for fresh setup)
-- DROP TABLE IF EXISTS blocked_dates, bookings, guests, villas CASCADE;

-- ========================
-- VILLAS
-- ========================
CREATE TABLE IF NOT EXISTS villas (
    id                      SERIAL PRIMARY KEY,
    name                    VARCHAR(200) NOT NULL,
    slug                    VARCHAR(100) UNIQUE NOT NULL,
    description             TEXT,
    bedrooms                INTEGER DEFAULT 4,
    bathrooms               INTEGER DEFAULT 5,
    max_guests              INTEGER DEFAULT 8,
    base_price_per_night    DECIMAL(10,2) NOT NULL,
    is_active               BOOLEAN DEFAULT TRUE,
    created_at              TIMESTAMP DEFAULT NOW()
);

-- ========================
-- GUESTS
-- ========================
CREATE TABLE IF NOT EXISTS guests (
    id           SERIAL PRIMARY KEY,
    first_name   VARCHAR(100) NOT NULL,
    last_name    VARCHAR(100) NOT NULL,
    email        VARCHAR(200) UNIQUE NOT NULL,
    phone        VARCHAR(20),
    address      TEXT,
    created_at   TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_guests_email ON guests(email);

-- ========================
-- BOOKINGS
-- ========================
CREATE TABLE IF NOT EXISTS bookings (
    id               SERIAL PRIMARY KEY,
    booking_ref      VARCHAR(20) UNIQUE NOT NULL,
    villa_id         INTEGER REFERENCES villas(id) ON DELETE SET NULL,
    guest_id         INTEGER REFERENCES guests(id) ON DELETE SET NULL,

    -- Denormalized guest info (for faster reads & historical record)
    first_name       VARCHAR(100) NOT NULL,
    last_name        VARCHAR(100) NOT NULL,
    email            VARCHAR(200) NOT NULL,
    phone            VARCHAR(20),
    address          TEXT,

    -- Stay details
    checkin_date     DATE NOT NULL,
    checkout_date    DATE NOT NULL,
    nights           INTEGER NOT NULL,
    adults           INTEGER NOT NULL DEFAULT 2,
    children         INTEGER NOT NULL DEFAULT 0,

    -- Meal plan: none | breakfast | half_board | full_board
    meal_plan        VARCHAR(30) DEFAULT 'none',

    -- Payment: pay_now | pay_at_property
    payment_method   VARCHAR(30) DEFAULT 'pay_now',

    -- Pricing
    base_amount      DECIMAL(10,2),
    meal_amount      DECIMAL(10,2) DEFAULT 0,
    tax_amount       DECIMAL(10,2) DEFAULT 0,
    total_amount     DECIMAL(10,2) NOT NULL,

    -- Misc
    special_requests TEXT,

    -- Status: pending | confirmed | cancelled | checked_in | checked_out
    status           VARCHAR(30) DEFAULT 'pending',

    created_at       TIMESTAMP DEFAULT NOW(),
    updated_at       TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_bookings_checkin    ON bookings(checkin_date);
CREATE INDEX IF NOT EXISTS idx_bookings_status     ON bookings(status);
CREATE INDEX IF NOT EXISTS idx_bookings_email      ON bookings(email);
CREATE INDEX IF NOT EXISTS idx_bookings_ref        ON bookings(booking_ref);

-- ========================
-- BLOCKED DATES (manual)
-- ========================
CREATE TABLE IF NOT EXISTS blocked_dates (
    id           SERIAL PRIMARY KEY,
    villa_id     INTEGER REFERENCES villas(id) ON DELETE CASCADE,
    blocked_date DATE NOT NULL,
    reason       VARCHAR(200),
    created_at   TIMESTAMP DEFAULT NOW(),
    UNIQUE(villa_id, blocked_date)
);

-- ========================
-- AUTO-UPDATE updated_at
-- ========================
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS set_bookings_updated_at ON bookings;
CREATE TRIGGER set_bookings_updated_at
BEFORE UPDATE ON bookings
FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- ========================
-- SEED DATA
-- ========================

-- Default Villa
INSERT INTO villas (name, slug, description, bedrooms, bathrooms, max_guests, base_price_per_night)
VALUES (
    'Rose Bud Villa – 4 BHK',
    'rose-bud-4bhk',
    'Spacious 4-bedroom villa with private pool, garden, and mountain views in Kamshet, Near Lonavala.',
    4, 5, 8, 10181.00
) ON CONFLICT (slug) DO NOTHING;

-- Sample Guests
INSERT INTO guests (first_name, last_name, email, phone, address) VALUES
    ('Arjun',  'Sharma', 'arjun@example.com',  '9876543210', 'Pune, Maharashtra'),
    ('Priya',  'Nair',   'priya@example.com',   '9765432109', 'Mumbai, Maharashtra'),
    ('Rohan',  'Mehta',  'rohan@example.com',   '9654321098', 'Nashik, Maharashtra'),
    ('Sneha',  'Patil',  'sneha@example.com',   '9543210987', 'Aurangabad, Maharashtra'),
    ('Vikram', 'Singh',  'vikram@example.com',  '9432109876', 'Nagpur, Maharashtra')
ON CONFLICT (email) DO NOTHING;

-- Sample Bookings
INSERT INTO bookings (
    booking_ref, villa_id, guest_id,
    first_name, last_name, email, phone,
    checkin_date, checkout_date, nights, adults, children,
    meal_plan, payment_method, base_amount, meal_amount, tax_amount, total_amount,
    special_requests, status
) VALUES
(
    'THS-A1B2C3', 1, 1,
    'Arjun', 'Sharma', 'arjun@example.com', '9876543210',
    '2025-05-27', '2025-05-29', 2, 4, 2,
    'breakfast', 'pay_now',
    20362, 7942, 8726, 28362,
    'Early check-in requested', 'confirmed'
),
(
    'THS-D4E5F6', 1, 2,
    'Priya', 'Nair', 'priya@example.com', '9765432109',
    '2025-06-01', '2025-06-03', 2, 6, 0,
    'full_board', 'pay_at_property',
    20362, 20160, 12381, 52903,
    '', 'pending'
),
(
    'THS-G7H8I9', 1, 3,
    'Rohan', 'Mehta', 'rohan@example.com', '9654321098',
    '2025-06-07', '2025-06-08', 1, 2, 1,
    'none', 'pay_now',
    10181, 0, 3143, 13324,
    'Baby cot needed', 'confirmed'
),
(
    'THS-J1K2L3', 1, 4,
    'Sneha', 'Patil', 'sneha@example.com', '9543210987',
    '2025-05-29', '2025-05-31', 2, 8, 0,
    'half_board', 'pay_now',
    20362, 14052, 10570, 45792,
    '', 'checked_in'
),
(
    'THS-M4N5O6', 1, 5,
    'Vikram', 'Singh', 'vikram@example.com', '9432109876',
    '2025-05-20', '2025-05-21', 1, 2, 0,
    'breakfast', 'pay_now',
    10181, 3971, 4369, 18521,
    '', 'checked_out'
)
ON CONFLICT (booking_ref) DO NOTHING;
