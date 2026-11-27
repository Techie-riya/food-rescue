"""Demo data banane ke liye: python seed_data.py"""
import sqlite3
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash
import app

app.init_db()
db = sqlite3.connect(app.DB)
pw = generate_password_hash("demo123")

for n, e, r, c in [
    ("Taj Restaurant", "donor@demo.com", "donor", "Delhi"),
    ("Sweet Bakery", "bakery@demo.com", "donor", "Mumbai"),
    ("Helping Hands NGO", "ngo@demo.com", "receiver", "Delhi"),
]:
    db.execute("INSERT OR IGNORE INTO users(name,email,password_hash,role,city) VALUES(?,?,?,?,?)",
               (n, e, pw, r, c))
db.execute("UPDATE users SET verified=1 WHERE email='donor@demo.com'")   # demo: Taj Restaurant is a verified donor
db.commit()

if db.execute("SELECT COUNT(*) FROM food_listings").fetchone()[0] == 0:
    donor = db.execute("SELECT id FROM users WHERE email='donor@demo.com'").fetchone()[0]
    bakery = db.execute("SELECT id FROM users WHERE email='bakery@demo.com'").fetchone()[0]
    now = datetime.now()
    items = [
        # donor, item, qty, address, expiry, category, type, desc, lat, lng, phone
        (donor, "Veg Biryani", "25 plates", "Connaught Place, New Delhi", now + timedelta(hours=3),
         "Cooked meal", "veg", "Freshly cooked, packed in boxes.", 28.6315, 77.2167, "9876500001"),
        (donor, "Dal Makhani + Roti", "15 plates", "Karol Bagh, New Delhi", now + timedelta(hours=1, minutes=30),
         "Cooked meal", "veg", "Dinner surplus from a wedding.", 28.6519, 77.1909, "9876500001"),
        (donor, "Chicken Curry", "10 plates", "Lajpat Nagar, New Delhi", now + timedelta(hours=2),
         "Cooked meal", "nonveg", "Please bring your own container.", 28.5677, 77.2433, "9876500001"),
        (bakery, "Bread & Buns", "40 pieces", "Bandra West, Mumbai", now + timedelta(hours=6),
         "Bakery", "veg", "Baked this morning.", 19.0596, 72.8295, "9876500002"),
        (bakery, "Pastries", "20 pieces", "Colaba, Mumbai", now + timedelta(hours=2),
         "Bakery", "veg", "Eggless pastries.", 18.9067, 72.8147, "9876500002"),
    ]
    for d, i, q, a, e, cat, t, desc, lat, lng, ph in items:
        db.execute("INSERT INTO food_listings(donor_id,item_name,quantity,pickup_address,expiry_time,"
                   "category,food_type,description,lat,lng,contact_phone) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                   (d, i, q, a, e.strftime("%Y-%m-%d %H:%M:%S"), cat, t, desc, lat, lng, ph))
    db.commit()
    # one completed + rated pickup, so donor ratings show up in the demo
    ngo = db.execute("SELECT id FROM users WHERE email='ngo@demo.com'").fetchone()[0]
    past = (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
    cur = db.execute("INSERT INTO food_listings(donor_id,item_name,quantity,pickup_address,expiry_time,status,category,food_type,"
                     "description,lat,lng,contact_phone) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                     (donor, "Paneer Wraps", "30 pieces", "Saket, New Delhi", past, "completed", "Packaged", "veg",
                      "Picked up yesterday.", 28.5245, 77.2066, "9876500001"))
    db.execute("INSERT INTO claims(listing_id,receiver_id,otp) VALUES(?,?,?)", (cur.lastrowid, ngo, "4821"))
    db.execute("INSERT INTO ratings(listing_id,donor_id,receiver_id,stars,comment) VALUES(?,?,?,?,?)",
               (cur.lastrowid, donor, ngo, 5, "Fresh and on time!"))
    # safety info: allergens and when the food was prepared
    for name, allergens, hours in [("Veg Biryani", "dairy", 1), ("Dal Makhani + Roti", "dairy,gluten", 2),
                                   ("Pastries", "gluten,egg,dairy", 3), ("Bread & Buns", "gluten", 4)]:
        db.execute("UPDATE food_listings SET allergens=?, made_at=? WHERE item_name=?",
                   (allergens, (now - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S"), name))
    db.commit()
db.close()
print("Done! Demo logins (password: demo123):")
print("  Donor    : donor@demo.com")
print("  Receiver : ngo@demo.com")
print("  Admin    : admin@food.com / admin123")
