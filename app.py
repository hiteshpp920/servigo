import os
import re

from cryptography.fernet import Fernet, InvalidToken
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, session
from werkzeug.security import generate_password_hash, check_password_hash
import mysql.connector

# Load secrets from the .env file (never commit that file to git)
load_dotenv()

app = Flask(__name__)

secret_key = os.environ.get("SECRET_KEY")
if not secret_key:
    raise RuntimeError("SECRET_KEY is missing. Create a .env file in the project folder and set SECRET_KEY=...")
app.secret_key = secret_key

# ---- Database connection settings ----
db_config = {
    "host": os.environ.get("DB_HOST", "localhost"),
    "user": os.environ.get("DB_USER", "root"),
    "password": os.environ.get("DB_PASSWORD"),
    "database": os.environ.get("DB_NAME", "servigo_db"),
    "port": int(os.environ.get("DB_PORT", "3306")),
}

# Cloud databases (such as TiDB Cloud) require an encrypted connection.
# Set DB_SSL_CA to the path of the CA certificate file to turn it on.
if os.environ.get("DB_SSL_CA"):
    db_config["ssl_ca"] = os.environ["DB_SSL_CA"]
    db_config["ssl_verify_cert"] = True
    db_config["ssl_verify_identity"] = True

if not db_config["password"]:
    raise RuntimeError("DB_PASSWORD is missing. Add DB_PASSWORD=... to your .env file.")

# ---- Government ID (Aadhaar/PAN) encryption ----
id_key = os.environ.get("ID_ENCRYPTION_KEY")
if not id_key:
    raise RuntimeError("ID_ENCRYPTION_KEY is missing. Add ID_ENCRYPTION_KEY=... to your .env file.")
fernet = Fernet(id_key.encode())


def clean_id(raw):
    """Strip spaces and hyphens, and cap the length at 20 characters."""
    return "".join((raw or "").split()).replace("-", "")[:20]


def validate_registration(form):
    """Return an error message if the registration form is invalid, otherwise None."""
    phone = "".join((form.get("phone") or "").split())
    if not re.fullmatch(r"[6-9]\d{9}", phone):
        return "Enter a valid 10-digit mobile number."
    if len(form.get("password") or "") < 4:
        return "Password must be at least 4 characters long."
    if form.get("role") == "provider":
        idproof = clean_id(form.get("idproof")).upper()
        if idproof and not (re.fullmatch(r"\d{12}", idproof) or re.fullmatch(r"[A-Z]{5}\d{4}[A-Z]", idproof)):
            return "Enter a valid 12-digit Aadhaar number or a PAN like ABCDE1234F."
    return None


def parse_price(raw):
    """Return a non-negative price as a number, or None if the input is empty or invalid."""
    try:
        value = float((raw or "").strip())
    except ValueError:
        return None
    if value < 0 or value > 10000000:
        return None
    return value


def encrypt_id(plain):
    return fernet.encrypt(plain.encode()).decode()


def decrypt_id(value):
    """Decrypt a stored token. Legacy plain-text values are returned unchanged."""
    if not value:
        return value
    try:
        return fernet.decrypt(value.encode()).decode()
    except InvalidToken:
        return value

GENERIC_ERROR = "Something went wrong on our side. Please try again in a moment."


def get_db_connection():
    return mysql.connector.connect(**db_config)


# ---- Trades / categories: defined once, available in every template as "trades" ----
HOME_TRADES = ["Electrician", "Plumber", "Home cleaning", "Carpenter", "Painter", "AC repair"]
ONLINE_TRADES = ["Web developer", "App developer", "Graphic designer"]
TRADES = HOME_TRADES + ONLINE_TRADES   # "Other" is added separately in the forms


@app.context_processor
def inject_trades():
    return {"trades": TRADES, "home_trades": HOME_TRADES}


def resolve_trade(form):
    """Read the trade from the form. If "Other" is chosen, use the category the provider typed."""
    trade = (form.get("trade") or "").strip()
    if trade == "Other":
        trade = (form.get("trade_other") or "").strip()[:100] or "Other"
    return trade


@app.route("/")
def home():
    if session.get("role") == "provider":
        return redirect(url_for("dashboard"))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        # Real number of providers per category
        cursor.execute("SELECT trade, COUNT(*) AS n FROM providers WHERE is_blocked = 0 GROUP BY trade")
        counts = {r["trade"]: r["n"] for r in cursor.fetchall()}

        # Top providers: verified first, then best rated, then newest
        cursor.execute(
            """SELECT p.id, p.trade, p.starting_rate, p.rating, p.total_jobs, p.is_verified,
                      u.first_name, u.last_name, u.area
               FROM providers p
               JOIN users u ON p.user_id = u.id
               WHERE p.is_blocked = 0
               ORDER BY p.is_verified DESC, p.rating DESC, p.id DESC
               LIMIT 3"""
        )
        featured = cursor.fetchall()

        cursor.execute("SELECT COUNT(*) AS n FROM bookings")
        total_bookings = cursor.fetchone()["n"]
    except mysql.connector.Error:
        app.logger.exception("Home page query failed")
        counts, featured, total_bookings = {}, [], 0
    finally:
        cursor.close()
        conn.close()

    return render_template("index.html", counts=counts, featured=featured, total_bookings=total_bookings)


@app.route("/services")
def services():
    if session.get("role") == "provider":
        return redirect(url_for("dashboard"))
    trade_filter = request.args.get("service")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if trade_filter:
        cursor.execute(
            """SELECT p.id, p.trade, p.starting_rate, p.rating, p.total_jobs, p.is_verified,
                      u.first_name, u.last_name, u.area
               FROM providers p
               JOIN users u ON p.user_id = u.id
               WHERE p.trade = %s AND p.is_blocked = 0""",
            (trade_filter,)
        )
    else:
        cursor.execute(
            """SELECT p.id, p.trade, p.starting_rate, p.rating, p.total_jobs, p.is_verified,
                      u.first_name, u.last_name, u.area
               FROM providers p
               JOIN users u ON p.user_id = u.id
               WHERE p.is_blocked = 0"""
        )

    providers = cursor.fetchall()

    # Also collect custom categories (typed via "Other") so they get filter chips too
    cursor.execute("SELECT DISTINCT trade FROM providers WHERE is_blocked = 0 AND trade IS NOT NULL AND trade <> ''")
    custom_trades = sorted(r["trade"] for r in cursor.fetchall() if r["trade"] not in TRADES)

    cursor.close()
    conn.close()

    return render_template("services.html", providers=providers, trade_filter=trade_filter, custom_trades=custom_trades)


@app.route("/provider")
def provider():
    if session.get("role") == "provider":
        return redirect(url_for("dashboard"))
    provider_id = request.args.get("id")
    if not provider_id:
        return redirect(url_for("services"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(
        """SELECT p.*, u.first_name, u.last_name, u.area
           FROM providers p
           JOIN users u ON p.user_id = u.id
           WHERE p.id = %s""",
        (provider_id,)
    )
    provider_data = cursor.fetchone()

    # Blocked providers are hidden from everyone except the admin
    if provider_data and provider_data["is_blocked"] and session.get("role") != "admin":
        cursor.close()
        conn.close()
        return redirect(url_for("services"))

    reviews = []
    if provider_data:
        cursor.execute(
            """SELECT r.rating, r.comment, r.created_at, u.first_name, u.last_name
               FROM reviews r
               JOIN users u ON r.customer_id = u.id
               WHERE r.provider_id = %s
               ORDER BY r.created_at DESC""",
            (provider_id,)
        )
        reviews = cursor.fetchall()

    services = []
    if provider_data:
        cursor.execute(
            "SELECT id, service_name, price, price_max FROM provider_services WHERE provider_id = %s ORDER BY id",
            (provider_id,)
        )
        services = cursor.fetchall()

    cursor.close()
    conn.close()

    if not provider_data:
        return redirect(url_for("services"))

    return render_template("provider.html", provider=provider_data, reviews=reviews, services=services)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email")
        password = request.form.get("password")

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
        user = cursor.fetchone()
        cursor.close()
        conn.close()

        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["first_name"] = user["first_name"]
            session["role"] = user["role"]
            return redirect(url_for("home"))
        else:
            return render_template("login.html", error="Incorrect email or password.")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        first_name = request.form.get("fname")
        last_name = request.form.get("lname")
        email = request.form.get("email")
        phone = request.form.get("phone")
        area = request.form.get("area")
        password = request.form.get("password")
        role = request.form.get("role", "customer")

        error = validate_registration(request.form)
        if error:
            return render_template("register.html", error=error)

        password_hash = generate_password_hash(password)

        conn = get_db_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
            if cursor.fetchone():
                cursor.close()
                conn.close()
                return render_template("register.html", error="An account with this email already exists.")

            cursor.execute(
                """INSERT INTO users (first_name, last_name, email, phone, password_hash, role, area)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (first_name, last_name, email, phone, password_hash, role, area)
            )
            user_id = cursor.lastrowid

            if role == "provider":
                trade = resolve_trade(request.form)
                experience = request.form.get("experience") or 0
                rate = request.form.get("rate") or 0
                idproof = clean_id(request.form.get("idproof")).upper()
                id_encrypted = encrypt_id(idproof) if idproof else None
                id_last4 = idproof[-4:] if idproof else None

                cursor.execute(
                    """INSERT INTO providers (user_id, trade, experience_years, starting_rate, id_proof, id_last4)
                       VALUES (%s, %s, %s, %s, %s, %s)""",
                    (user_id, trade, experience, rate, id_encrypted, id_last4)
                )

            conn.commit()
            cursor.close()
            conn.close()
            return redirect(url_for("login"))

        except mysql.connector.Error:
            app.logger.exception("Register failed")
            cursor.close()
            conn.close()
            return render_template("register.html", error=GENERIC_ERROR)

    return render_template("register.html")


@app.route("/booking", methods=["GET", "POST"])
def booking():
    if "user_id" not in session:
        return redirect(url_for("login"))
    # Providers only manage their own profile; they cannot book other providers
    if session.get("role") == "provider":
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        provider_id = request.form.get("provider_id")
        service_name = request.form.get("service_name")
        amount = request.form.get("amount")
        service_id = request.form.get("service_id")
        booking_date = request.form.get("date")
        time_slot = request.form.get("time")
        address = request.form.get("address")
        notes = request.form.get("notes")
        payment_method = request.form.get("payment")
        service_mode = request.form.get("service_mode")
        if service_mode not in ("onsite", "online"):
            service_mode = "onsite"
        if service_mode == "online" and not (address or "").strip():
            address = "Online"

        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            # Blocked or missing providers cannot be booked
            cursor.execute("SELECT is_blocked FROM providers WHERE id = %s", (provider_id,))
            prov_row = cursor.fetchone()
            if not prov_row or prov_row[0]:
                cursor.close()
                conn.close()
                return render_template("booking.html", error="This provider is not available right now.", provider=None)

            # If the customer picked a service, take its name and price from the DB (never trust the form)
            if service_id:
                cursor.execute(
                    "SELECT service_name, price FROM provider_services WHERE id = %s AND provider_id = %s",
                    (service_id, provider_id)
                )
                chosen = cursor.fetchone()
                if chosen:
                    service_name, amount = chosen[0], chosen[1]

            cursor.execute(
                """INSERT INTO bookings
                   (customer_id, provider_id, service_name, booking_date, time_slot, address, notes, payment_method, total_amount, service_mode)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (session["user_id"], provider_id, service_name, booking_date,
                 time_slot, address, notes, payment_method, amount, service_mode)
            )
            conn.commit()
            cursor.close()
            conn.close()
            return render_template("booking.html", success=True, provider=None)

        except mysql.connector.Error:
            app.logger.exception("Booking failed")
            cursor.close()
            conn.close()
            return render_template("booking.html", error=GENERIC_ERROR, provider=None)

    provider_id = request.args.get("provider_id")
    provider_data = None

    if provider_id:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT p.*, u.first_name, u.last_name
               FROM providers p JOIN users u ON p.user_id = u.id
               WHERE p.id = %s""",
            (provider_id,)
        )
        provider_data = cursor.fetchone()
        if provider_data and provider_data["is_blocked"]:
            provider_data = None

        services = []
        if provider_data:
            cursor.execute(
                "SELECT id, service_name, price, price_max FROM provider_services WHERE provider_id = %s ORDER BY id",
                (provider_id,)
            )
            services = cursor.fetchall()

        cursor.close()
        conn.close()

    if not provider_data:
        return redirect(url_for("services"))

    online_ok = provider_data["trade"] not in HOME_TRADES
    return render_template("booking.html", provider=provider_data, services=services, online_ok=online_ok)


@app.route("/dashboard", methods=["GET", "POST"])
def dashboard():
    if "user_id" not in session:
        return redirect(url_for("login"))
    if session.get("role") != "provider":
        return redirect(url_for("home"))

    if request.method == "POST":
        first_name = request.form.get("fname")
        last_name = request.form.get("lname")
        phone = request.form.get("phone")
        area = request.form.get("area")
        trade = resolve_trade(request.form)
        experience = request.form.get("experience") or 0
        rate = request.form.get("rate") or 0

        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "UPDATE users SET first_name=%s, last_name=%s, phone=%s, area=%s WHERE id=%s",
                (first_name, last_name, phone, area, session["user_id"])
            )
            cursor.execute(
                "UPDATE providers SET trade=%s, experience_years=%s, starting_rate=%s WHERE user_id=%s",
                (trade, experience, rate, session["user_id"])
            )
            conn.commit()
            cursor.close()
            conn.close()
            session["first_name"] = first_name
            return redirect(url_for("dashboard", updated=1))

        except mysql.connector.Error:
            app.logger.exception("Dashboard update failed")
            cursor.close()
            conn.close()
            return render_template("dashboard.html", error=GENERIC_ERROR, provider=None, bookings=[], services=[])

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(
        """SELECT p.*, u.first_name, u.last_name, u.phone, u.area, u.email
           FROM providers p JOIN users u ON p.user_id = u.id
           WHERE u.id = %s""",
        (session["user_id"],)
    )
    provider_data = cursor.fetchone()

    bookings = []
    if provider_data:
        cursor.execute(
            """SELECT b.*, u.first_name AS customer_first_name, u.last_name AS customer_last_name, u.phone AS customer_phone
               FROM bookings b
               JOIN users u ON b.customer_id = u.id
               WHERE b.provider_id = %s
               ORDER BY b.created_at DESC""",
            (provider_data["id"],)
        )
        bookings = cursor.fetchall()

    services = []
    if provider_data:
        cursor.execute(
            "SELECT id, service_name, price, price_max FROM provider_services WHERE provider_id = %s ORDER BY id DESC",
            (provider_data["id"],)
        )
        services = cursor.fetchall()

    cursor.close()
    conn.close()

    updated = request.args.get("updated")
    return render_template("dashboard.html", provider=provider_data, bookings=bookings, services=services, updated=updated)


@app.route("/dashboard/service/add", methods=["POST"])
def add_service():
    if "user_id" not in session or session.get("role") != "provider":
        return redirect(url_for("login"))

    service_name = (request.form.get("service_name") or "").strip()
    price = parse_price(request.form.get("price"))
    price_max = parse_price(request.form.get("price_max"))
    # Max price is optional; if it is missing or not higher than the min price, store a single price
    if price_max is not None and price is not None:
        if price_max < price:
            price, price_max = price_max, price
        if price_max == price:
            price_max = None

    if service_name and price is not None:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id FROM providers WHERE user_id = %s", (session["user_id"],))
        p = cursor.fetchone()
        if p:
            cursor.execute(
                "INSERT INTO provider_services (provider_id, service_name, price, price_max) VALUES (%s, %s, %s, %s)",
                (p["id"], service_name, price, price_max)
            )
            conn.commit()
        cursor.close()
        conn.close()

    return redirect(url_for("dashboard"))


@app.route("/dashboard/service/<int:service_id>/delete", methods=["POST"])
def delete_service(service_id):
    if "user_id" not in session or session.get("role") != "provider":
        return redirect(url_for("login"))

    conn = get_db_connection()
    cursor = conn.cursor()
    # A provider can only delete their own services
    cursor.execute(
        """DELETE ps FROM provider_services ps
           JOIN providers p ON ps.provider_id = p.id
           WHERE ps.id = %s AND p.user_id = %s""",
        (service_id, session["user_id"])
    )
    conn.commit()
    cursor.close()
    conn.close()

    return redirect(url_for("dashboard"))


@app.route("/booking/<int:booking_id>/status", methods=["POST"])
def update_booking_status(booking_id):
    if "user_id" not in session or session.get("role") != "provider":
        return redirect(url_for("login"))

    new_status = request.form.get("status")
    allowed_statuses = ["accepted", "on_the_way", "completed", "cancelled"]
    if new_status not in allowed_statuses:
        return redirect(url_for("dashboard"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute(
        """SELECT b.id FROM bookings b
           JOIN providers p ON b.provider_id = p.id
           WHERE b.id = %s AND p.user_id = %s""",
        (booking_id, session["user_id"])
    )
    owns_booking = cursor.fetchone()

    if owns_booking:
        cursor.execute("UPDATE bookings SET status = %s WHERE id = %s", (new_status, booking_id))
        conn.commit()

        if new_status == "completed":
            cursor.execute(
                """UPDATE providers p
                   JOIN bookings b ON b.provider_id = p.id
                   SET p.total_jobs = p.total_jobs + 1
                   WHERE b.id = %s""",
                (booking_id,)
            )
            conn.commit()

    cursor.close()
    conn.close()
    return redirect(url_for("dashboard"))


@app.route("/my-bookings")
def my_bookings():
    if "user_id" not in session:
        return redirect(url_for("login"))
    if session.get("role") == "provider":
        return redirect(url_for("dashboard"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(
        """SELECT b.*, u.first_name AS provider_first_name, u.last_name AS provider_last_name, p.trade,
                  (SELECT COUNT(*) FROM reviews r WHERE r.booking_id = b.id) AS has_review
           FROM bookings b
           JOIN providers p ON b.provider_id = p.id
           JOIN users u ON p.user_id = u.id
           WHERE b.customer_id = %s
           ORDER BY b.created_at DESC""",
        (session["user_id"],)
    )
    bookings = cursor.fetchall()
    cursor.close()
    conn.close()

    return render_template("my_bookings.html", bookings=bookings)


@app.route("/review/<int:booking_id>", methods=["POST"])
def submit_review(booking_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    rating = request.form.get("rating")
    comment = request.form.get("comment")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute(
        "SELECT * FROM bookings WHERE id = %s AND customer_id = %s AND status = 'completed'",
        (booking_id, session["user_id"])
    )
    booking_row = cursor.fetchone()

    if booking_row:
        cursor.execute("SELECT id FROM reviews WHERE booking_id = %s", (booking_id,))
        already_reviewed = cursor.fetchone()

        if not already_reviewed:
            cursor.execute(
                """INSERT INTO reviews (booking_id, customer_id, provider_id, rating, comment)
                   VALUES (%s, %s, %s, %s, %s)""",
                (booking_id, session["user_id"], booking_row["provider_id"], rating, comment)
            )
            conn.commit()

            cursor.execute(
                "SELECT AVG(rating) AS avg_rating FROM reviews WHERE provider_id = %s",
                (booking_row["provider_id"],)
            )
            avg = cursor.fetchone()["avg_rating"]
            cursor.execute(
                "UPDATE providers SET rating = %s WHERE id = %s",
                (round(avg, 1), booking_row["provider_id"])
            )
            conn.commit()

    cursor.close()
    conn.close()
    return redirect(url_for("my_bookings"))


@app.route("/admin")
def admin_dashboard():
    if session.get("role") != "admin":
        return redirect(url_for("home"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(
        """SELECT p.*, u.first_name, u.last_name, u.email, u.phone, u.area
           FROM providers p
           JOIN users u ON p.user_id = u.id
           ORDER BY p.is_blocked ASC, p.is_verified ASC, p.created_at DESC"""
    )
    providers = cursor.fetchall()
    cursor.close()
    conn.close()

    # Only the admin sees the full ID for verification (it stays encrypted in the DB)
    for p in providers:
        p["id_proof"] = decrypt_id(p.get("id_proof"))

    return render_template("admin.html", providers=providers)


@app.route("/admin/provider/<int:provider_id>/verify", methods=["POST"])
def toggle_verify(provider_id):
    if session.get("role") != "admin":
        return redirect(url_for("home"))

    action = request.form.get("action")  # "verify" or "unverify"
    new_value = 1 if action == "verify" else 0

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE providers SET is_verified = %s WHERE id = %s", (new_value, provider_id))
    conn.commit()
    cursor.close()
    conn.close()

    return redirect(url_for("admin_dashboard"))


@app.route("/admin/provider/<int:provider_id>/block", methods=["POST"])
def toggle_block(provider_id):
    if session.get("role") != "admin":
        return redirect(url_for("home"))

    new_value = 1 if request.form.get("action") == "block" else 0

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("UPDATE providers SET is_blocked = %s WHERE id = %s", (new_value, provider_id))
        conn.commit()
    except mysql.connector.Error:
        conn.rollback()
        app.logger.exception("Block provider failed")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("admin_dashboard"))


@app.route("/admin/provider/<int:provider_id>/delete", methods=["POST"])
def delete_provider(provider_id):
    if session.get("role") != "admin":
        return redirect(url_for("home"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """SELECT p.user_id, u.role FROM providers p
               JOIN users u ON p.user_id = u.id WHERE p.id = %s""",
            (provider_id,)
        )
        row = cursor.fetchone()
        # Never delete an admin account, and ignore ids that do not exist
        if not row or row["role"] == "admin":
            return redirect(url_for("admin_dashboard"))
        user_id = row["user_id"]

        # Delete everything linked to this provider, children first
        cursor.execute(
            """DELETE FROM reviews WHERE provider_id = %s OR customer_id = %s
               OR booking_id IN (SELECT id FROM bookings WHERE provider_id = %s OR customer_id = %s)""",
            (provider_id, user_id, provider_id, user_id)
        )
        cursor.execute("DELETE FROM bookings WHERE provider_id = %s OR customer_id = %s", (provider_id, user_id))
        cursor.execute("DELETE FROM provider_services WHERE provider_id = %s", (provider_id,))
        cursor.execute("DELETE FROM providers WHERE id = %s", (provider_id,))
        cursor.execute("DELETE FROM users WHERE id = %s", (user_id,))
        conn.commit()
    except mysql.connector.Error:
        conn.rollback()
        app.logger.exception("Delete provider failed")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("admin_dashboard"))


@app.route("/db-test")
def db_test():
    try:
        conn = get_db_connection()
        conn.close()
        return "Database connected successfully! ✅"
    except Exception:
        app.logger.exception("DB connection test failed")
        return "Database connection failed ❌ (see the terminal for details)"


if __name__ == "__main__":
    # Debug mode is on only when FLASK_DEBUG=1 is set in .env (never enable it in production)
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", host="0.0.0.0")