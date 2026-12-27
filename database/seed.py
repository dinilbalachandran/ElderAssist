import datetime
import json
from werkzeug.security import generate_password_hash
from database.db import get_db_connection, init_db


def seed_users_and_profiles(conn):
    """Create default admin and demo senior accounts idempotently."""
    admin_email = "admin@elderassist.local"
    senior_email = "senior@elderassist.local"

    conn.execute(
        """
        INSERT OR IGNORE INTO users (full_name, email, password_hash, role)
        VALUES (?, ?, ?, ?)
        """,
        ("ElderAssist Admin", admin_email, generate_password_hash("Admin@123"), "admin"),
    )

    conn.execute(
        """
        INSERT OR IGNORE INTO users (full_name, email, password_hash, role)
        VALUES (?, ?, ?, ?)
        """,
        ("Meera Nair", senior_email, generate_password_hash("Senior@123"), "user"),
    )

    senior_row = conn.execute(
        "SELECT id FROM users WHERE email = ?", (senior_email,)
    ).fetchone()

    if senior_row:
        conn.execute(
            """
            INSERT OR IGNORE INTO profiles (
                user_id, age, gender, phone, address, zone, latitude, longitude,
                annual_income, is_bpl, has_disability, is_widow,
                available_documents, medical_preferences,
                emergency_contact_name, emergency_contact_phone
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                senior_row["id"],
                68,
                "Female",
                "9847001122",
                "Near Temple Road, Pampady",
                "Pampady",
                9.5665,
                76.6416,
                85000,
                1,
                0,
                1,
                json.dumps([
                    "Aadhaar Card",
                    "Age Proof",
                    "Income Certificate",
                    "Bank Passbook",
                ]),
                "Prefer morning clinic visits; mild hypertension",
                "Arun Nair (Son)",
                "9847003344",
            ),
        )
        return senior_row["id"]
    return None


def seed_welfare_schemes(conn):
    """Insert sample pension and welfare schemes covering full, near, and non-matches."""
    schemes = [
        (
            "Senior Citizen Old Age Pension (Sample)",
            "Old Age Pension",
            "Monthly financial assistance for senior citizens aged 60 and above from low-income households.",
            1600,
            60,
            100000,
            0,
            0,
            0,
            "All",
            json.dumps(["Aadhaar Card", "Age Proof", "Income Certificate", "Bank Passbook"]),
            "https://socialjustice.gov.in",
        ),
        (
            "Senior Health Support Allowance (Sample)",
            "Healthcare Aid",
            "Basic annual/monthly medical support subsidy for older adults meeting age and income limits.",
            1200,
            60,
            150000,
            0,
            0,
            0,
            "All",
            json.dumps(["Aadhaar Card", "Age Proof", "Bank Passbook"]),
            "https://socialjustice.gov.in",
        ),
        (
            "Widow Financial Assistance Pension (Sample)",
            "Widow Pension",
            "Dedicated monthly pension supporting widowed women with limited annual household income.",
            1800,
            50,
            120000,
            0,
            0,
            1,
            "Female",
            json.dumps(["Aadhaar Card", "Income Certificate", "Bank Passbook", "Widow Certificate"]),
            "https://socialjustice.gov.in",
        ),
        (
            "BPL Elderly Supplemental Grant (Sample)",
            "BPL Welfare",
            "Additional monthly grant for senior citizens belonging to Below Poverty Line (BPL) families.",
            2000,
            60,
            100000,
            1,
            0,
            0,
            "All",
            json.dumps(["Aadhaar Card", "Ration Card (BPL)", "Income Certificate", "Bank Passbook"]),
            "https://socialjustice.gov.in",
        ),
        (
            "Senior Disability Assistance Scheme (Sample)",
            "Disability Pension",
            "Monthly support allowance for senior citizens living with certified physical or sensory disabilities.",
            2200,
            60,
            150000,
            0,
            1,
            0,
            "All",
            json.dumps(["Aadhaar Card", "Disability Certificate", "Bank Passbook"]),
            "https://socialjustice.gov.in",
        ),
        (
            "Advanced Senior Living Support (70+) (Sample)",
            "Old Age Pension",
            "Enhanced pension tier intended for residents aged 70 and above to assist with daily living expenses.",
            2500,
            70,
            120000,
            0,
            0,
            0,
            "All",
            json.dumps(["Aadhaar Card", "Age Proof", "Income Certificate", "Bank Passbook"]),
            "https://socialjustice.gov.in",
        ),
    ]

    conn.executemany(
        """
        INSERT OR IGNORE INTO welfare_schemes (
            name, category, description, monthly_benefit, min_age, max_income,
            requires_bpl, requires_disability, requires_widow, eligible_gender,
            required_documents, application_url
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        schemes,
    )


def seed_healthcare_facilities(conn):
    """Insert sample local healthcare facilities without duplicating existing rows."""
    facilities = [
        (
            "Pampady Community Health Centre (Sample)",
            "Government Clinic",
            "General Medicine",
            "Main Road, Pampady, Kottayam",
            "Pampady",
            9.5678,
            76.6431,
            "0481-2501001",
            "8:00 AM - 2:00 PM",
        ),
        (
            "Kottayam Heart & Care Clinic (Sample)",
            "Specialty Clinic",
            "Cardiology",
            "Kanjikuzhy Junction, Kottayam",
            "Kanjikuzhy",
            9.5892,
            76.5484,
            "0481-2572002",
            "9:00 AM - 6:00 PM",
        ),
        (
            "Gandhinagar Medical Centre (Sample)",
            "Multi-Specialty Hospital",
            "Internal Medicine",
            "Gandhinagar, Kottayam",
            "Gandhinagar",
            9.6134,
            76.5250,
            "0481-2593003",
            "24 Hours",
        ),
        (
            "Ettumanoor Ortho & Joint Care (Sample)",
            "Specialty Clinic",
            "Orthopedics",
            "MC Road, Ettumanoor, Kottayam",
            "Ettumanoor",
            9.6708,
            76.5600,
            "0481-2534004",
            "9:30 AM - 5:30 PM",
        ),
        (
            "Manarcad Skin & Senior Clinic (Sample)",
            "Clinic",
            "Dermatology",
            "Church Road, Manarcad, Kottayam",
            "Manarcad",
            9.5836,
            76.5828,
            "0481-2375005",
            "9:00 AM - 4:00 PM",
        ),
    ]

    for facility in facilities:
        exists = conn.execute(
            "SELECT id FROM healthcare_facilities WHERE name = ?", (facility[0],)
        ).fetchone()
        if not exists:
            conn.execute(
                """
                INSERT INTO healthcare_facilities (
                    name, facility_type, specialty, address, zone,
                    latitude, longitude, phone, opening_hours
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                facility,
            )


def seed_service_providers(conn):
    """Insert 2 providers per service type with varied distance, workload, and ratings."""
    providers = [
        ("Rajan Thomas", "9447110001", "Plumbing", "Pampady", 9.5690, 76.6400, 1, 1, 3, 4.7, 24),
        ("Suresh Babu", "9447110002", "Plumbing", "Kanjikuzhy", 9.5895, 76.5480, 1, 0, 3, 4.4, 15),
        ("Manoj Kumar", "9447110003", "Electrical", "Manarcad", 9.5840, 76.5830, 1, 0, 3, 4.8, 31),
        ("Biju Joseph", "9447110004", "Electrical", "Pampady", 9.5645, 76.6455, 1, 2, 3, 4.2, 12),
        ("Latha Devi", "9447110005", "Cleaning", "Pampady", 9.5680, 76.6385, 1, 0, 3, 4.9, 40),
        ("Bindu P", "9447110006", "Cleaning", "Ettumanoor", 9.6700, 76.5610, 1, 1, 3, 4.5, 18),
        ("Vishnu Prasad", "9447110007", "Grocery", "Pampady", 9.5660, 76.6425, 1, 1, 3, 4.6, 22),
        ("Deepak Menon", "9447110008", "Grocery", "Kottayam Town", 9.5916, 76.5222, 1, 0, 3, 4.3, 11),
    ]

    for provider in providers:
        exists = conn.execute(
            "SELECT id FROM service_providers WHERE name = ? AND service_type = ?",
            (provider[0], provider[2]),
        ).fetchone()
        if not exists:
            conn.execute(
                """
                INSERT INTO service_providers (
                    name, phone, service_type, zone, latitude, longitude,
                    is_available, active_jobs_count, max_active_jobs,
                    avg_rating, total_ratings
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                provider,
            )


def seed_sample_reminders(conn, senior_user_id):
    """Add starter reminders for the demo senior account only if none exist yet."""
    if not senior_user_id:
        return

    count = conn.execute(
        "SELECT COUNT(*) AS cnt FROM reminders WHERE user_id = ?", (senior_user_id,)
    ).fetchone()["cnt"]
    if count > 0:
        return

    today = datetime.date.today()
    reminders = [
        (
            senior_user_id,
            "Pension Renewal",
            "Annual Life Certificate Verification",
            "Submit life certificate / Aadhaar verification for active pension continuation.",
            (today + datetime.timedelta(days=10)).isoformat(),
            "10:00",
            "welfare_schemes",
            None,
        ),
        (
            senior_user_id,
            "Medical Appointment",
            "Routine Blood Pressure Checkup",
            "Follow-up visit at Pampady Community Health Centre.",
            (today + datetime.timedelta(days=3)).isoformat(),
            "09:30",
            "healthcare_facilities",
            None,
        ),
    ]

    conn.executemany(
        """
        INSERT INTO reminders (
            user_id, reminder_type, title, description, due_date, due_time,
            related_table, related_id
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        reminders,
    )


def seed_all():
    init_db()
    conn = get_db_connection()
    try:
        senior_user_id = seed_users_and_profiles(conn)
        seed_welfare_schemes(conn)
        seed_healthcare_facilities(conn)
        seed_service_providers(conn)
        seed_sample_reminders(conn, senior_user_id)
        conn.commit()

        tables = [
            "users",
            "profiles",
            "welfare_schemes",
            "healthcare_facilities",
            "service_providers",
            "reminders",
        ]
        print("Seed completed successfully:")
        for table in tables:
            count = conn.execute(f"SELECT COUNT(*) AS cnt FROM {table}").fetchone()["cnt"]
            print(f"  - {table}: {count} row(s)")
    finally:
        conn.close()


if __name__ == "__main__":
    seed_all()