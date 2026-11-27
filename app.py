"""Food Rescue Platform  -  BACKEND (Python + Flask + SQLite)

HOW TO READ THIS FILE (top to bottom):
  1. Settings + small helper functions
  2. DATABASE        : tables are created in init_db()
  3. SECURITY        : CSRF token + role checks (who is allowed to do what)
  4. PAGES           : each URL (like /login) simply sends one HTML file from the pages/ folder
  5. API             : URLs starting with /api/ send and receive JSON. The JavaScript files in static/js/ call them.
There is NO template engine (no Jinja): pages are plain HTML and JavaScript fills in the data.
"""
import csv
import hashlib
import io
import os
import secrets
import smtplib
import sqlite3
from datetime import datetime, timedelta
from email.message import EmailMessage
from functools import wraps

from flask import Flask, Response, g, jsonify, redirect, request, send_from_directory, session
from werkzeug.security import check_password_hash, generate_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))
PAGES = os.path.join(BASE, "pages")
UPLOADS = os.environ.get("UPLOAD_DIR", os.path.join(BASE, "uploads"))
os.makedirs(UPLOADS, exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-change-me")
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  MAX_CONTENT_LENGTH=4 * 1024 * 1024, SEND_FILE_MAX_AGE_DEFAULT=0)
DB = os.environ.get("DATABASE_PATH", os.path.join(BASE, "database.db"))
CATEGORIES = ["Cooked meal", "Bakery", "Fruits & Veg", "Packaged", "Other"]
INDIA_LAT, INDIA_LNG = (6.0, 37.6), (68.0, 97.6)   # map points must be inside India
ALLERGENS = ["nuts", "dairy", "gluten", "egg", "soy"]


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def to_float(v, lo, hi):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if lo <= x <= hi else None


def body():
    return request.get_json(silent=True) or {}


# ---------------- DATABASE ----------------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(e=None):
    db = g.pop("db", None)
    if db:
        db.close()


def add_missing_columns(db, table, cols):
    have = {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
    for name, ddl in cols:
        if name not in have:
            db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")


def init_db():
    db = sqlite3.connect(DB)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL, role TEXT NOT NULL, city TEXT);
    CREATE TABLE IF NOT EXISTS food_listings(
        id INTEGER PRIMARY KEY AUTOINCREMENT, donor_id INTEGER REFERENCES users(id),
        item_name TEXT NOT NULL, quantity TEXT NOT NULL, pickup_address TEXT NOT NULL,
        expiry_time DATETIME NOT NULL, status TEXT DEFAULT 'available',
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS claims(
        id INTEGER PRIMARY KEY AUTOINCREMENT, listing_id INTEGER UNIQUE REFERENCES food_listings(id),
        receiver_id INTEGER REFERENCES users(id), claimed_at DATETIME DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS ratings(
        id INTEGER PRIMARY KEY AUTOINCREMENT, listing_id INTEGER UNIQUE REFERENCES food_listings(id),
        donor_id INTEGER, receiver_id INTEGER, stars INTEGER NOT NULL, comment TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS notifications(
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, message TEXT NOT NULL,
        is_read INTEGER DEFAULT 0, created_at DATETIME DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS reports(
        id INTEGER PRIMARY KEY AUTOINCREMENT, listing_id INTEGER, reporter_id INTEGER, reason TEXT NOT NULL,
        status TEXT DEFAULT 'open', created_at DATETIME DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS contact_messages(
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT NOT NULL, message TEXT NOT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS password_resets(
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, token_hash TEXT NOT NULL, expires_at TEXT NOT NULL);
    """)
    add_missing_columns(db, "users", [("phone", "TEXT"), ("verified", "INTEGER DEFAULT 0")])
    add_missing_columns(db, "claims", [("otp", "TEXT")])
    add_missing_columns(db, "food_listings", [
        ("category", "TEXT DEFAULT 'Other'"), ("food_type", "TEXT DEFAULT 'veg'"),
        ("description", "TEXT"), ("lat", "REAL"), ("lng", "REAL"),
        ("contact_phone", "TEXT"), ("photo", "TEXT"), ("allergens", "TEXT"), ("made_at", "TEXT")])
    if not db.execute("SELECT 1 FROM users WHERE role='admin'").fetchone():
        db.execute("INSERT INTO users(name,email,password_hash,role,city) VALUES(?,?,?,?,?)",
                   ("Admin", "admin@food.com", generate_password_hash("admin123"), "admin", ""))
    db.commit()
    db.close()


def notify(db, user_id, text):
    db.execute("INSERT INTO notifications(user_id,message) VALUES(?,?)", (user_id, text))


def notify_admins(db, text):
    for a in db.execute("SELECT id FROM users WHERE role='admin'").fetchall():
        notify(db, a["id"], text)


def send_email(to, subject, text):
    """Sends an email using SMTP_* environment variables. Without them, the message is printed in the terminal (dev mode)."""
    host = os.environ.get("SMTP_HOST")
    if not host:
        print("\n[DEV MODE - email is not configured, so it is shown here]\nTo: %s\nSubject: %s\n%s\n" % (to, subject, text))
        return False
    msg = EmailMessage()
    msg["From"] = os.environ.get("SMTP_FROM", os.environ.get("SMTP_USER", "noreply@foodrescue.local"))
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(text)
    try:
        with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", "587")), timeout=15) as server:
            server.starttls()
            if os.environ.get("SMTP_USER"):
                server.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASS", ""))
            server.send_message(msg)
        return True
    except Exception as e:  # never crash the request because of email problems
        print("Email could not be sent:", e)
        return False


# ---------------- SECURITY ----------------
@app.before_request
def csrf_protect():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    if request.method in ("POST", "PUT", "DELETE") and request.path.startswith("/api/"):
        if request.headers.get("X-CSRF-Token") != session.get("csrf_token"):
            return jsonify(error="Session expired. Please refresh the page."), 400


@app.after_request
def security_headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


@app.errorhandler(413)
def too_big(e):
    return jsonify(error="File too large (max 3 MB)."), 413


@app.errorhandler(404)
def not_found(e):
    if request.path.startswith("/api/"):
        return jsonify(error="Not found"), 404
    return send_from_directory(PAGES, "404.html"), 404


def api_role(*roles):
    def deco(f):
        @wraps(f)
        def wrapper(*a, **kw):
            if "user_id" not in session:
                return jsonify(error="Please login first."), 401
            if roles and session.get("role") not in roles:
                return jsonify(error="You are not allowed to do that."), 403
            return f(*a, **kw)
        return wrapper
    return deco


def page_role(*roles):
    def deco(f):
        @wraps(f)
        def wrapper(*a, **kw):
            if "user_id" not in session:
                return redirect("/login")
            if roles and session.get("role") not in roles:
                return redirect("/dashboard")
            return f(*a, **kw)
        return wrapper
    return deco


def page(name):
    return send_from_directory(PAGES, name)


# ---------------- PAGES (plain HTML files) ----------------
@app.route("/")
def home():
    return page("index.html")


@app.route("/login")
def login_page():
    return redirect("/dashboard") if "user_id" in session else page("login.html")


@app.route("/register")
def register_page():
    return redirect("/dashboard") if "user_id" in session else page("register.html")


@app.route("/forgot")
def forgot_page():
    return page("forgot.html")


@app.route("/reset")
def reset_page():
    return page("reset.html")


@app.route("/notifications")
@page_role()
def notifications_page():
    return page("notifications.html")


@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect("/login")
    return redirect({"donor": "/donor", "receiver": "/available"}.get(session["role"], "/admin"))


@app.route("/available")
@page_role("receiver")
def available_page():
    return page("available.html")


@app.route("/my-claims")
@page_role("receiver")
def claims_page():
    return page("claims.html")


@app.route("/donor")
@page_role("donor")
def donor_page():
    return page("donor.html")


@app.route("/donor/add")
@page_role("donor")
def add_page():
    return page("add.html")


@app.route("/admin")
@page_role("admin")
def admin_page():
    return page("admin.html")


@app.route("/profile")
@page_role()
def profile_page():
    return page("profile.html")


@app.route("/uploads/<path:name>")
def uploads(name):
    return send_from_directory(UPLOADS, name)


# ---------------- API: account ----------------
@app.route("/api/me")
def api_me():
    db = get_db()
    user, unread = None, 0
    if "user_id" in session:
        row = db.execute("SELECT id,name,email,role,city,phone,verified FROM users WHERE id=?",
                         (session["user_id"],)).fetchone()
        if row:
            user = dict(row)
            unread = db.execute("SELECT COUNT(*) FROM notifications WHERE user_id=? AND is_read=0",
                                (row["id"],)).fetchone()[0]
        else:
            for k in ("user_id", "role", "name"):
                session.pop(k, None)
    return jsonify(user=user, csrf=session["csrf_token"], unread=unread)


@app.route("/api/register", methods=["POST"])
def api_register():
    d = body()
    name = str(d.get("name", "")).strip()[:80]
    email = str(d.get("email", "")).strip().lower()[:120]
    pw = str(d.get("password", ""))
    role = d.get("role")
    city = str(d.get("city", "")).strip()[:60]
    if role not in ("donor", "receiver") or not name or not city or "@" not in email:
        return jsonify(error="Please fill all fields correctly."), 400
    if len(pw) < 6:
        return jsonify(error="Password must be at least 6 characters."), 400
    try:
        db = get_db()
        db.execute("INSERT INTO users(name,email,password_hash,role,city) VALUES(?,?,?,?,?)",
                   (name, email, generate_password_hash(pw), role, city))
        db.commit()
    except sqlite3.IntegrityError:
        return jsonify(error="This email is already registered."), 409
    return jsonify(ok=True), 201


@app.route("/api/login", methods=["POST"])
def api_login():
    d = body()
    email = str(d.get("email", "")).strip().lower()
    user = get_db().execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if user and check_password_hash(user["password_hash"], str(d.get("password", ""))):
        session.clear()
        session.update(user_id=user["id"], role=user["role"], name=user["name"],
                       csrf_token=secrets.token_hex(16))
        return jsonify(ok=True, role=user["role"])
    return jsonify(error="Wrong email or password."), 401


@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify(ok=True)


@app.route("/api/contact", methods=["POST"])
def api_contact():
    d = body()
    name = str(d.get("name", "")).strip()[:80]
    email = str(d.get("email", "")).strip()[:120]
    message = str(d.get("message", "")).strip()[:1000]
    if not name or "@" not in email or len(message) < 5:
        return jsonify(error="Please fill your name, a valid email and a short message."), 400
    db = get_db()
    db.execute("INSERT INTO contact_messages(name,email,message) VALUES(?,?,?)", (name, email, message))
    notify_admins(db, f"✉️ New contact message from {name}.")
    db.commit()
    return jsonify(ok=True)


@app.route("/api/forgot", methods=["POST"])
def api_forgot():
    email = str(body().get("email", "")).strip().lower()
    db = get_db()
    user = db.execute("SELECT id,email FROM users WHERE email=?", (email,)).fetchone()
    if user:
        token = secrets.token_urlsafe(32)
        db.execute("DELETE FROM password_resets WHERE user_id=?", (user["id"],))
        db.execute("INSERT INTO password_resets(user_id,token_hash,expires_at) VALUES(?,?,?)",
                   (user["id"], hashlib.sha256(token.encode()).hexdigest(),
                    (datetime.now() + timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M:%S")))
        db.commit()
        base = os.environ.get("APP_URL", request.host_url).rstrip("/")
        send_email(user["email"], "Reset your Food Rescue password",
                   "Open this link to choose a new password (valid for 30 minutes):\n\n%s/reset?token=%s\n\n"
                   "If you did not ask for this, ignore this email." % (base, token))
    # same answer whether or not the email exists (so nobody can discover registered emails)
    return jsonify(ok=True, email_configured=bool(os.environ.get("SMTP_HOST")))


@app.route("/api/reset", methods=["POST"])
def api_reset():
    d = body()
    pw = str(d.get("password", ""))
    if len(pw) < 6:
        return jsonify(error="Password must be at least 6 characters."), 400
    db = get_db()
    row = db.execute("SELECT user_id, expires_at FROM password_resets WHERE token_hash=?",
                     (hashlib.sha256(str(d.get("token", "")).encode()).hexdigest(),)).fetchone()
    if not row or row["expires_at"] < now_str():
        return jsonify(error="This reset link is invalid or has expired."), 400
    db.execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(pw), row["user_id"]))
    db.execute("DELETE FROM password_resets WHERE user_id=?", (row["user_id"],))
    db.commit()
    return jsonify(ok=True)


@app.route("/api/profile", methods=["GET", "PUT"])
@api_role()
def api_profile():
    db = get_db()
    if request.method == "PUT":
        d = body()
        name = str(d.get("name", "")).strip()[:80]
        city = str(d.get("city", "")).strip()[:60]
        phone = "".join(c for c in str(d.get("phone", "")) if c.isdigit() or c in "+- ")[:15].strip()
        if not name:
            return jsonify(error="Name cannot be empty."), 400
        db.execute("UPDATE users SET name=?, city=?, phone=? WHERE id=?",
                   (name, city, phone, session["user_id"]))
        db.commit()
        session["name"] = name
    row = db.execute("SELECT id,name,email,role,city,phone,verified FROM users WHERE id=?",
                     (session["user_id"],)).fetchone()
    return jsonify(user=dict(row))


@app.route("/api/profile/password", methods=["POST"])
@api_role()
def api_change_password():
    d = body()
    db = get_db()
    row = db.execute("SELECT password_hash FROM users WHERE id=?", (session["user_id"],)).fetchone()
    if not check_password_hash(row["password_hash"], str(d.get("old_password", ""))):
        return jsonify(error="Current password is wrong."), 400
    new = str(d.get("new_password", ""))
    if len(new) < 6:
        return jsonify(error="New password must be at least 6 characters."), 400
    db.execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(new), session["user_id"]))
    db.commit()
    return jsonify(ok=True)


# ---------------- API: public ----------------
@app.route("/api/stats")
def api_stats():
    db = get_db()
    return jsonify(
        listings=db.execute("SELECT COUNT(*) FROM food_listings").fetchone()[0],
        rescued=db.execute("SELECT COUNT(*) FROM food_listings WHERE status IN ('claimed','completed')").fetchone()[0],
        users=db.execute("SELECT COUNT(*) FROM users WHERE role!='admin'").fetchone()[0])


@app.route("/api/map-points")
def api_map_points():
    rows = get_db().execute(
        "SELECT f.id, f.item_name AS name, f.quantity AS qty, f.lat, f.lng, f.food_type AS type, u.name AS donor "
        "FROM food_listings f JOIN users u ON u.id=f.donor_id "
        "WHERE f.status='available' AND f.expiry_time > ? AND f.lat IS NOT NULL LIMIT 200",
        (now_str(),)).fetchall()
    return jsonify(points=[dict(r) for r in rows])


# ---------------- photo helpers ----------------
def image_ext(data):
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def save_photo(file):
    if not file or not file.filename:
        return None, None
    data = file.read()
    if len(data) > 3 * 1024 * 1024:
        return None, "Photo must be under 3 MB."
    ext = image_ext(data)
    if not ext:
        return None, "Photo must be a PNG, JPG or WEBP image."
    name = secrets.token_hex(12) + "." + ext
    with open(os.path.join(UPLOADS, name), "wb") as f:
        f.write(data)
    return name, None


def delete_photo(name):
    if name:
        try:
            os.remove(os.path.join(UPLOADS, os.path.basename(name)))
        except OSError:
            pass


def with_photo_url(d):
    d["photo_url"] = "/uploads/" + d["photo"] if d.get("photo") else None
    return d


# ---------------- API: donor ----------------
def read_listing_form():
    f = request.form
    item = f.get("item_name", "").strip()[:100]
    qty = f.get("quantity", "").strip()[:50]
    addr = f.get("pickup_address", "").strip()[:200]
    if not item or not qty or not addr:
        return None, "Please fill item, quantity and pickup address."
    raw = f.get("expiry_time", "").replace("T", " ").strip()
    if len(raw) == 16:
        raw += ":00"
    try:
        exp = datetime.strptime(raw, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None, "Please choose a valid expiry time."
    if exp <= datetime.now():
        return None, "Expiry time must be in the future."
    made_raw = f.get("made_at", "").replace("T", " ").strip()
    made_at = None
    if made_raw:
        if len(made_raw) == 16:
            made_raw += ":00"
        try:
            made = datetime.strptime(made_raw, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None, "Please choose a valid 'prepared at' time."
        if made > datetime.now():
            return None, "'Prepared at' time cannot be in the future."
        made_at = made.strftime("%Y-%m-%d %H:%M:%S")
    allergens = ",".join(a for a in f.getlist("allergens") if a in ALLERGENS)
    lat, lng = to_float(f.get("lat"), *INDIA_LAT), to_float(f.get("lng"), *INDIA_LNG)
    if lat is None or lng is None:
        lat = lng = None
    phone = "".join(c for c in f.get("contact_phone", "") if c.isdigit() or c in "+- ")[:15].strip()
    return dict(
        item_name=item, quantity=qty, pickup_address=addr, expiry_time=exp.strftime("%Y-%m-%d %H:%M:%S"),
        category=f.get("category") if f.get("category") in CATEGORIES else "Other",
        food_type="nonveg" if f.get("food_type") == "nonveg" else "veg",
        description=f.get("description", "").strip()[:300], lat=lat, lng=lng, contact_phone=phone,
        allergens=allergens, made_at=made_at), None


@app.route("/api/donor/listings")
@api_role("donor")
def api_donor_listings():
    db = get_db()
    rows = [with_photo_url(dict(r)) for r in db.execute(
        "SELECT * FROM food_listings WHERE donor_id=? ORDER BY created_at DESC, id DESC", (session["user_id"],))]
    rating = db.execute("SELECT ROUND(AVG(stars),1), COUNT(*) FROM ratings WHERE donor_id=?",
                        (session["user_id"],)).fetchone()
    return jsonify(listings=rows, rating={"avg": rating[0], "count": rating[1]},
                   counts={"total": len(rows),
                           "claimed": sum(1 for r in rows if r["status"] == "claimed"),
                           "completed": sum(1 for r in rows if r["status"] == "completed")})


@app.route("/api/listings/<int:lid>")
@api_role("donor")
def api_get_listing(lid):
    row = get_db().execute("SELECT * FROM food_listings WHERE id=? AND donor_id=?",
                           (lid, session["user_id"])).fetchone()
    if not row:
        return jsonify(error="Listing not found."), 404
    return jsonify(listing=with_photo_url(dict(row)))


@app.route("/api/listings", methods=["POST"])
@api_role("donor")
def api_create_listing():
    data, err = read_listing_form()
    if err:
        return jsonify(error=err), 400
    photo, err = save_photo(request.files.get("photo"))
    if err:
        return jsonify(error=err), 400
    db = get_db()
    cur = db.execute(
        "INSERT INTO food_listings(donor_id,item_name,quantity,pickup_address,expiry_time,category,food_type,"
        "description,lat,lng,contact_phone,photo,allergens,made_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (session["user_id"], data["item_name"], data["quantity"], data["pickup_address"], data["expiry_time"],
         data["category"], data["food_type"], data["description"], data["lat"], data["lng"],
         data["contact_phone"], photo, data["allergens"], data["made_at"]))
    city = db.execute("SELECT city FROM users WHERE id=?", (session["user_id"],)).fetchone()["city"] or ""
    if city:
        for r in db.execute("SELECT id FROM users WHERE role='receiver' AND lower(city)=lower(?)", (city,)).fetchall():
            notify(db, r["id"], f"🍲 New food in {city}: {data['item_name']} ({data['quantity']})")
    db.commit()
    return jsonify(ok=True, id=cur.lastrowid), 201


@app.route("/api/listings/<int:lid>", methods=["PUT"])
@api_role("donor")
def api_edit_listing(lid):
    db = get_db()
    row = db.execute("SELECT * FROM food_listings WHERE id=? AND donor_id=?", (lid, session["user_id"])).fetchone()
    if not row:
        return jsonify(error="Listing not found."), 404
    if row["status"] != "available":
        return jsonify(error="Only available listings can be edited."), 409
    data, err = read_listing_form()
    if err:
        return jsonify(error=err), 400
    photo, err = save_photo(request.files.get("photo"))
    if err:
        return jsonify(error=err), 400
    keep = row["photo"]
    if photo:
        delete_photo(keep)
        keep = photo
    elif request.form.get("remove_photo") == "1":
        delete_photo(keep)
        keep = None
    db.execute(
        "UPDATE food_listings SET item_name=?,quantity=?,pickup_address=?,expiry_time=?,category=?,food_type=?,"
        "description=?,lat=?,lng=?,contact_phone=?,photo=?,allergens=?,made_at=? WHERE id=?",
        (data["item_name"], data["quantity"], data["pickup_address"], data["expiry_time"], data["category"],
         data["food_type"], data["description"], data["lat"], data["lng"], data["contact_phone"], keep,
         data["allergens"], data["made_at"], lid))
    db.commit()
    return jsonify(ok=True)


@app.route("/api/listings/<int:lid>", methods=["DELETE"])
@api_role("donor")
def api_delete_listing(lid):
    db = get_db()
    row = db.execute("SELECT photo FROM food_listings WHERE id=? AND donor_id=? AND status='available'",
                     (lid, session["user_id"])).fetchone()
    if not row:
        return jsonify(error="Only available listings can be deleted."), 404
    db.execute("DELETE FROM food_listings WHERE id=?", (lid,))
    db.execute("DELETE FROM reports WHERE listing_id=?", (lid,))
    db.commit()
    delete_photo(row["photo"])
    return jsonify(ok=True)


@app.route("/api/listings/<int:lid>/complete", methods=["POST"])
@api_role("donor")
def api_complete(lid):
    otp = str(body().get("otp", "")).strip()
    db = get_db()
    row = db.execute("SELECT c.otp, c.receiver_id, f.item_name FROM food_listings f JOIN claims c ON c.listing_id=f.id "
                     "WHERE f.id=? AND f.donor_id=? AND f.status='claimed'", (lid, session["user_id"])).fetchone()
    if not row:
        return jsonify(error="This listing cannot be completed."), 409
    if row["otp"] and not secrets.compare_digest(otp, row["otp"]):      # receiver must show the 4-digit code
        return jsonify(error="Wrong pickup code. Ask the receiver for the 4-digit code."), 400
    db.execute("UPDATE food_listings SET status='completed' WHERE id=? AND status='claimed'", (lid,))
    notify(db, row["receiver_id"], f"✅ Pickup of “{row['item_name']}” is completed. Please rate the donor!")
    db.commit()
    return jsonify(ok=True)


# ---------------- API: receiver ----------------
@app.route("/api/available")
@api_role("receiver")
def api_available():
    a = request.args
    try:
        page_no = max(1, int(a.get("page", 1)))
        limit = min(200, max(1, int(a.get("limit", 12))))
    except ValueError:
        page_no, limit = 1, 12
    where, params = "f.status='available' AND f.expiry_time > ?", [now_str()]
    q = a.get("q", "").strip().lower()[:60]
    if q:
        where += " AND (lower(f.item_name) LIKE ? OR lower(u.name) LIKE ? OR lower(u.city) LIKE ?)"
        params += [f"%{q}%"] * 3
    cat = a.get("category", "").strip().lower()
    if cat and cat != "all":
        where += " AND lower(f.category) = ?"
        params.append(cat)
    if a.get("type") in ("veg", "nonveg"):
        where += " AND f.food_type = ?"
        params.append(a.get("type"))
    city = a.get("city", "").strip()
    if city:
        where += " AND u.city LIKE ?"
        params.append(f"%{city}%")
    order = "f.id DESC" if a.get("sort") == "new" else "f.expiry_time ASC, f.id ASC"
    db = get_db()
    base = f"FROM food_listings f JOIN users u ON u.id=f.donor_id WHERE {where}"
    total = db.execute(f"SELECT COUNT(*) {base}", params).fetchone()[0]
    rows = db.execute(
        "SELECT f.id,f.item_name,f.quantity,f.category,f.food_type,f.description,f.expiry_time,f.lat,f.lng,"
        "f.photo,f.created_at,f.allergens,f.made_at,u.name AS donor_name,u.city AS donor_city,u.verified AS donor_verified,"
        "(SELECT ROUND(AVG(stars),1) FROM ratings WHERE donor_id=f.donor_id) AS donor_rating,"
        "(SELECT COUNT(*) FROM ratings WHERE donor_id=f.donor_id) AS donor_rating_count "
        f"{base} ORDER BY {order} LIMIT ? OFFSET ?", params + [limit, (page_no - 1) * limit]).fetchall()
    newest = db.execute("SELECT COALESCE(MAX(id),0) FROM food_listings WHERE status='available' AND expiry_time > ?",
                        (now_str(),)).fetchone()[0]
    items = [with_photo_url(dict(r)) for r in rows]
    for r in items:
        r.pop("photo", None)
    return jsonify(listings=items, total=total, page=page_no, has_more=page_no * limit < total, newest_id=newest)


@app.route("/api/claim/<int:lid>", methods=["POST"])
@api_role("receiver")
def api_claim(lid):
    db = get_db()
    cur = db.execute("UPDATE food_listings SET status='claimed' "
                     "WHERE id=? AND status='available' AND expiry_time > ?", (lid, now_str()))
    if cur.rowcount != 1:
        return jsonify(error="Sorry, this item was already claimed or expired."), 409
    otp = f"{secrets.randbelow(10000):04d}"                      # 4-digit pickup code
    db.execute("INSERT INTO claims(listing_id,receiver_id,otp) VALUES(?,?,?)", (lid, session["user_id"], otp))
    info = db.execute("SELECT item_name, donor_id FROM food_listings WHERE id=?", (lid,)).fetchone()
    notify(db, info["donor_id"], f"🤝 {session['name']} claimed “{info['item_name']}”. Ask them for the 4-digit pickup code.")
    db.commit()
    return jsonify(ok=True)


@app.route("/api/claim/<int:lid>/cancel", methods=["POST"])
@api_role("receiver")
def api_cancel_claim(lid):
    db = get_db()
    cl = db.execute("SELECT id FROM claims WHERE listing_id=? AND receiver_id=?", (lid, session["user_id"])).fetchone()
    if not cl:
        return jsonify(error="Claim not found."), 404
    cur = db.execute("UPDATE food_listings SET status='available' WHERE id=? AND status='claimed'", (lid,))
    if cur.rowcount != 1:
        return jsonify(error="This claim can no longer be cancelled."), 409
    db.execute("DELETE FROM claims WHERE id=?", (cl["id"],))
    info = db.execute("SELECT item_name, donor_id FROM food_listings WHERE id=?", (lid,)).fetchone()
    notify(db, info["donor_id"], f"↩️ {session['name']} cancelled the claim on “{info['item_name']}”. It is available again.")
    db.commit()
    return jsonify(ok=True)


@app.route("/api/my-claims")
@api_role("receiver")
def api_my_claims():
    rows = [with_photo_url(dict(r)) for r in get_db().execute(
        "SELECT f.id,f.item_name,f.quantity,f.pickup_address,f.expiry_time,f.status,f.lat,f.lng,f.food_type,"
        "f.contact_phone,f.description,f.photo,f.category,f.allergens,f.made_at,c.otp,c.claimed_at,u.name AS donor_name,u.verified AS donor_verified,"
        "(SELECT stars FROM ratings WHERE listing_id=f.id) AS my_rating "
        "FROM claims c JOIN food_listings f ON f.id=c.listing_id JOIN users u ON u.id=f.donor_id "
        "WHERE c.receiver_id=? ORDER BY c.claimed_at DESC", (session["user_id"],))]
    for r in rows:
        if r["status"] != "claimed":
            r["otp"] = None                                       # code is only needed while waiting for pickup
    return jsonify(claims=rows)


@app.route("/api/report/<int:lid>", methods=["POST"])
@api_role("receiver")
def api_report(lid):
    reason = str(body().get("reason", "")).strip()[:200]
    if len(reason) < 3:
        return jsonify(error="Please write a short reason."), 400
    db = get_db()
    row = db.execute("SELECT item_name FROM food_listings WHERE id=?", (lid,)).fetchone()
    if not row:
        return jsonify(error="Listing not found."), 404
    if db.execute("SELECT 1 FROM reports WHERE listing_id=? AND reporter_id=?", (lid, session["user_id"])).fetchone():
        return jsonify(error="You already reported this listing."), 409
    db.execute("INSERT INTO reports(listing_id,reporter_id,reason) VALUES(?,?,?)", (lid, session["user_id"], reason))
    notify_admins(db, f"🚩 New report on “{row['item_name']}”.")
    db.commit()
    return jsonify(ok=True)


@app.route("/api/rate/<int:lid>", methods=["POST"])
@api_role("receiver")
def api_rate(lid):
    d = body()
    try:
        stars = int(d.get("stars", 0))
    except (TypeError, ValueError):
        stars = 0
    if stars < 1 or stars > 5:
        return jsonify(error="Please choose 1 to 5 stars."), 400
    db = get_db()
    row = db.execute("SELECT f.item_name, f.donor_id FROM food_listings f JOIN claims c ON c.listing_id=f.id "
                     "WHERE f.id=? AND c.receiver_id=? AND f.status='completed'", (lid, session["user_id"])).fetchone()
    if not row:
        return jsonify(error="You can rate only completed pickups."), 400
    try:
        db.execute("INSERT INTO ratings(listing_id,donor_id,receiver_id,stars,comment) VALUES(?,?,?,?,?)",
                   (lid, row["donor_id"], session["user_id"], stars, str(d.get("comment", "")).strip()[:200]))
    except sqlite3.IntegrityError:
        return jsonify(error="You already rated this pickup."), 409
    notify(db, row["donor_id"], f"⭐ You received {stars}★ for “{row['item_name']}”.")
    db.commit()
    return jsonify(ok=True)


# ---------------- API: notifications ----------------
@app.route("/api/notifications")
@api_role()
def api_notifications():
    db = get_db()
    rows = [dict(r) for r in db.execute(
        "SELECT id,message,is_read,created_at FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 30",
        (session["user_id"],))]
    unread = db.execute("SELECT COUNT(*) FROM notifications WHERE user_id=? AND is_read=0",
                        (session["user_id"],)).fetchone()[0]
    return jsonify(items=rows, unread=unread)


@app.route("/api/notifications/read", methods=["POST"])
@api_role()
def api_notifications_read():
    db = get_db()
    db.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (session["user_id"],))
    db.commit()
    return jsonify(ok=True)


# ---------------- API: admin ----------------
@app.route("/api/admin/summary")
@api_role("admin")
def api_admin_summary():
    db = get_db()
    one = lambda q: db.execute(q).fetchone()[0]
    stats = {"total": one("SELECT COUNT(*) FROM food_listings"),
             "claimed": one("SELECT COUNT(*) FROM food_listings WHERE status='claimed'"),
             "completed": one("SELECT COUNT(*) FROM food_listings WHERE status='completed'"),
             "users": one("SELECT COUNT(*) FROM users WHERE role!='admin'")}
    per_day = {r[0]: r[1] for r in db.execute(
        "SELECT date(created_at), COUNT(*) FROM food_listings WHERE created_at >= date('now','-6 day') "
        "GROUP BY date(created_at)")}
    days = [(datetime.utcnow() - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(6, -1, -1)]
    chart = [{"label": d[5:], "count": per_day.get(d, 0)} for d in days]
    stats["reports"] = one("SELECT COUNT(*) FROM reports WHERE status='open'")
    users = [dict(r) for r in db.execute("SELECT id,name,email,role,city,verified FROM users ORDER BY id")]
    reports = [dict(r) for r in db.execute(
        "SELECT r.id,r.listing_id,f.item_name,ud.name AS donor_name,ur.name AS reporter_name,r.reason,r.created_at "
        "FROM reports r JOIN food_listings f ON f.id=r.listing_id JOIN users ud ON ud.id=f.donor_id "
        "JOIN users ur ON ur.id=r.reporter_id WHERE r.status='open' ORDER BY r.id DESC")]
    listings = [dict(r) for r in db.execute(
        "SELECT f.id,f.item_name,f.status,u.name AS donor_name FROM food_listings f "
        "JOIN users u ON u.id=f.donor_id ORDER BY f.id DESC")]
    messages = [dict(r) for r in db.execute("SELECT id,name,email,message,created_at FROM contact_messages ORDER BY id DESC LIMIT 50")]
    return jsonify(stats=stats, chart=chart, users=users, listings=listings, reports=reports, messages=messages)


@app.route("/api/admin/users/<int:uid>/verify", methods=["POST"])
@api_role("admin")
def api_admin_verify(uid):
    verified = 1 if body().get("verified") else 0
    db = get_db()
    if db.execute("UPDATE users SET verified=? WHERE id=? AND role='donor'", (verified, uid)).rowcount != 1:
        return jsonify(error="Only donors can be verified."), 404
    notify(db, uid, "✅ Your account is now verified!" if verified else "Your verified badge was removed.")
    db.commit()
    return jsonify(ok=True, verified=verified)


@app.route("/api/admin/messages/<int:mid>", methods=["DELETE"])
@api_role("admin")
def api_admin_delete_message(mid):
    db = get_db()
    db.execute("DELETE FROM contact_messages WHERE id=?", (mid,))
    db.commit()
    return jsonify(ok=True)


@app.route("/api/admin/reports/<int:rid>/dismiss", methods=["POST"])
@api_role("admin")
def api_admin_dismiss_report(rid):
    db = get_db()
    db.execute("UPDATE reports SET status='dismissed' WHERE id=?", (rid,))
    db.commit()
    return jsonify(ok=True)


@app.route("/api/admin/users/<int:uid>", methods=["DELETE"])
@api_role("admin")
def api_admin_delete_user(uid):
    db = get_db()
    if not db.execute("SELECT 1 FROM users WHERE id=? AND role!='admin'", (uid,)).fetchone():
        return jsonify(error="User not found."), 404
    for r in db.execute("SELECT id,photo FROM food_listings WHERE donor_id=?", (uid,)).fetchall():
        db.execute("DELETE FROM claims WHERE listing_id=?", (r["id"],))
        db.execute("DELETE FROM ratings WHERE listing_id=?", (r["id"],))
        db.execute("DELETE FROM reports WHERE listing_id=?", (r["id"],))
        delete_photo(r["photo"])
    db.execute("DELETE FROM food_listings WHERE donor_id=?", (uid,))
    db.execute("DELETE FROM claims WHERE receiver_id=?", (uid,))
    db.execute("DELETE FROM ratings WHERE receiver_id=?", (uid,))
    db.execute("DELETE FROM reports WHERE reporter_id=?", (uid,))
    db.execute("DELETE FROM notifications WHERE user_id=?", (uid,))
    db.execute("DELETE FROM users WHERE id=?", (uid,))
    db.commit()
    return jsonify(ok=True)


@app.route("/api/admin/listings/<int:lid>", methods=["DELETE"])
@api_role("admin")
def api_admin_delete_listing(lid):
    db = get_db()
    row = db.execute("SELECT photo FROM food_listings WHERE id=?", (lid,)).fetchone()
    if not row:
        return jsonify(error="Listing not found."), 404
    db.execute("DELETE FROM claims WHERE listing_id=?", (lid,))
    db.execute("DELETE FROM ratings WHERE listing_id=?", (lid,))
    db.execute("DELETE FROM reports WHERE listing_id=?", (lid,))
    db.execute("DELETE FROM food_listings WHERE id=?", (lid,))
    db.commit()
    delete_photo(row["photo"])
    return jsonify(ok=True)


@app.route("/api/admin/export/listings.csv")
@api_role("admin")
def api_admin_export():
    def safe(v):
        s = "" if v is None else str(v)
        return "'" + s if s[:1] in ("=", "+", "-", "@") else s
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["id", "item", "quantity", "category", "type", "status", "expiry", "donor", "address"])
    for r in get_db().execute("SELECT f.id,f.item_name,f.quantity,f.category,f.food_type,f.status,f.expiry_time,"
                              "u.name,f.pickup_address FROM food_listings f JOIN users u ON u.id=f.donor_id ORDER BY f.id"):
        w.writerow([safe(x) for x in r])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=food_rescue_listings.csv"})


init_db()  # also runs under gunicorn / PythonAnywhere

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    if os.environ.get("WERKZEUG_RUN_MAIN") != "true":      # only the first process chooses the port
        import socket
        for p in range(port, port + 20):                    # if 5000 is busy, try 5001, 5002 ...
            with socket.socket() as sock:
                if sock.connect_ex(("127.0.0.1", p)) != 0:
                    port = p
                    break
        os.environ["PORT"] = str(port)
        print("\n  Food Rescue is running.  Open this link in your browser:\n\n      http://127.0.0.1:%d\n" % port)
    app.run(port=port, debug=os.environ.get("FLASK_DEBUG", "1") == "1")
