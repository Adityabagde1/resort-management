"""
THS Mystic Bloom Resort Management System
Flask Backend with PostgreSQL Database
"""

from flask import Flask, request, jsonify, send_from_directory, render_template
from flask_cors import CORS
import psycopg2
import psycopg2.extras
import os
import random
import string
from datetime import datetime, date
from functools import wraps

# ========================
# APP SETUP
# ========================
app = Flask(__name__, template_folder='templates', static_folder='static')
CORS(app)

# ========================
# DATABASE CONFIG
# ========================
DB_CONFIG = {
    'host': os.getenv('DB_HOST', 'localhost'),
    'port': os.getenv('DB_PORT', '5432'),
    'database': os.getenv('DB_NAME', 'ths_resort'),
    'user': os.getenv('DB_USER', 'postgres'),
    'password': os.getenv('DB_PASSWORD', 'password'),
}

def get_db():
    """Get PostgreSQL connection."""
    conn = psycopg2.connect(**DB_CONFIG)
    return conn

def db_execute(query, params=None, fetch=None):
    """Execute a query and optionally fetch results."""
    conn = get_db()
    try:
        with conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(query, params)
                if fetch == 'one':
                    return cur.fetchone()
                elif fetch == 'all':
                    return cur.fetchall()
                elif fetch == 'lastrowid':
                    return cur.fetchone()
    finally:
        conn.close()

# ========================
# UTILITIES
# ========================
def generate_booking_ref():
    """Generate a unique booking reference like THS-ABC123."""
    chars = string.ascii_uppercase + string.digits
    suffix = ''.join(random.choices(chars, k=6))
    return f'THS-{suffix}'

def serialize(obj):
    """JSON-serialize dates."""
    if isinstance(obj, (date, datetime)):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")

def jsonify_rows(rows):
    """Convert RealDict rows to JSON-safe dicts."""
    if rows is None:
        return []
    result = []
    for row in rows:
        d = {}
        for k, v in dict(row).items():
            if isinstance(v, (date, datetime)):
                d[k] = v.isoformat()
            else:
                d[k] = v
        result.append(d)
    return result

# ========================
# DATABASE INITIALIZATION
# ========================
def init_db():
    """Create tables if they don't exist."""
    schema = """
    -- Villas table
    CREATE TABLE IF NOT EXISTS villas (
        id SERIAL PRIMARY KEY,
        name VARCHAR(200) NOT NULL,
        slug VARCHAR(100) UNIQUE NOT NULL,
        description TEXT,
        bedrooms INTEGER DEFAULT 4,
        bathrooms INTEGER DEFAULT 5,
        max_guests INTEGER DEFAULT 8,
        base_price_per_night DECIMAL(10,2) NOT NULL,
        is_active BOOLEAN DEFAULT TRUE,
        created_at TIMESTAMP DEFAULT NOW()
    );

    -- Guests table
    CREATE TABLE IF NOT EXISTS guests (
        id SERIAL PRIMARY KEY,
        first_name VARCHAR(100) NOT NULL,
        last_name VARCHAR(100) NOT NULL,
        email VARCHAR(200) UNIQUE NOT NULL,
        phone VARCHAR(20),
        address TEXT,
        created_at TIMESTAMP DEFAULT NOW()
    );

    -- Bookings table
    CREATE TABLE IF NOT EXISTS bookings (
        id SERIAL PRIMARY KEY,
        booking_ref VARCHAR(20) UNIQUE NOT NULL,
        villa_id INTEGER REFERENCES villas(id),
        guest_id INTEGER REFERENCES guests(id),
        first_name VARCHAR(100) NOT NULL,
        last_name VARCHAR(100) NOT NULL,
        email VARCHAR(200) NOT NULL,
        phone VARCHAR(20),
        address TEXT,
        checkin_date DATE NOT NULL,
        checkout_date DATE NOT NULL,
        nights INTEGER NOT NULL,
        adults INTEGER NOT NULL DEFAULT 2,
        children INTEGER NOT NULL DEFAULT 0,
        meal_plan VARCHAR(30) DEFAULT 'none',
        payment_method VARCHAR(30) DEFAULT 'pay_now',
        base_amount DECIMAL(10,2),
        meal_amount DECIMAL(10,2) DEFAULT 0,
        tax_amount DECIMAL(10,2) DEFAULT 0,
        total_amount DECIMAL(10,2) NOT NULL,
        special_requests TEXT,
        status VARCHAR(30) DEFAULT 'pending',
        created_at TIMESTAMP DEFAULT NOW(),
        updated_at TIMESTAMP DEFAULT NOW()
    );

    -- Blocked dates table (for manual blocks)
    CREATE TABLE IF NOT EXISTS blocked_dates (
        id SERIAL PRIMARY KEY,
        villa_id INTEGER REFERENCES villas(id),
        blocked_date DATE NOT NULL,
        reason VARCHAR(200),
        created_at TIMESTAMP DEFAULT NOW(),
        UNIQUE(villa_id, blocked_date)
    );

    -- Seed default villa if empty
    INSERT INTO villas (name, slug, description, bedrooms, bathrooms, max_guests, base_price_per_night)
    VALUES (
        'Rose Bud Villa – 4 BHK',
        'rose-bud-4bhk',
        'Spacious 4-bedroom villa with private pool, garden, and mountain views in Kamshet, Near Lonavala.',
        4, 5, 8, 10181.00
    ) ON CONFLICT (slug) DO NOTHING;
    """
    conn = get_db()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(schema)
        print("✅ Database initialized successfully.")
    except Exception as e:
        print(f"❌ Database init error: {e}")
    finally:
        conn.close()

# ========================
# FRONTEND ROUTES
# ========================
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/booking.html')
@app.route('/booking')
def booking():
    return render_template('booking.html')

@app.route('/admin')
@app.route('/admin.html')
def admin():
    return render_template('admin.html')

# ========================
# API — BOOKINGS
# ========================
@app.route('/api/bookings', methods=['POST'])
def create_booking():
    """Create a new booking."""
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400

    required = ['checkin_date', 'checkout_date', 'first_name', 'last_name', 'email', 'total_amount']
    for field in required:
        if not data.get(field):
            return jsonify({'error': f'Missing required field: {field}'}), 422

    try:
        checkin = datetime.strptime(data['checkin_date'], '%Y-%m-%d').date()
        checkout = datetime.strptime(data['checkout_date'], '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'error': 'Invalid date format. Use YYYY-MM-DD'}), 422

    if checkout <= checkin:
        return jsonify({'error': 'Check-out must be after check-in'}), 422

    nights = (checkout - checkin).days
    booking_ref = generate_booking_ref()

    # Upsert guest
    try:
        guest = db_execute(
            "SELECT id FROM guests WHERE email = %s", 
            (data['email'],), fetch='one'
        )
        if guest:
            guest_id = guest['id']
        else:
            new_guest = db_execute(
                """INSERT INTO guests (first_name, last_name, email, phone, address)
                   VALUES (%s, %s, %s, %s, %s) RETURNING id""",
                (data['first_name'], data['last_name'], data['email'],
                 data.get('phone',''), data.get('address','')),
                fetch='lastrowid'
            )
            guest_id = new_guest['id'] if new_guest else None

        # Create booking
        booking = db_execute(
            """INSERT INTO bookings (
                booking_ref, villa_id, guest_id, first_name, last_name, email, phone, address,
                checkin_date, checkout_date, nights, adults, children,
                meal_plan, payment_method, total_amount, special_requests, status
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'pending')
            RETURNING id, booking_ref""",
            (
                booking_ref,
                data.get('villa_id', 1),
                guest_id,
                data['first_name'], data['last_name'],
                data['email'], data.get('phone',''), data.get('address',''),
                checkin, checkout, nights,
                data.get('adults', 2), data.get('children', 0),
                data.get('meal_plan', 'none'),
                data.get('payment_method', 'pay_now'),
                float(data['total_amount']),
                data.get('special_requests', ''),
            ),
            fetch='lastrowid'
        )

        return jsonify({
            'success': True,
            'booking_ref': booking['booking_ref'],
            'id': booking['id'],
            'message': 'Booking confirmed! Hamid will contact you within 6 hours.'
        }), 201

    except psycopg2.Error as e:
        return jsonify({'error': f'Database error: {str(e)}'}), 500
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/bookings/<int:booking_id>', methods=['GET'])
def get_booking(booking_id):
    booking = db_execute(
        "SELECT * FROM bookings WHERE id = %s", (booking_id,), fetch='one'
    )
    if not booking:
        return jsonify({'error': 'Booking not found'}), 404
    return jsonify(jsonify_rows([booking])[0])


@app.route('/api/bookings/ref/<booking_ref>', methods=['GET'])
def get_booking_by_ref(booking_ref):
    booking = db_execute(
        "SELECT * FROM bookings WHERE booking_ref = %s", (booking_ref,), fetch='one'
    )
    if not booking:
        return jsonify({'error': 'Booking not found'}), 404
    return jsonify(jsonify_rows([booking])[0])

# ========================
# API — ADMIN
# ========================
@app.route('/api/admin/stats', methods=['GET'])
def admin_stats():
    try:
        stats = db_execute("""
            SELECT 
                COUNT(*) as total,
                COUNT(CASE WHEN status = 'confirmed' THEN 1 END) as confirmed,
                COUNT(CASE WHEN status = 'pending' THEN 1 END) as pending,
                COUNT(CASE WHEN status = 'cancelled' THEN 1 END) as cancelled,
                COALESCE(SUM(total_amount), 0) as revenue,
                COALESCE(AVG(total_amount), 0) as avg_booking
            FROM bookings
        """, fetch='one')
        return jsonify({
            'total': int(stats['total']),
            'confirmed': int(stats['confirmed']),
            'pending': int(stats['pending']),
            'cancelled': int(stats['cancelled']),
            'revenue': float(stats['revenue']),
            'avg_booking': float(stats['avg_booking'])
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/bookings', methods=['GET'])
def admin_get_bookings():
    status = request.args.get('status', '')
    limit = request.args.get('limit', 100)
    try:
        if status:
            rows = db_execute(
                "SELECT * FROM bookings WHERE status = %s ORDER BY created_at DESC LIMIT %s",
                (status, limit), fetch='all'
            )
        else:
            rows = db_execute(
                "SELECT * FROM bookings ORDER BY created_at DESC LIMIT %s",
                (limit,), fetch='all'
            )
        return jsonify({'bookings': jsonify_rows(rows or [])})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/bookings/<int:booking_id>/status', methods=['PATCH'])
def update_booking_status(booking_id):
    data = request.get_json()
    new_status = data.get('status')
    valid_statuses = ['pending', 'confirmed', 'cancelled', 'checked_in', 'checked_out']
    if new_status not in valid_statuses:
        return jsonify({'error': 'Invalid status'}), 422
    try:
        db_execute(
            "UPDATE bookings SET status = %s, updated_at = NOW() WHERE id = %s",
            (new_status, booking_id)
        )
        return jsonify({'success': True, 'status': new_status})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/guests', methods=['GET'])
def admin_get_guests():
    try:
        rows = db_execute("""
            SELECT g.*, 
                   COUNT(b.id) as total_bookings,
                   COALESCE(SUM(b.total_amount), 0) as total_spent
            FROM guests g
            LEFT JOIN bookings b ON b.guest_id = g.id
            GROUP BY g.id
            ORDER BY g.created_at DESC
        """, fetch='all')
        return jsonify({'guests': jsonify_rows(rows or [])})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/availability', methods=['GET'])
def admin_availability():
    year = request.args.get('year', datetime.now().year)
    month = request.args.get('month', datetime.now().month)
    try:
        rows = db_execute("""
            SELECT DISTINCT generate_series(checkin_date, checkout_date - 1, '1 day'::interval)::date as booked_date
            FROM bookings
            WHERE status NOT IN ('cancelled')
            AND EXTRACT(YEAR FROM checkin_date) = %s
            AND EXTRACT(MONTH FROM checkin_date) = %s
        """, (year, month), fetch='all')
        booked_dates = [str(r['booked_date']) for r in (rows or [])]
        return jsonify({'booked_dates': booked_dates})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/revenue', methods=['GET'])
def admin_revenue():
    try:
        data = db_execute("""
            SELECT
                COALESCE(SUM(CASE WHEN DATE_TRUNC('month', checkin_date) = DATE_TRUNC('month', NOW()) 
                    THEN total_amount END), 0) as this_month,
                COALESCE(SUM(CASE WHEN DATE_TRUNC('year', checkin_date) = DATE_TRUNC('year', NOW()) 
                    THEN total_amount END), 0) as this_year,
                COALESCE(AVG(total_amount), 0) as avg_booking,
                COUNT(*) as total_bookings
            FROM bookings
            WHERE status NOT IN ('cancelled')
        """, fetch='one')
        return jsonify({
            'this_month': float(data['this_month']),
            'this_year': float(data['this_year']),
            'avg_booking': float(data['avg_booking']),
            'total_bookings': int(data['total_bookings'])
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ========================
# HEALTH CHECK
# ========================
@app.route('/api/health', methods=['GET'])
def health():
    try:
        db_execute("SELECT 1", fetch='one')
        return jsonify({'status': 'ok', 'database': 'connected'})
    except Exception as e:
        return jsonify({'status': 'ok', 'database': 'disconnected', 'error': str(e)})

# ========================
# RUN
# ========================
if __name__ == '__main__':
    print("🌺 THS Mystic Bloom Resort Management System")
    print("=" * 50)
    try:
        init_db()
    except Exception as e:
        print(f"⚠️  Could not initialize DB (will run in demo mode): {e}")
    print("🚀 Starting server at http://localhost:5000")
    app.run(debug=True, host='0.0.0.0', port=5000)
