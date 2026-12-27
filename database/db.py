from pathlib import Path
import sqlite3

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "elderassist.db"


def get_db_connection():
    """Return a SQLite connection with dictionary-like row access and foreign keys enabled."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE,
    age INTEGER,
    gender TEXT CHECK (gender IS NULL OR gender IN ('Male', 'Female', 'Other')),
    phone TEXT,
    address TEXT,
    zone TEXT,
    latitude REAL,
    longitude REAL,
    annual_income REAL,
    is_bpl INTEGER NOT NULL DEFAULT 0,
    has_disability INTEGER NOT NULL DEFAULT 0,
    is_widow INTEGER NOT NULL DEFAULT 0,
    available_documents TEXT NOT NULL DEFAULT '[]',
    medical_preferences TEXT,
    emergency_contact_name TEXT,
    emergency_contact_phone TEXT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS welfare_schemes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL,
    description TEXT NOT NULL,
    monthly_benefit REAL NOT NULL DEFAULT 0,
    min_age INTEGER NOT NULL DEFAULT 60,
    max_income REAL,
    requires_bpl INTEGER NOT NULL DEFAULT 0,
    requires_disability INTEGER NOT NULL DEFAULT 0,
    requires_widow INTEGER NOT NULL DEFAULT 0,
    eligible_gender TEXT NOT NULL DEFAULT 'All' CHECK (eligible_gender IN ('All', 'Male', 'Female')),
    required_documents TEXT NOT NULL DEFAULT '[]',
    application_url TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS healthcare_facilities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    facility_type TEXT NOT NULL,
    specialty TEXT NOT NULL,
    address TEXT NOT NULL,
    zone TEXT,
    latitude REAL,
    longitude REAL,
    phone TEXT,
    opening_hours TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS disease_predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    selected_symptoms TEXT NOT NULL,
    predicted_disease TEXT NOT NULL,
    confidence REAL NOT NULL,
    recommended_specialty TEXT,
    model_used TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS appointment_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    facility_id INTEGER NOT NULL,
    prediction_id INTEGER,
    preferred_date TEXT NOT NULL,
    preferred_time TEXT,
    notes TEXT,
    status TEXT NOT NULL DEFAULT 'Pending' CHECK (status IN ('Pending', 'Confirmed', 'Completed', 'Cancelled')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (facility_id) REFERENCES healthcare_facilities (id) ON DELETE CASCADE,
    FOREIGN KEY (prediction_id) REFERENCES disease_predictions (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS service_providers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    service_type TEXT NOT NULL CHECK (service_type IN ('Plumbing', 'Electrical', 'Cleaning', 'Grocery')),
    zone TEXT NOT NULL,
    latitude REAL,
    longitude REAL,
    is_available INTEGER NOT NULL DEFAULT 1,
    active_jobs_count INTEGER NOT NULL DEFAULT 0,
    max_active_jobs INTEGER NOT NULL DEFAULT 3,
    avg_rating REAL NOT NULL DEFAULT 4.0,
    total_ratings INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS service_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    service_type TEXT NOT NULL CHECK (service_type IN ('Plumbing', 'Electrical', 'Cleaning', 'Grocery')),
    description TEXT,
    urgency_level TEXT NOT NULL DEFAULT 'Normal' CHECK (urgency_level IN ('Normal', 'High')),
    preferred_date TEXT NOT NULL,
    zone TEXT,
    latitude REAL,
    longitude REAL,
    assigned_provider_id INTEGER,
    assignment_score REAL,
    assignment_reason TEXT,
    assignment_mode TEXT NOT NULL DEFAULT 'Auto' CHECK (assignment_mode IN ('Auto', 'Manual')),
    declined_provider_ids TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'Pending'
        CHECK (status IN ('Pending', 'Assigned', 'In Progress', 'Completed', 'Cancelled', 'No Provider')),
    rating INTEGER CHECK (rating IS NULL OR (rating >= 1 AND rating <= 5)),
    feedback TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (assigned_provider_id) REFERENCES service_providers (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    reminder_type TEXT NOT NULL
        CHECK (reminder_type IN ('Pension Renewal', 'Medical Appointment', 'Service Visit', 'General')),
    title TEXT NOT NULL,
    description TEXT,
    due_date TEXT NOT NULL,
    due_time TEXT,
    related_table TEXT,
    related_id INTEGER,
    is_sent INTEGER NOT NULL DEFAULT 0,
    is_completed INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
"""


def init_db():
    """Create all database tables if they do not already exist."""
    conn = get_db_connection()
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    finally:
        conn.close()


def list_tables():
    """Return all user-created table names in the database."""
    conn = get_db_connection()
    try:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name;"
        ).fetchall()
        return [row["name"] for row in rows]
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    print(f"Database initialized at: {DB_PATH}")
    print("Tables created:", ", ".join(list_tables()))