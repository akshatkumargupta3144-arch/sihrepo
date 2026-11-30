import sqlite3
import os
import sys
import json
import base64
import re
import urllib.request
import urllib.error
from datetime import datetime, date
from flask import Flask, request, jsonify, render_template

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
DB_PATH = os.path.join(BASE_DIR, "kharid_saathi.db")

app = Flask(__name__, root_path=BASE_DIR, template_folder=TEMPLATES_DIR)

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db(reset=False):
    conn = get_db()
    c = conn.cursor()
    
    if reset:
        c.execute("DROP TABLE IF EXISTS sms_logs")
        c.execute("DROP TABLE IF EXISTS tokens")
        c.execute("DROP TABLE IF EXISTS mandi_queue")
        c.execute("DROP TABLE IF EXISTS rates")
        c.execute("DROP TABLE IF EXISTS centres")
        c.execute("DROP TABLE IF EXISTS farmers")
        c.execute("DROP TABLE IF EXISTS mandi_prices")
        c.execute("DROP TABLE IF EXISTS weather_advisory")
        c.execute("DROP TABLE IF EXISTS voice_logs")
    
    # Farmers table
    c.execute("""
    CREATE TABLE IF NOT EXISTS farmers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        farmer_id TEXT UNIQUE,
        name TEXT,
        mobile TEXT,
        village TEXT,
        district TEXT,
        land_record TEXT,
        land_area REAL,
        bank_account TEXT,
        sms_lang TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Centres table
    c.execute("""
    CREATE TABLE IF NOT EXISTS centres (
        id INTEGER PRIMARY KEY,
        name_en TEXT,
        name_hi TEXT,
        km REAL,
        yard INTEGER,
        pct INTEGER,
        w TEXT,
        wh TEXT
    )
    """)

    # Rates table
    c.execute("""
    CREATE TABLE IF NOT EXISTS rates (
        centre_id INTEGER PRIMARY KEY,
        wheat INTEGER,
        paddy INTEGER,
        maize INTEGER,
        cotton INTEGER,
        updated_at TEXT,
        FOREIGN KEY(centre_id) REFERENCES centres(id)
    )
    """)

    # Tokens / Bookings table
    c.execute("""
    CREATE TABLE IF NOT EXISTS tokens (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        token_no INTEGER,
        farmer_id TEXT,
        farmer_name TEXT,
        mobile TEXT,
        crop TEXT,
        qty INTEGER,
        quintals REAL,
        centre_id INTEGER,
        status TEXT, -- 'done', 'weighing', 'atgate', 'enroute', 'home', 'cancelled'
        gate_code TEXT,
        booking_date TEXT,
        moisture REAL,
        accepted_quintals REAL,
        jform_no TEXT,
        payment_amount INTEGER,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Queue state table
    c.execute("""
    CREATE TABLE IF NOT EXISTS mandi_queue (
        centre_id INTEGER PRIMARY KEY,
        serving INTEGER,
        ahead INTEGER,
        rate INTEGER,
        is_slow INTEGER,
        total_today INTEGER
    )
    """)

    # SMS logs table
    c.execute("""
    CREATE TABLE IF NOT EXISTS sms_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        mobile TEXT,
        recipient_name TEXT DEFAULT 'Farmer',
        message TEXT,
        sent_at TEXT
    )
    """)
    try:
        c.execute("ALTER TABLE sms_logs ADD COLUMN recipient_name TEXT DEFAULT 'Farmer'")
    except Exception:
        pass

    c.execute("""
    CREATE TABLE IF NOT EXISTS voice_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        query_text TEXT,
        response_text TEXT,
        crop_detected TEXT,
        location_detected TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # ── Mandi Prices table (Voice AI feature) ──
    c.execute("""
    CREATE TABLE IF NOT EXISTS mandi_prices (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        crop TEXT NOT NULL,
        mandi_name TEXT NOT NULL,
        state TEXT DEFAULT 'Punjab',
        district TEXT,
        min_price INTEGER,
        max_price INTEGER,
        modal_price INTEGER,
        unit TEXT DEFAULT 'per quintal',
        price_date TEXT,
        source TEXT DEFAULT 'eNAM / Agmarknet',
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # ── Weather Advisory table (Voice AI feature) ──
    c.execute("""
    CREATE TABLE IF NOT EXISTS weather_advisory (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        location TEXT NOT NULL,
        district TEXT,
        state TEXT DEFAULT 'Punjab',
        temp_c REAL,
        humidity_pct REAL,
        rainfall_mm REAL DEFAULT 0,
        wind_speed_kmh REAL,
        weather_condition TEXT,
        advisory_text TEXT,
        forecast_date TEXT,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    conn.commit()

    # Check if empty, seed default initial data
    c.execute("SELECT COUNT(*) FROM centres")
    if c.fetchone()[0] == 0:
        centres_data = [
            (0, "Payal Centre", "पायल केंद्र", 22, 6, 18, "35 min", "35 मिनट"),
            (1, "Khanna Grain Market", "खन्ना अनाज मंडी", 14, 18, 34, "1 hr 10 min", "1 घंटा 10 मिनट"),
            (2, "Doraha Centre", "दोराहा केंद्र", 19, 31, 62, "2 hr 20 min", "2 घंटा 20 मिनट"),
            (3, "Sahnewal Centre", "साहनेवाल केंद्र", 8, 52, 94, "4 hr 00 min", "4 घंटा 00 मिनट")
        ]
        c.executemany("INSERT INTO centres VALUES (?,?,?,?,?,?,?,?)", centres_data)

        rates_data = [
            (0, 2425, 2300, 2225, 7521, "today, 9:15 am"),
            (1, 2410, 2290, 2210, 7480, "today, 8:50 am"),
            (2, 2400, 2280, 2200, 7450, "yesterday, 6:30 pm"),
            (3, 2440, 2310, 2230, 7550, "today, 9:02 am")
        ]
        c.executemany("INSERT INTO rates VALUES (?,?,?,?,?,?)", rates_data)

        queue_data = [
            (0, 40, 18, 9, 0, 60),
            (1, 15, 18, 8, 0, 50),
            (2, 20, 31, 7, 0, 55),
            (3, 10, 52, 6, 0, 70)
        ]
        c.executemany("INSERT INTO mandi_queue VALUES (?,?,?,?,?,?)", queue_data)

        # Pre-seed other farmers in the mandi queue
        mock_farmers = [
            (36, "FID-1036", "Amarjit Kaur", "9876500001", "wheat", 2, 50.0, 0, "done", "PB-PYL-1036"),
            (37, "FID-1037", "Ranjit Singh", "9876500002", "wheat", 3, 75.0, 0, "done", "PB-PYL-1037"),
            (38, "FID-1038", "Karam Chand", "9876500003", "paddy", 1, 25.0, 0, "done", "PB-PYL-1038"),
            (39, "FID-1039", "Iqbal Singh", "9876500004", "wheat", 4, 100.0, 0, "done", "PB-PYL-1039"),
            (40, "FID-1040", "Baldev Singh", "9876500005", "wheat", 2, 50.0, 0, "weighing", "PB-PYL-1040"),
            (41, "FID-1041", "Harjit Kaur", "9876500006", "paddy", 1, 25.0, 0, "atgate", "PB-PYL-1041"),
            (43, "FID-1043", "Manjit Singh", "9876500008", "maize", 2, 50.0, 0, "enroute", "PB-PYL-1043"),
            (44, "FID-1044", "Sukhdev Singh", "9876500009", "wheat", 4, 100.0, 0, "enroute", "PB-PYL-1044"),
            (45, "FID-1045", "Rajwinder Kaur", "9876500010", "paddy", 2, 50.0, 0, "enroute", "PB-PYL-1045"),
            (46, "FID-1046", "Nirmal Singh", "9876500011", "wheat", 3, 75.0, 0, "home", "PB-PYL-1046"),
            (47, "FID-1047", "Paramjit Kaur", "9876500012", "cotton", 1, 25.0, 0, "home", "PB-PYL-1047")
        ]
        for f in mock_farmers:
            c.execute("""
            INSERT INTO tokens (token_no, farmer_id, farmer_name, mobile, crop, qty, quintals, centre_id, status, gate_code, booking_date, moisture, accepted_quintals, jform_no, payment_amount)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '12 April 2026', 11.2, 74.6, 'JF/PB/2026/88421', 172752)
            """, f)

        conn.commit()

    # Pre-seed slot booking SMS for all booked farmers so Mandi Officer sees complete booking intake
    c.execute("SELECT COUNT(*) FROM sms_logs WHERE message LIKE '%Booking confirmed%'")
    if c.fetchone()[0] == 0:
        mock_sms = [
            ("9876500001", "Amarjit Kaur", "KHARID SAATHI\nBooking confirmed.\nToken: T-36\nFarmer: Amarjit Kaur\nCrop: Wheat, 2 trolleys (50.0 qtl)\nCentre: Payal Centre\nExpected wait: 35 min\nGate code: PB-PYL-1036", "08:15 AM"),
            ("9876500002", "Ranjit Singh", "KHARID SAATHI\nBooking confirmed.\nToken: T-37\nFarmer: Ranjit Singh\nCrop: Wheat, 3 trolleys (75.0 qtl)\nCentre: Payal Centre\nExpected wait: 35 min\nGate code: PB-PYL-1037", "08:22 AM"),
            ("9876500003", "Karam Chand", "KHARID SAATHI\nBooking confirmed.\nToken: T-38\nFarmer: Karam Chand\nCrop: Paddy, 1 trolley (25.0 qtl)\nCentre: Payal Centre\nExpected wait: 35 min\nGate code: PB-PYL-1038", "08:30 AM"),
            ("9876500004", "Iqbal Singh", "KHARID SAATHI\nBooking confirmed.\nToken: T-39\nFarmer: Iqbal Singh\nCrop: Wheat, 4 trolleys (100.0 qtl)\nCentre: Payal Centre\nExpected wait: 35 min\nGate code: PB-PYL-1039", "08:45 AM"),
            ("9876500005", "Baldev Singh", "KHARID SAATHI\nBooking confirmed.\nToken: T-40\nFarmer: Baldev Singh\nCrop: Wheat, 2 trolleys (50.0 qtl)\nCentre: Payal Centre\nExpected wait: 35 min\nGate code: PB-PYL-1040", "09:00 AM"),
            ("9876500006", "Harjit Kaur", "KHARID SAATHI\nBooking confirmed.\nToken: T-41\nFarmer: Harjit Kaur\nCrop: Paddy, 1 trolley (25.0 qtl)\nCentre: Payal Centre\nExpected wait: 35 min\nGate code: PB-PYL-1041", "09:12 AM"),
            ("9876500008", "Manjit Singh", "KHARID SAATHI\nBooking confirmed.\nToken: T-43\nFarmer: Manjit Singh\nCrop: Maize, 2 trolleys (50.0 qtl)\nCentre: Payal Centre\nExpected wait: 35 min\nGate code: PB-PYL-1043", "09:25 AM"),
            ("9876500009", "Sukhdev Singh", "KHARID SAATHI\nBooking confirmed.\nToken: T-44\nFarmer: Sukhdev Singh\nCrop: Wheat, 4 trolleys (100.0 qtl)\nCentre: Payal Centre\nExpected wait: 35 min\nGate code: PB-PYL-1044", "09:35 AM"),
            ("9876500010", "Rajwinder Kaur", "KHARID SAATHI\nBooking confirmed.\nToken: T-45\nFarmer: Rajwinder Kaur\nCrop: Paddy, 2 trolleys (50.0 qtl)\nCentre: Payal Centre\nExpected wait: 35 min\nGate code: PB-PYL-1045", "09:48 AM"),
            ("9876500011", "Nirmal Singh", "KHARID SAATHI\nBooking confirmed.\nToken: T-46\nFarmer: Nirmal Singh\nCrop: Wheat, 3 trolleys (75.0 qtl)\nCentre: Payal Centre\nExpected wait: 35 min\nGate code: PB-PYL-1046", "10:05 AM"),
            ("9876500012", "Paramjit Kaur", "KHARID SAATHI\nBooking confirmed.\nToken: T-47\nFarmer: Paramjit Kaur\nCrop: Cotton, 1 trolley (25.0 qtl)\nCentre: Payal Centre\nExpected wait: 35 min\nGate code: PB-PYL-1047", "10:20 AM")
        ]
        c.executemany("INSERT INTO sms_logs (mobile, recipient_name, message, sent_at) VALUES (?, ?, ?, ?)", mock_sms)
        conn.commit()

    # ── Seed mandi prices if empty ──
    c.execute("SELECT COUNT(*) FROM mandi_prices")
    if c.fetchone()[0] == 0:
        today_str = date.today().isoformat()
        mandi_prices_data = [
            # Punjab mandis
            ('wheat',  'Payal Mandi',       'Punjab', 'Ludhiana',  2380, 2480, 2425, 'per quintal', today_str, 'eNAM'),
            ('paddy',  'Payal Mandi',       'Punjab', 'Ludhiana',  2250, 2350, 2300, 'per quintal', today_str, 'eNAM'),
            ('maize',  'Payal Mandi',       'Punjab', 'Ludhiana',  2180, 2280, 2225, 'per quintal', today_str, 'eNAM'),
            ('cotton', 'Payal Mandi',       'Punjab', 'Ludhiana',  7400, 7600, 7521, 'per quintal', today_str, 'eNAM'),
            ('wheat',  'Khanna Mandi',      'Punjab', 'Ludhiana',  2360, 2460, 2410, 'per quintal', today_str, 'eNAM'),
            ('paddy',  'Khanna Mandi',      'Punjab', 'Ludhiana',  2240, 2340, 2290, 'per quintal', today_str, 'eNAM'),
            ('maize',  'Khanna Mandi',      'Punjab', 'Ludhiana',  2160, 2260, 2210, 'per quintal', today_str, 'eNAM'),
            ('cotton', 'Khanna Mandi',      'Punjab', 'Ludhiana',  7350, 7550, 7480, 'per quintal', today_str, 'eNAM'),
            ('wheat',  'Doraha Mandi',      'Punjab', 'Ludhiana',  2350, 2450, 2400, 'per quintal', today_str, 'eNAM'),
            ('paddy',  'Doraha Mandi',      'Punjab', 'Ludhiana',  2230, 2330, 2280, 'per quintal', today_str, 'eNAM'),
            ('wheat',  'Sahnewal Mandi',    'Punjab', 'Ludhiana',  2390, 2490, 2440, 'per quintal', today_str, 'eNAM'),
            ('paddy',  'Sahnewal Mandi',    'Punjab', 'Ludhiana',  2260, 2360, 2310, 'per quintal', today_str, 'eNAM'),
            # Haryana mandis
            ('wheat',  'Karnal Mandi',      'Haryana', 'Karnal',   2350, 2450, 2395, 'per quintal', today_str, 'Agmarknet'),
            ('paddy',  'Karnal Mandi',      'Haryana', 'Karnal',   2200, 2310, 2260, 'per quintal', today_str, 'Agmarknet'),
            ('wheat',  'Ambala Mandi',      'Haryana', 'Ambala',   2340, 2440, 2385, 'per quintal', today_str, 'Agmarknet'),
            # Tamil Nadu mandis
            ('paddy',  'Thanjavur Mandi',   'Tamil Nadu', 'Thanjavur', 2180, 2290, 2230, 'per quintal', today_str, 'Agmarknet'),
            ('paddy',  'Tiruvarur Mandi',   'Tamil Nadu', 'Tiruvarur', 2150, 2260, 2200, 'per quintal', today_str, 'Agmarknet'),
            ('cotton', 'Coimbatore Mandi',  'Tamil Nadu', 'Coimbatore', 7300, 7500, 7400, 'per quintal', today_str, 'Agmarknet'),
            ('maize',  'Salem Mandi',       'Tamil Nadu', 'Salem',  2100, 2220, 2160, 'per quintal', today_str, 'Agmarknet'),
            # MP mandis
            ('wheat',  'Bhopal Mandi',      'Madhya Pradesh', 'Bhopal', 2320, 2420, 2370, 'per quintal', today_str, 'Agmarknet'),
            ('soybean','Indore Mandi',      'Madhya Pradesh', 'Indore', 4200, 4500, 4350, 'per quintal', today_str, 'Agmarknet'),
            ('potato', 'Agra Mandi',        'Uttar Pradesh', 'Agra',   1350, 1550, 1450, 'per quintal', today_str, 'Agmarknet'),
            ('potato', 'Ludhiana Mandi',    'Punjab', 'Ludhiana',      1280, 1480, 1380, 'per quintal', today_str, 'Agmarknet'),
            ('tomato', 'Nashik Mandi',      'Maharashtra', 'Nashik',   2500, 3100, 2800, 'per quintal', today_str, 'Agmarknet'),
            ('onion',  'Lasalgaon Mandi',   'Maharashtra', 'Nashik',   1600, 2100, 1850, 'per quintal', today_str, 'Agmarknet'),
        ]
        c.executemany("""
            INSERT INTO mandi_prices (crop, mandi_name, state, district, min_price, max_price, modal_price, unit, price_date, source)
            VALUES (?,?,?,?,?,?,?,?,?,?)
        """, mandi_prices_data)
        conn.commit()

    # ── Seed weather advisory if empty ──
    c.execute("SELECT COUNT(*) FROM weather_advisory")
    if c.fetchone()[0] == 0:
        today_str = date.today().isoformat()
        weather_data = [
            ('Payal',      'Ludhiana',    'Punjab',      32.5, 58, 0, 12, 'Clear',
             'Clear sky, good conditions for harvesting. No rain expected for 3 days.', today_str),
            ('Khanna',     'Ludhiana',    'Punjab',      31.8, 62, 0, 10, 'Partly Cloudy',
             'Partly cloudy. Suitable for transport to mandi. Keep grains covered.', today_str),
            ('Doraha',     'Ludhiana',    'Punjab',      33.1, 55, 0, 8, 'Sunny',
             'Hot and sunny. Ensure adequate hydration. Good for drying crops.', today_str),
            ('Sahnewal',   'Ludhiana',    'Punjab',      32.0, 64, 2.5, 15, 'Light Rain',
             'Light drizzle expected. Cover your trolleys with tarpaulin before leaving.', today_str),
            ('Ludhiana',   'Ludhiana',    'Punjab',      32.2, 60, 0, 11, 'Clear',
             'Clear weather. Roads dry, no delays expected for mandi trips.', today_str),
            ('Karnal',     'Karnal',      'Haryana',     34.0, 52, 0, 14, 'Sunny',
             'Hot and dry. Stay hydrated during mandi visits.', today_str),
            ('Ambala',     'Ambala',      'Haryana',     33.5, 56, 0, 9, 'Clear',
             'Clear sky. Good for post-harvest operations.', today_str),
            ('Thanjavur',  'Thanjavur',   'Tamil Nadu',  29.8, 78, 15, 18, 'Heavy Rain',
             'Heavy rain warning! Do NOT transport grains today. Wait for clearance.', today_str),
            ('Coimbatore', 'Coimbatore',  'Tamil Nadu',  28.5, 72, 5, 12, 'Rain',
             'Moderate rain. Use waterproof covering for cotton bales during transport.', today_str),
            ('Salem',      'Salem',       'Tamil Nadu',  30.2, 68, 0, 10, 'Cloudy',
             'Overcast but dry. OK for transport. Rain possible in the evening.', today_str),
            ('Bhopal',     'Bhopal',      'Madhya Pradesh', 35.0, 45, 0, 7, 'Hot',
             'Extreme heat. Avoid mandi visit between 12-3 PM. Carry water.', today_str),
            ('Indore',     'Indore',      'Madhya Pradesh', 34.2, 48, 0, 9, 'Sunny',
             'Hot but clear. Good conditions for soybean transport.', today_str),
        ]
        c.executemany("""
            INSERT INTO weather_advisory (location, district, state, temp_c, humidity_pct, rainfall_mm, wind_speed_kmh, weather_condition, advisory_text, forecast_date)
            VALUES (?,?,?,?,?,?,?,?,?,?)
        """, weather_data)
        conn.commit()

    conn.close()

# Auto-initialize database on load
init_db(reset=False)

def log_sms(mobile, message, recipient_name="Farmer"):
    conn = get_db()
    c = conn.cursor()
    now_time = datetime.now().strftime("%I:%M %p")
    c.execute("INSERT INTO sms_logs (mobile, recipient_name, message, sent_at) VALUES (?, ?, ?, ?)", (mobile, recipient_name, message, now_time))
    conn.commit()
    conn.close()

@app.route("/")
def index():
    try:
        return render_template("index.html")
    except Exception:
        index_path = os.path.join(TEMPLATES_DIR, "index.html")
        with open(index_path, "r", encoding="utf-8") as f:
            return f.read(), 200, {"Content-Type": "text/html; charset=utf-8"}

@app.route("/api/state")
def get_state():
    role = request.args.get("role", "farmer")
    mobile = request.args.get("mobile", "9876543210").strip()

    conn = get_db()
    c = conn.cursor()
    
    # Centres
    c.execute("SELECT * FROM centres ORDER BY id")
    centres = [dict(row) for row in c.fetchall()]

    # Rates
    c.execute("SELECT * FROM rates ORDER BY centre_id")
    rates = [dict(row) for row in c.fetchall()]

    # Mandi Queue
    c.execute("SELECT * FROM mandi_queue WHERE centre_id = 0")
    queue_row = c.fetchone()
    queue_state = dict(queue_row) if queue_row else {"serving": 40, "ahead": 18, "rate": 9, "is_slow": 0, "total_today": 60}

    # Latest Token for logged in farmer
    user_token = None
    if mobile:
        c.execute("SELECT * FROM tokens WHERE mobile = ? AND status != 'cancelled' ORDER BY id DESC LIMIT 1", (mobile,))
        user_token = c.fetchone()

    # SMS logs: Officer gets all notifications; Farmer gets only their own if registered
    if role == "officer":
        c.execute("SELECT message as text, sent_at as tm, mobile, recipient_name FROM sms_logs ORDER BY id DESC LIMIT 100")
        sms_list = [dict(row) for row in c.fetchall()]
    else:
        if mobile:
            c.execute("SELECT message as text, sent_at as tm, mobile, recipient_name FROM sms_logs WHERE mobile = ? OR mobile = 'ALL_FARMERS' ORDER BY id DESC LIMIT 20", (mobile,))
            sms_list = [dict(row) for row in c.fetchall()]
        else:
            sms_list = []

    # Officer Booking stats: how many persons and total quantity booked
    c.execute("SELECT COUNT(*), COALESCE(SUM(qty), 0), COALESCE(SUM(quintals), 0) FROM tokens WHERE status != 'cancelled'")
    b_stats = c.fetchone()
    booking_stats = {
        "total_persons_booked": b_stats[0] if b_stats else 0,
        "total_trolleys_booked": b_stats[1] if b_stats else 0,
        "total_quintals_booked": round(b_stats[2], 1) if b_stats else 0.0
    }

    conn.close()
    return jsonify({
        "status": "success",
        "centres": centres,
        "rates": rates,
        "queue": queue_state,
        "token": dict(user_token) if user_token else None,
        "sms": sms_list,
        "booking_stats": booking_stats
    })

@app.route("/api/register", methods=["POST"])
def register():
    data = request.json or {}
    name = data.get("name", "").strip()
    mobile = data.get("mobile", "").replace(" ", "").strip()
    village = data.get("village", "").strip()
    district = data.get("district", "Ludhiana").strip()
    land_record = data.get("land_record", "").strip()
    land_area = float(data.get("land_area", 8.0) or 8.0)
    bank = data.get("bank", "").strip()
    lang = data.get("lang", "English").strip()

    if not name or not mobile:
        return jsonify({"status": "error", "message": "Name and mobile are required"}), 400

    conn = get_db()
    c = conn.cursor()
    
    # Generate dynamic Farmer ID from land record or fallback
    digits = "".join(ch for ch in land_record if ch.isdigit())
    suffix = digits[-4:] if len(digits) >= 4 else "4207"
    farmer_id = f"FID-{suffix}"

    # Wipe out previous demo messages and any old SMS for this mobile so new registrant gets a clean inbox
    c.execute("DELETE FROM sms_logs WHERE mobile = ?", (mobile,))

    # Update demo token 42 with this newly registered farmer's info
    c.execute("""
    UPDATE tokens 
    SET farmer_name = ?, mobile = ?, farmer_id = ?
    WHERE token_no = 42
    """, (name, mobile, farmer_id))

    c.execute("""
    INSERT OR REPLACE INTO farmers (farmer_id, name, mobile, village, district, land_record, land_area, bank_account, sms_lang)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (farmer_id, name, mobile, village, district, land_record, land_area, bank, lang))
    conn.commit()
    conn.close()

    sms_msg = f"KHARID SAATHI\nRegistration successful.\nFarmer ID: {farmer_id}\nName: {name}\nYou can now book a slot in any mandi."
    log_sms(mobile, sms_msg, recipient_name=name)

    return jsonify({
        "status": "success",
        "farmer_id": farmer_id,
        "name": name,
        "mobile": mobile,
        "message": f"Farmer ID {farmer_id} created successfully."
    })

@app.route("/api/book-slot", methods=["POST"])
def book_slot():
    data = request.json or {}
    crop = data.get("crop", "wheat")
    qty = int(data.get("qty", 3))
    centre_id = int(data.get("centre_id", 0))
    farmer_id = data.get("farmer_id", "FID-4207")
    farmer_name = data.get("farmer_name", "Gurpreet Singh")
    mobile = data.get("mobile", "9876543210").replace(" ", "").strip()
    
    conn = get_db()
    c = conn.cursor()

    # Determine next token number
    token_no = 42

    # Fetch centre name and wait time
    c.execute("SELECT name_en, name_hi, w, wh, yard FROM centres WHERE id = ?", (centre_id,))
    centre_info = c.fetchone()
    centre_name = centre_info["name_en"] if centre_info else "Payal Centre"
    wait_time = centre_info["w"] if centre_info else "35 min"

    # Fetch live rates for this centre
    c.execute("SELECT * FROM rates WHERE centre_id = ?", (centre_id,))
    rate_row = c.fetchone()
    crop_rate = rate_row[crop] if (rate_row and crop in rate_row.keys()) else 2425

    quintals = qty * 25.0
    accepted_quintals = round(quintals - 0.4, 1)
    payment_amt = int(accepted_quintals * crop_rate)

    # Insert or update token
    gate_code = f"PB-PYL-{token_no:04d}"
    c.execute("""
    INSERT OR REPLACE INTO tokens (token_no, farmer_id, farmer_name, mobile, crop, qty, quintals, centre_id, status, gate_code, booking_date, moisture, accepted_quintals, jform_no, payment_amount)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'atgate', ?, '12 April 2026', 11.2, ?, 'JF/PB/2026/88421', ?)
    """, (token_no, farmer_id, farmer_name, mobile, crop, qty, quintals, centre_id, gate_code, accepted_quintals, payment_amt))
    
    conn.commit()
    conn.close()

    sms_msg = f"KHARID SAATHI\nBooking confirmed.\nToken: T-{token_no}\nFarmer: {farmer_name}\nCrop: {crop.capitalize()}, {qty} trolleys ({quintals} qtl)\nCentre: {centre_name}\nExpected wait: {wait_time}\nGate code: {gate_code}"
    log_sms(mobile, sms_msg, recipient_name=farmer_name)

    return jsonify({
        "status": "success",
        "token_no": f"T-{token_no}",
        "token_num": token_no,
        "gate_code": gate_code,
        "crop": crop,
        "qty": qty,
        "centre_name": centre_name,
        "wait_time": wait_time
    })

@app.route("/api/cancel-token", methods=["POST"])
def cancel_token():
    farmer_id = request.json.get("farmer_id", "FID-4207") if request.json else "FID-4207"
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT farmer_name, mobile, token_no FROM tokens WHERE farmer_id = ? AND status != 'cancelled' ORDER BY id DESC LIMIT 1", (farmer_id,))
    t_row = c.fetchone()
    farmer_name = t_row["farmer_name"] if t_row else "Farmer"
    mobile = t_row["mobile"] if t_row else "9876543210"
    token_no = t_row["token_no"] if t_row else 42

    c.execute("UPDATE tokens SET status = 'cancelled' WHERE farmer_id = ?", (farmer_id,))
    conn.commit()
    conn.close()

    sms_msg = f"KHARID SAATHI\nToken T-{token_no} cancelled.\nYour turn has gone to the next farmer.\nYou get the first turn tomorrow at 9 AM."
    log_sms(mobile, sms_msg, recipient_name=farmer_name)

    return jsonify({"status": "success", "message": "Token cancelled successfully"})

@app.route("/api/switch-centre", methods=["POST"])
def switch_centre():
    data = request.json or {}
    centre_id = int(data.get("centre_id", 0))
    farmer_id = data.get("farmer_id", "FID-4207")

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT farmer_name, mobile FROM tokens WHERE farmer_id = ? AND status != 'cancelled' ORDER BY id DESC LIMIT 1", (farmer_id,))
    t_row = c.fetchone()
    farmer_name = t_row["farmer_name"] if t_row else "Farmer"
    mobile = t_row["mobile"] if t_row else "9876543210"

    c.execute("UPDATE tokens SET centre_id = ? WHERE farmer_id = ? AND status != 'cancelled'", (centre_id, farmer_id))
    c.execute("SELECT name_en, w FROM centres WHERE id = ?", (centre_id,))
    centre_info = c.fetchone()
    centre_name = centre_info["name_en"] if centre_info else "Mandi"
    wait_time = centre_info["w"] if centre_info else "25 min"
    conn.commit()
    conn.close()

    sms_msg = f"KHARID SAATHI\nToken moved to {centre_name}.\nNew expected wait: {wait_time}.\nGate code remains valid."
    log_sms(mobile, sms_msg, recipient_name=farmer_name)

    return jsonify({"status": "success", "centre_id": centre_id, "centre_name": centre_name})

@app.route("/api/officer/call-next", methods=["POST"])
def call_next():
    conn = get_db()
    c = conn.cursor()

    # Get current queue state
    c.execute("SELECT serving, ahead FROM mandi_queue WHERE centre_id = 0")
    q = c.fetchone()
    new_serving = (q["serving"] + 1) if q else 41
    new_ahead = max(0, q["ahead"] - 1) if q else 17

    # Update previous token to 'done', next to 'weighing'
    c.execute("UPDATE tokens SET status = 'done' WHERE token_no = ?", (new_serving - 1,))
    c.execute("UPDATE tokens SET status = 'weighing' WHERE token_no = ?", (new_serving,))
    c.execute("UPDATE mandi_queue SET serving = ?, ahead = ? WHERE centre_id = 0", (new_serving, new_ahead))
    
    # Identify farmer for called token
    c.execute("SELECT farmer_name, mobile FROM tokens WHERE token_no = ?", (new_serving,))
    cur_f = c.fetchone()
    fname = cur_f["farmer_name"] if cur_f else f"Token {new_serving}"
    fmob = cur_f["mobile"] if cur_f else "1800-180-2060"

    conn.commit()
    conn.close()

    sms_msg = f"KHARID SAATHI\nToken {new_serving} ({fname}) is being weighed now.\nFarmers with next 3 tokens should reach the gate."
    log_sms(fmob, sms_msg, recipient_name=fname)

    return jsonify({"status": "success", "serving": new_serving, "ahead": new_ahead, "called_farmer": fname})

@app.route("/api/officer/no-show", methods=["POST"])
def no_show():
    conn = get_db()
    c = conn.cursor()

    c.execute("SELECT serving, ahead FROM mandi_queue WHERE centre_id = 0")
    q = c.fetchone()
    cur_serving = q["serving"] if q else 40
    new_serving = cur_serving + 1
    new_ahead = max(0, q["ahead"] - 1) if q else 17

    c.execute("UPDATE tokens SET status = 'noshow' WHERE token_no = ?", (cur_serving,))
    c.execute("UPDATE tokens SET status = 'weighing' WHERE token_no = ?", (new_serving,))
    c.execute("UPDATE mandi_queue SET serving = ?, ahead = ? WHERE centre_id = 0", (new_serving, new_ahead))
    conn.commit()
    conn.close()

    return jsonify({"status": "success", "serving": new_serving, "ahead": new_ahead})

@app.route("/api/officer/toggle-delay", methods=["POST"])
def toggle_delay():
    conn = get_db()
    c = conn.cursor()

    c.execute("SELECT is_slow, rate FROM mandi_queue WHERE centre_id = 0")
    q = c.fetchone()
    is_slow = 0 if (q and q["is_slow"]) else 1
    new_rate = 4 if is_slow else 9

    c.execute("UPDATE mandi_queue SET is_slow = ?, rate = ? WHERE centre_id = 0", (is_slow, new_rate))
    conn.commit()
    conn.close()

    if is_slow:
        sms_msg = "KHARID SAATHI\nWeighbridge breakdown at Payal Centre.\nDO NOT START YET. Stay at home.\nWe will notify you with updated arrival slots."
    else:
        sms_msg = "KHARID SAATHI\nWeighbridge issue resolved at Payal Centre.\nOperations resumed at normal pace."
    log_sms("ALL_FARMERS", sms_msg, recipient_name="All Registered Farmers")

    return jsonify({"status": "success", "is_slow": is_slow, "rate": new_rate})

@app.route("/api/officer/update-rates", methods=["POST"])
def update_rates():
    data = request.json or {}
    centre_id = int(data.get("centre_id", 0))
    wheat = int(data.get("wheat", 2425))
    paddy = int(data.get("paddy", 2300))
    maize = int(data.get("maize", 2225))
    cotton = int(data.get("cotton", 7521))
    
    now = datetime.now().strftime("today, %I:%M %p").lower()

    conn = get_db()
    c = conn.cursor()
    c.execute("""
    UPDATE rates SET wheat = ?, paddy = ?, maize = ?, cotton = ?, updated_at = ?
    WHERE centre_id = ?
    """, (wheat, paddy, maize, cotton, now, centre_id))

    c.execute("SELECT name_en FROM centres WHERE id = ?", (centre_id,))
    centre_row = c.fetchone()
    centre_name = centre_row["name_en"] if centre_row else "Centre"

    conn.commit()
    conn.close()

    sms_msg = f"KHARID SAATHI\n{centre_name} — rates updated.\nWheat: ₹{wheat:,} · Paddy: ₹{paddy:,} · Maize: ₹{maize:,} · Cotton: ₹{cotton:,}"
    log_sms("ALL_FARMERS", sms_msg, recipient_name="All Registered Farmers")

    return jsonify({"status": "success", "updated_at": now, "centre_name": centre_name})

@app.route("/api/officer/farmers")
def get_officer_farmers():
    conn = get_db()
    c = conn.cursor()
    c.execute("""
    SELECT t.token_no as n, t.farmer_name as name, t.mobile, t.qty as q, t.quintals, t.crop, t.status, t.gate_code, t.booking_date, c.name_en as centre
    FROM tokens t
    LEFT JOIN centres c ON t.centre_id = c.id
    ORDER BY t.token_no ASC
    """)
    farmers = [dict(row) for row in c.fetchall()]
    
    c.execute("SELECT COUNT(*), COALESCE(SUM(qty), 0), COALESCE(SUM(quintals), 0) FROM tokens WHERE status != 'cancelled'")
    b_stats = c.fetchone()
    conn.close()
    
    return jsonify({
        "status": "success", 
        "farmers": farmers,
        "total_persons_booked": b_stats[0] if b_stats else 0,
        "total_trolleys_booked": b_stats[1] if b_stats else 0,
        "total_quintals_booked": round(b_stats[2], 1) if b_stats else 0.0
    })

@app.route("/api/sms")
def get_sms():
    role = request.args.get("role", "farmer")
    mobile = request.args.get("mobile", "9876543210").strip()
    conn = get_db()
    c = conn.cursor()
    if role == "officer":
        c.execute("SELECT message as text, sent_at as tm, mobile, recipient_name FROM sms_logs ORDER BY id DESC LIMIT 100")
    else:
        c.execute("SELECT message as text, sent_at as tm, mobile, recipient_name FROM sms_logs WHERE mobile = ? OR mobile = 'ALL_FARMERS' ORDER BY id DESC LIMIT 20", (mobile,))
    sms_list = [dict(row) for row in c.fetchall()]
    conn.close()
    return jsonify({"status": "success", "messages": sms_list})

@app.route("/api/reset-demo", methods=["POST"])
def reset_demo():
    init_db(reset=True)
    return jsonify({"status": "success", "message": "Database reset to initial demo state successfully."})

# ═══════════════════════════════════════════════════════════════
#  VOICE-FIRST AI  — Mandi Pricing & Microclimate Advisory
# ═══════════════════════════════════════════════════════════════

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()

def query_mandi_prices(crop=None, mandi=None, state=None):
    """Search mandi_prices table. Returns list of dicts."""
    conn = get_db()
    c = conn.cursor()
    clauses, params = [], []
    if crop:
        clauses.append("LOWER(crop) LIKE ?")
        params.append(f"%{crop.lower()}%")
    if mandi:
        clauses.append("(LOWER(mandi_name) LIKE ? OR LOWER(district) LIKE ?)")
        params.extend([f"%{mandi.lower()}%", f"%{mandi.lower()}%"])
    if state:
        clauses.append("LOWER(state) LIKE ?")
        params.append(f"%{state.lower()}%")
    where = " AND ".join(clauses) if clauses else "1=1"
    sql = f"SELECT * FROM mandi_prices WHERE {where} ORDER BY price_date DESC LIMIT 20"
    c.execute(sql, params)
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows

def query_weather(location=None, district=None):
    """Search weather_advisory table. Returns list of dicts."""
    conn = get_db()
    c = conn.cursor()
    clauses, params = [], []
    if location:
        clauses.append("(LOWER(location) LIKE ? OR LOWER(district) LIKE ?)")
        params.extend([f"%{location.lower()}%"] * 2)
    if district:
        clauses.append("LOWER(district) LIKE ?")
        params.append(f"%{district.lower()}%")
    where = " AND ".join(clauses) if clauses else "1=1"
    sql = f"SELECT * FROM weather_advisory WHERE {where} ORDER BY forecast_date DESC LIMIT 10"
    c.execute(sql, params)
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows

def query_centre_rates():
    """Fetch all centre rates (existing table) for AI context."""
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        SELECT c.name_en, c.name_hi, r.wheat, r.paddy, r.maize, r.cotton, r.updated_at
        FROM centres c JOIN rates r ON c.id = r.centre_id ORDER BY c.id
    """)
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows

if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)