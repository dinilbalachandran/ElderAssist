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

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY", "elderassist-dev-secret-key-change-me"
)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# Ensure SQLite tables exist when the app starts
init_db()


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
        profile = conn.execute(
            "SELECT age FROM profiles WHERE user_id = ?", (user_id,)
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
    finally:
        conn.close()

    stats = {
        "reminders": reminders_count,
        "appointments": appointments_count,
        "services": services_count,
    }
    profile_complete = profile is not None and profile["age"] is not None
    return render_template(
        "dashboard.html", stats=stats, profile_complete=profile_complete
    )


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