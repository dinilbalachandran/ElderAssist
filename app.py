import json
import os
import sqlite3
from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import get_db_connection, init_db, list_tables
from modules.auth import admin_required, login_required
from modules.constants import (
    DOCUMENT_OPTIONS,
    ELIGIBLE_GENDER_OPTIONS,
    GENDER_OPTIONS,
    SCHEME_CATEGORIES,
    ZONE_COORDINATES,
)

from modules.pension_recommender import recommend_schemes

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY", "elderassist-dev-secret-key-change-me"
)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# Ensure SQLite tables exist when the app starts
init_db()


def _format_number(value):
    if value is None:
        return ""
    num = float(value)
    return str(int(num)) if num.is_integer() else str(num)


def _parse_documents(raw_value):
    if not raw_value:
        return []
    try:
        parsed = json.loads(raw_value)
        return parsed if isinstance(parsed, list) else []
    except (TypeError, ValueError):
        return []


@app.route("/")
def home():
    return render_template("home.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if "user_id" in session:
        return redirect(
            url_for("admin_dashboard")
            if session.get("role") == "admin"
            else url_for("dashboard")
        )

    form_data = {"full_name": "", "email": ""}

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        form_data = {"full_name": full_name, "email": email}

        if not full_name or not email or not password or not confirm_password:
            flash("All fields are required.", "danger")
            return render_template("register.html", form_data=form_data)

        if "@" not in email or "." not in email.split("@")[-1]:
            flash("Please enter a valid email address.", "danger")
            return render_template("register.html", form_data=form_data)

        if len(password) < 6:
            flash("Password must be at least 6 characters long.", "danger")
            return render_template("register.html", form_data=form_data)

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template("register.html", form_data=form_data)

        password_hash = generate_password_hash(password)
        conn = get_db_connection()
        try:
            cursor = conn.execute(
                """
                INSERT INTO users (full_name, email, password_hash, role)
                VALUES (?, ?, ?, 'user')
                """,
                (full_name, email, password_hash),
            )
            user_id = cursor.lastrowid
            conn.execute(
                "INSERT INTO profiles (user_id) VALUES (?)",
                (user_id,),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            conn.rollback()
            flash("An account with this email already exists. Please log in.", "warning")
            return render_template("register.html", form_data=form_data)
        finally:
            conn.close()

        flash("Registration successful! Please log in with your new account.", "success")
        return redirect(url_for("login"))

    return render_template("register.html", form_data=form_data)


@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(
            url_for("admin_dashboard")
            if session.get("role") == "admin"
            else url_for("dashboard")
        )

    email_value = ""

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        email_value = email

        if not email or not password:
            flash("Please enter both your email and password.", "danger")
            return render_template("login.html", email_value=email_value)

        conn = get_db_connection()
        try:
            user = conn.execute(
                "SELECT id, full_name, email, password_hash, role FROM users WHERE email = ?",
                (email,),
            ).fetchone()
        finally:
            conn.close()

        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Invalid email or password.", "danger")
            return render_template("login.html", email_value=email_value)

        session.clear()
        session["user_id"] = user["id"]
        session["full_name"] = user["full_name"]
        session["role"] = user["role"]

        flash(f"Welcome back, {user['full_name']}!", "success")
        if user["role"] == "admin":
            return redirect(url_for("admin_dashboard"))
        return redirect(url_for("dashboard"))

    return render_template("login.html", email_value=email_value)


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("home"))


@app.route("/dashboard")
@login_required
def dashboard():
    user_id = session["user_id"]
    conn = get_db_connection()
    try:
        profile_row = conn.execute(
            "SELECT age, annual_income, zone FROM profiles WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        reminders_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM reminders WHERE user_id = ? AND is_completed = 0",
            (user_id,),
        ).fetchone()["cnt"]
        appointments_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM appointment_requests WHERE user_id = ?",
            (user_id,),
        ).fetchone()["cnt"]
        services_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM service_requests WHERE user_id = ?",
            (user_id,),
        ).fetchone()["cnt"]
        upcoming_reminders = conn.execute(
            """
            SELECT reminder_type, title, description, due_date, due_time
            FROM reminders
            WHERE user_id = ? AND is_completed = 0
            ORDER BY due_date ASC, COALESCE(due_time, '') ASC
            LIMIT 5
            """,
            (user_id,),
        ).fetchall()
    finally:
        conn.close()

    stats = {
        "reminders": reminders_count,
        "appointments": appointments_count,
        "services": services_count,
    }
    profile_complete = (
        profile_row is not None
        and profile_row["age"] is not None
        and profile_row["annual_income"] is not None
        and bool(profile_row["zone"])
    )
    return render_template(
        "dashboard.html",
        stats=stats,
        profile_complete=profile_complete,
        upcoming_reminders=upcoming_reminders,
    )


@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user_id = session["user_id"]
    conn = get_db_connection()
    try:
        user = conn.execute(
            "SELECT id, full_name, email FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if user is None:
            session.clear()
            flash("Session expired. Please log in again.", "warning")
            return redirect(url_for("login"))

        if request.method == "POST":
            full_name = request.form.get("full_name", "").strip()
            age_raw = request.form.get("age", "").strip()
            gender_raw = request.form.get("gender", "").strip()
            phone = request.form.get("phone", "").strip()
            address = request.form.get("address", "").strip()
            zone_selected = request.form.get("zone", "").strip()
            custom_zone = request.form.get("custom_zone", "").strip()
            lat_raw = request.form.get("latitude", "").strip()
            lng_raw = request.form.get("longitude", "").strip()
            income_raw = request.form.get("annual_income", "").strip()
            is_bpl = 1 if request.form.get("is_bpl") else 0
            has_disability = 1 if request.form.get("has_disability") else 0
            is_widow = 1 if request.form.get("is_widow") else 0
            available_documents = [
                doc for doc in request.form.getlist("available_documents")
                if doc in DOCUMENT_OPTIONS
            ]
            medical_preferences = request.form.get("medical_preferences", "").strip()
            emergency_contact_name = request.form.get("emergency_contact_name", "").strip()
            emergency_contact_phone = request.form.get("emergency_contact_phone", "").strip()

            is_custom_zone = zone_selected == "__other__"
            zone_value = custom_zone if is_custom_zone else zone_selected

            form_data = {
                "full_name": full_name,
                "age": age_raw,
                "gender": gender_raw,
                "phone": phone,
                "address": address,
                "zone": "" if is_custom_zone else zone_selected,
                "custom_zone": custom_zone,
                "latitude": lat_raw,
                "longitude": lng_raw,
                "annual_income": income_raw,
                "is_bpl": bool(is_bpl),
                "has_disability": bool(has_disability),
                "is_widow": bool(is_widow),
                "available_documents": available_documents,
                "medical_preferences": medical_preferences,
                "emergency_contact_name": emergency_contact_name,
                "emergency_contact_phone": emergency_contact_phone,
            }

            error_msg = None
            age = None
            annual_income = None
            latitude = None
            longitude = None
            gender_value = gender_raw if gender_raw else None

            if not full_name:
                error_msg = "Full name is required."
            elif not age_raw:
                error_msg = "Age is required."
            else:
                try:
                    age = int(age_raw)
                    if age < 50 or age > 120:
                        error_msg = "Age must be between 50 and 120 (enter the senior citizen's age)."
                except ValueError:
                    error_msg = "Please enter a valid whole number for age."

            if error_msg is None and gender_value and gender_value not in GENDER_OPTIONS:
                error_msg = "Please select a valid gender option."

            if error_msg is None and not zone_value:
                error_msg = "Please select a residential zone or enter your locality name."

            if error_msg is None:
                if not income_raw:
                    error_msg = "Annual household income is required."
                else:
                    try:
                        annual_income = float(income_raw)
                        if annual_income < 0:
                            error_msg = "Annual household income cannot be negative."
                    except ValueError:
                        error_msg = "Please enter a valid number for annual income."

            if error_msg is None:
                if not lat_raw and not lng_raw and zone_value in ZONE_COORDINATES:
                    latitude, longitude = ZONE_COORDINATES[zone_value]
                elif bool(lat_raw) != bool(lng_raw):
                    error_msg = "Enter both latitude and longitude, or leave both blank."
                elif lat_raw and lng_raw:
                    try:
                        latitude = float(lat_raw)
                        longitude = float(lng_raw)
                        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                            error_msg = "Latitude must be between -90 and 90, and longitude between -180 and 180."
                    except ValueError:
                        error_msg = "Latitude and longitude must be valid numbers."

            if error_msg:
                flash(error_msg, "danger")
                return render_template(
                    "profile.html",
                    form_data=form_data,
                    user_email=user["email"],
                    gender_options=GENDER_OPTIONS,
                    zone_coordinates=ZONE_COORDINATES,
                    document_options=DOCUMENT_OPTIONS,
                    is_custom_zone=is_custom_zone,
                )

            conn.execute(
                "UPDATE users SET full_name = ? WHERE id = ?",
                (full_name, user_id),
            )
            docs_json = json.dumps(available_documents)
            existing = conn.execute(
                "SELECT id FROM profiles WHERE user_id = ?",
                (user_id,),
            ).fetchone()

            if existing:
                conn.execute(
                    """
                    UPDATE profiles
                    SET age = ?, gender = ?, phone = ?, address = ?, zone = ?,
                        latitude = ?, longitude = ?, annual_income = ?,
                        is_bpl = ?, has_disability = ?, is_widow = ?,
                        available_documents = ?, medical_preferences = ?,
                        emergency_contact_name = ?, emergency_contact_phone = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE user_id = ?
                    """,
                    (
                        age,
                        gender_value,
                        phone or None,
                        address or None,
                        zone_value,
                        latitude,
                        longitude,
                        annual_income,
                        is_bpl,
                        has_disability,
                        is_widow,
                        docs_json,
                        medical_preferences or None,
                        emergency_contact_name or None,
                        emergency_contact_phone or None,
                        user_id,
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO profiles (
                        user_id, age, gender, phone, address, zone,
                        latitude, longitude, annual_income,
                        is_bpl, has_disability, is_widow,
                        available_documents, medical_preferences,
                        emergency_contact_name, emergency_contact_phone
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user_id,
                        age,
                        gender_value,
                        phone or None,
                        address or None,
                        zone_value,
                        latitude,
                        longitude,
                        annual_income,
                        is_bpl,
                        has_disability,
                        is_widow,
                        docs_json,
                        medical_preferences or None,
                        emergency_contact_name or None,
                        emergency_contact_phone or None,
                    ),
                )

            conn.commit()
            session["full_name"] = full_name
            flash("Your profile has been saved successfully!", "success")
            return redirect(url_for("profile"))

        # GET request: populate form from saved database record
        profile_row = conn.execute(
            "SELECT * FROM profiles WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    finally:
        conn.close()

    saved_zone = profile_row["zone"] if (profile_row and profile_row["zone"]) else ""
    is_custom_zone = bool(saved_zone) and saved_zone not in ZONE_COORDINATES

    form_data = {
        "full_name": user["full_name"],
        "age": profile_row["age"] if (profile_row and profile_row["age"] is not None) else "",
        "gender": profile_row["gender"] if (profile_row and profile_row["gender"]) else "",
        "phone": profile_row["phone"] if (profile_row and profile_row["phone"]) else "",
        "address": profile_row["address"] if (profile_row and profile_row["address"]) else "",
        "zone": "" if is_custom_zone else saved_zone,
        "custom_zone": saved_zone if is_custom_zone else "",
        "latitude": profile_row["latitude"] if (profile_row and profile_row["latitude"] is not None) else "",
        "longitude": profile_row["longitude"] if (profile_row and profile_row["longitude"] is not None) else "",
        "annual_income": _format_number(profile_row["annual_income"]) if profile_row else "",
        "is_bpl": bool(profile_row["is_bpl"]) if profile_row else False,
        "has_disability": bool(profile_row["has_disability"]) if profile_row else False,
        "is_widow": bool(profile_row["is_widow"]) if profile_row else False,
        "available_documents": _parse_documents(profile_row["available_documents"]) if profile_row else [],
        "medical_preferences": profile_row["medical_preferences"] if (profile_row and profile_row["medical_preferences"]) else "",
        "emergency_contact_name": profile_row["emergency_contact_name"] if (profile_row and profile_row["emergency_contact_name"]) else "",
        "emergency_contact_phone": profile_row["emergency_contact_phone"] if (profile_row and profile_row["emergency_contact_phone"]) else "",
    }

    return render_template(
        "profile.html",
        form_data=form_data,
        user_email=user["email"],
        gender_options=GENDER_OPTIONS,
        zone_coordinates=ZONE_COORDINATES,
        document_options=DOCUMENT_OPTIONS,
        is_custom_zone=is_custom_zone,
    )

@app.route("/schemes")
@login_required
def schemes():
    user_id = session["user_id"]
    conn = get_db_connection()
    try:
        profile_row = conn.execute(
            "SELECT * FROM profiles WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        profile_ready = (
            profile_row is not None
            and profile_row["age"] is not None
            and profile_row["annual_income"] is not None
            and bool(profile_row["zone"])
        )

        if not profile_ready:
            return render_template(
                "schemes.html", profile_ready=False, recs=None
            )

        scheme_rows = conn.execute(
            "SELECT * FROM welfare_schemes WHERE is_active = 1"
        ).fetchall()
    finally:
        conn.close()

    recs = recommend_schemes(
        dict(profile_row), [dict(row) for row in scheme_rows]
    )
    return render_template("schemes.html", profile_ready=True, recs=recs)

@app.route("/admin")
@admin_required
def admin_dashboard():
    conn = get_db_connection()
    try:
        stats = {
            "users": conn.execute(
                "SELECT COUNT(*) AS cnt FROM users WHERE role = 'user'"
            ).fetchone()["cnt"],
            "schemes": conn.execute(
                "SELECT COUNT(*) AS cnt FROM welfare_schemes WHERE is_active = 1"
            ).fetchone()["cnt"],
            "facilities": conn.execute(
                "SELECT COUNT(*) AS cnt FROM healthcare_facilities"
            ).fetchone()["cnt"],
            "providers": conn.execute(
                "SELECT COUNT(*) AS cnt FROM service_providers"
            ).fetchone()["cnt"],
            "pending_services": conn.execute(
                "SELECT COUNT(*) AS cnt FROM service_requests WHERE status = 'Pending'"
            ).fetchone()["cnt"],
            "pending_appointments": conn.execute(
                "SELECT COUNT(*) AS cnt FROM appointment_requests WHERE status = 'Pending'"
            ).fetchone()["cnt"],
        }
    finally:
        conn.close()

    return render_template("admin_dashboard.html", stats=stats)

def _parse_scheme_form(form):
    """Validate and normalize admin welfare scheme form data."""
    name = form.get("name", "").strip()
    category = form.get("category", "").strip()
    description = form.get("description", "").strip()
    benefit_raw = form.get("monthly_benefit", "").strip()
    application_url = form.get("application_url", "").strip()
    min_age_raw = form.get("min_age", "").strip()
    max_income_raw = form.get("max_income", "").strip()
    eligible_gender = form.get("eligible_gender", "All").strip()
    requires_bpl = 1 if form.get("requires_bpl") else 0
    requires_disability = 1 if form.get("requires_disability") else 0
    requires_widow = 1 if form.get("requires_widow") else 0
    is_active = 1 if form.get("is_active") else 0
    required_documents = [
        doc for doc in form.getlist("required_documents")
        if doc in DOCUMENT_OPTIONS
    ]

    form_data = {
        "name": name,
        "category": category,
        "description": description,
        "monthly_benefit": benefit_raw,
        "application_url": application_url,
        "min_age": min_age_raw,
        "max_income": max_income_raw,
        "eligible_gender": eligible_gender,
        "requires_bpl": bool(requires_bpl),
        "requires_disability": bool(requires_disability),
        "requires_widow": bool(requires_widow),
        "required_documents": required_documents,
        "is_active": bool(is_active),
    }

    error_msg = None
    monthly_benefit = 0.0
    min_age = 60
    max_income = None

    if not name:
        error_msg = "Scheme name is required."
    elif category not in SCHEME_CATEGORIES:
        error_msg = "Please select a valid scheme category."
    elif not description:
        error_msg = "Scheme description is required."
    elif eligible_gender not in ELIGIBLE_GENDER_OPTIONS:
        error_msg = "Please select a valid eligible gender option."

    if error_msg is None:
        try:
            monthly_benefit = float(benefit_raw)
            if monthly_benefit < 0:
                error_msg = "Monthly benefit cannot be negative."
        except ValueError:
            error_msg = "Please enter a valid number for monthly benefit."

    if error_msg is None:
        try:
            min_age = int(min_age_raw)
            if min_age < 40 or min_age > 120:
                error_msg = "Minimum age must be between 40 and 120."
        except ValueError:
            error_msg = "Please enter a valid whole number for minimum age."

    if error_msg is None and max_income_raw:
        try:
            max_income = float(max_income_raw)
            if max_income < 0:
                error_msg = "Maximum annual income cannot be negative."
        except ValueError:
            error_msg = "Please enter a valid number for maximum annual income."

    if error_msg is None and application_url and not (
        application_url.startswith("http://") or application_url.startswith("https://")
    ):
        error_msg = "Application URL must start with http:// or https://."

    cleaned = {
        "name": name,
        "category": category,
        "description": description,
        "monthly_benefit": monthly_benefit,
        "min_age": min_age,
        "max_income": max_income,
        "requires_bpl": requires_bpl,
        "requires_disability": requires_disability,
        "requires_widow": requires_widow,
        "eligible_gender": eligible_gender,
        "required_documents": json.dumps(required_documents),
        "application_url": application_url or None,
        "is_active": is_active,
    }
    return cleaned, form_data, error_msg


@app.route("/admin/schemes")
@admin_required
def admin_schemes():
    conn = get_db_connection()
    try:
        rows = conn.execute(
            """
            SELECT * FROM welfare_schemes
            ORDER BY is_active DESC, monthly_benefit DESC, name ASC
            """
        ).fetchall()
    finally:
        conn.close()

    schemes = []
    active_count = 0
    for row in rows:
        item = dict(row)
        item["docs_list"] = _parse_documents(item["required_documents"])
        if item["is_active"]:
            active_count += 1
        schemes.append(item)

    return render_template(
        "admin_schemes.html", schemes=schemes, active_count=active_count
    )


@app.route("/admin/schemes/new", methods=["GET", "POST"])
@admin_required
def admin_scheme_new():
    if request.method == "POST":
        cleaned, form_data, error_msg = _parse_scheme_form(request.form)
        if error_msg:
            flash(error_msg, "danger")
            return render_template(
                "admin_scheme_form.html",
                is_edit=False,
                scheme_id=None,
                form_data=form_data,
                scheme_categories=SCHEME_CATEGORIES,
                eligible_gender_options=ELIGIBLE_GENDER_OPTIONS,
                document_options=DOCUMENT_OPTIONS,
            )

        conn = get_db_connection()
        try:
            conn.execute(
                """
                INSERT INTO welfare_schemes (
                    name, category, description, monthly_benefit, min_age, max_income,
                    requires_bpl, requires_disability, requires_widow, eligible_gender,
                    required_documents, application_url, is_active
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cleaned["name"],
                    cleaned["category"],
                    cleaned["description"],
                    cleaned["monthly_benefit"],
                    cleaned["min_age"],
                    cleaned["max_income"],
                    cleaned["requires_bpl"],
                    cleaned["requires_disability"],
                    cleaned["requires_widow"],
                    cleaned["eligible_gender"],
                    cleaned["required_documents"],
                    cleaned["application_url"],
                    cleaned["is_active"],
                ),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            conn.rollback()
            flash("A welfare scheme with this name already exists.", "warning")
            return render_template(
                "admin_scheme_form.html",
                is_edit=False,
                scheme_id=None,
                form_data=form_data,
                scheme_categories=SCHEME_CATEGORIES,
                eligible_gender_options=ELIGIBLE_GENDER_OPTIONS,
                document_options=DOCUMENT_OPTIONS,
            )
        finally:
            conn.close()

        flash(f"Added scheme '{cleaned['name']}' successfully.", "success")
        return redirect(url_for("admin_schemes"))

    form_data = {
        "name": "",
        "category": "",
        "description": "",
        "monthly_benefit": "",
        "application_url": "",
        "min_age": "60",
        "max_income": "",
        "eligible_gender": "All",
        "requires_bpl": False,
        "requires_disability": False,
        "requires_widow": False,
        "required_documents": [],
        "is_active": True,
    }
    return render_template(
        "admin_scheme_form.html",
        is_edit=False,
        scheme_id=None,
        form_data=form_data,
        scheme_categories=SCHEME_CATEGORIES,
        eligible_gender_options=ELIGIBLE_GENDER_OPTIONS,
        document_options=DOCUMENT_OPTIONS,
    )


@app.route("/admin/schemes/<int:scheme_id>/edit", methods=["GET", "POST"])
@admin_required
def admin_scheme_edit(scheme_id):
    conn = get_db_connection()
    try:
        existing = conn.execute(
            "SELECT * FROM welfare_schemes WHERE id = ?",
            (scheme_id,),
        ).fetchone()
        if existing is None:
            flash("Welfare scheme not found.", "warning")
            return redirect(url_for("admin_schemes"))

        if request.method == "POST":
            cleaned, form_data, error_msg = _parse_scheme_form(request.form)
            if error_msg:
                flash(error_msg, "danger")
                return render_template(
                    "admin_scheme_form.html",
                    is_edit=True,
                    scheme_id=scheme_id,
                    form_data=form_data,
                    scheme_categories=SCHEME_CATEGORIES,
                    eligible_gender_options=ELIGIBLE_GENDER_OPTIONS,
                    document_options=DOCUMENT_OPTIONS,
                )

            try:
                conn.execute(
                    """
                    UPDATE welfare_schemes
                    SET name = ?, category = ?, description = ?, monthly_benefit = ?,
                        min_age = ?, max_income = ?, requires_bpl = ?,
                        requires_disability = ?, requires_widow = ?, eligible_gender = ?,
                        required_documents = ?, application_url = ?, is_active = ?
                    WHERE id = ?
                    """,
                    (
                        cleaned["name"],
                        cleaned["category"],
                        cleaned["description"],
                        cleaned["monthly_benefit"],
                        cleaned["min_age"],
                        cleaned["max_income"],
                        cleaned["requires_bpl"],
                        cleaned["requires_disability"],
                        cleaned["requires_widow"],
                        cleaned["eligible_gender"],
                        cleaned["required_documents"],
                        cleaned["application_url"],
                        cleaned["is_active"],
                        scheme_id,
                    ),
                )
                conn.commit()
            except sqlite3.IntegrityError:
                conn.rollback()
                flash("Another welfare scheme already uses this name.", "warning")
                return render_template(
                    "admin_scheme_form.html",
                    is_edit=True,
                    scheme_id=scheme_id,
                    form_data=form_data,
                    scheme_categories=SCHEME_CATEGORIES,
                    eligible_gender_options=ELIGIBLE_GENDER_OPTIONS,
                    document_options=DOCUMENT_OPTIONS,
                )

            flash(f"Updated scheme '{cleaned['name']}' successfully.", "success")
            return redirect(url_for("admin_schemes"))
    finally:
        conn.close()

    form_data = {
        "name": existing["name"],
        "category": existing["category"],
        "description": existing["description"],
        "monthly_benefit": _format_number(existing["monthly_benefit"]),
        "application_url": existing["application_url"] or "",
        "min_age": existing["min_age"],
        "max_income": _format_number(existing["max_income"]),
        "eligible_gender": existing["eligible_gender"],
        "requires_bpl": bool(existing["requires_bpl"]),
        "requires_disability": bool(existing["requires_disability"]),
        "requires_widow": bool(existing["requires_widow"]),
        "required_documents": _parse_documents(existing["required_documents"]),
        "is_active": bool(existing["is_active"]),
    }
    return render_template(
        "admin_scheme_form.html",
        is_edit=True,
        scheme_id=scheme_id,
        form_data=form_data,
        scheme_categories=SCHEME_CATEGORIES,
        eligible_gender_options=ELIGIBLE_GENDER_OPTIONS,
        document_options=DOCUMENT_OPTIONS,
    )


@app.route("/admin/schemes/<int:scheme_id>/toggle", methods=["POST"])
@admin_required
def admin_scheme_toggle(scheme_id):
    conn = get_db_connection()
    try:
        row = conn.execute(
            "SELECT name, is_active FROM welfare_schemes WHERE id = ?",
            (scheme_id,),
        ).fetchone()
        if row is None:
            flash("Welfare scheme not found.", "warning")
            return redirect(url_for("admin_schemes"))

        new_status = 0 if row["is_active"] else 1
        conn.execute(
            "UPDATE welfare_schemes SET is_active = ? WHERE id = ?",
            (new_status, scheme_id),
        )
        conn.commit()
    finally:
        conn.close()

    label = "activated" if new_status else "deactivated"
    flash(f"Scheme '{row['name']}' {label}.", "info")
    return redirect(url_for("admin_schemes"))


@app.route("/admin/schemes/<int:scheme_id>/delete", methods=["POST"])
@admin_required
def admin_scheme_delete(scheme_id):
    conn = get_db_connection()
    try:
        row = conn.execute(
            "SELECT name FROM welfare_schemes WHERE id = ?",
            (scheme_id,),
        ).fetchone()
        if row is None:
            flash("Welfare scheme not found.", "warning")
            return redirect(url_for("admin_schemes"))

        conn.execute("DELETE FROM welfare_schemes WHERE id = ?", (scheme_id,))
        conn.commit()
    finally:
        conn.close()

    flash(f"Deleted scheme '{row['name']}'.", "info")
    return redirect(url_for("admin_schemes"))

@app.route("/health")
def health():
    return jsonify(
        {
            "status": "ok",
            "app": "ElderAssist",
            "tables": list_tables(),
        }
    )


if __name__ == "__main__":
    app.run(debug=True)