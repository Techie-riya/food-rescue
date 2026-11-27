"""Automated tests for Food Rescue.  Run with:  python -m unittest -v   (or: pytest -q)"""
import io
import os
import sys
import tempfile
import unittest

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_PATH"] = os.path.join(_tmp, "test.db")      # tests never touch the real database
os.environ["UPLOAD_DIR"] = os.path.join(_tmp, "uploads")
os.makedirs(os.environ["UPLOAD_DIR"], exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app as appmod  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


class Client:
    """Small helper: keeps the session and sends the CSRF token like the browser does."""
    def __init__(self):
        self.c = appmod.app.test_client()

    def token(self):
        return self.c.get("/api/me").get_json()["csrf"]

    def call(self, method, url, **kw):
        headers = kw.pop("headers", {})
        headers["X-CSRF-Token"] = self.token()
        return getattr(self.c, method)(url, headers=headers, **kw)

    def post(self, url, json=None, **kw):
        return self.call("post", url, json=json, **kw)

    def get(self, url):
        return self.call("get", url)

    def login(self, email, pw="demo123"):
        return self.post("/api/login", {"email": email, "password": pw})

    def logout(self):
        return self.post("/api/logout")


def listing_form(**over):
    d = {"item_name": "Veg Biryani", "quantity": "10 plates", "pickup_address": "CP, Delhi",
         "expiry_time": "2099-01-01T10:00", "category": "Cooked meal", "food_type": "veg",
         "lat": "28.63", "lng": "77.21", "contact_phone": "9876543210"}
    d.update(over)
    return d


class AppTests(unittest.TestCase):
    def setUp(self):
        if os.path.exists(appmod.DB):
            os.remove(appmod.DB)
        appmod.init_db()
        self.anon = Client()
        for name, email, role in [("Taj", "donor@t.com", "donor"), ("Bakery", "donor2@t.com", "donor"),
                                  ("NGO One", "r1@t.com", "receiver"), ("NGO Two", "r2@t.com", "receiver")]:
            self.assertEqual(self.anon.post("/api/register", {"name": name, "email": email, "password": "demo123",
                                                              "role": role, "city": "Delhi"}).status_code, 201)
        self.donor, self.r1, self.r2, self.admin = Client(), Client(), Client(), Client()
        self.donor.login("donor@t.com"); self.r1.login("r1@t.com"); self.r2.login("r2@t.com")
        self.admin.login("admin@food.com", "admin123")

    def add_listing(self, client=None, **over):
        data = listing_form(**over)
        r = (client or self.donor).post("/api/listings", data=data, content_type="multipart/form-data")
        self.assertEqual(r.status_code, 201, r.get_json())
        return r.get_json()["id"]

    # ---------- accounts and security ----------
    def test_register_validation_and_duplicate(self):
        self.assertEqual(self.anon.post("/api/register", {"name": "X", "email": "donor@t.com", "password": "demo123",
                                                          "role": "donor", "city": "Delhi"}).status_code, 409)
        self.assertEqual(self.anon.post("/api/register", {"name": "X", "email": "n@t.com", "password": "123",
                                                          "role": "donor", "city": "Delhi"}).status_code, 400)

    def test_login_wrong_password(self):
        self.assertEqual(Client().login("donor@t.com", "wrongpw").status_code, 401)

    def test_csrf_required(self):
        self.assertEqual(appmod.app.test_client().post("/api/login", json={}).status_code, 400)

    def test_roles_are_enforced(self):
        self.assertEqual(self.anon.get("/api/available").status_code, 401)
        self.assertEqual(self.r1.post("/api/listings", data=listing_form(), content_type="multipart/form-data").status_code, 403)
        self.assertEqual(self.donor.get("/api/available").status_code, 403)
        self.assertEqual(self.donor.get("/api/admin/summary").status_code, 403)
        self.assertEqual(self.r1.c.get("/donor").status_code, 302)          # page redirects to another page

    # ---------- listings ----------
    def test_india_coordinates_only(self):
        lid = self.add_listing(lat="51.5", lng="-0.12")                       # London is outside India
        listing = self.donor.get(f"/api/listings/{lid}").get_json()["listing"]
        self.assertIsNone(listing["lat"])

    def test_photo_validation(self):
        bad = listing_form(photo=(io.BytesIO(b"not an image"), "x.png"))
        self.assertEqual(self.donor.post("/api/listings", data=bad, content_type="multipart/form-data").status_code, 400)
        good = listing_form(photo=(io.BytesIO(PNG), "x.png"))
        self.assertEqual(self.donor.post("/api/listings", data=good, content_type="multipart/form-data").status_code, 201)

    def test_allergens_and_prepared_time(self):
        lid = self.add_listing(allergens=["nuts", "dairy", "bogus"], made_at="2020-01-01T10:00")
        listing = self.donor.get(f"/api/listings/{lid}").get_json()["listing"]
        self.assertEqual(listing["allergens"], "nuts,dairy")
        bad = listing_form(made_at="2099-01-01T10:00")
        self.assertEqual(self.donor.post("/api/listings", data=bad, content_type="multipart/form-data").status_code, 400)

    def test_edit_and_delete_only_when_available(self):
        lid = self.add_listing()
        self.assertEqual(self.donor.call("put", f"/api/listings/{lid}", data=listing_form(item_name="Edited"),
                                         content_type="multipart/form-data").status_code, 200)
        self.r1.post(f"/api/claim/{lid}")
        self.assertEqual(self.donor.call("put", f"/api/listings/{lid}", data=listing_form(),
                                         content_type="multipart/form-data").status_code, 409)
        self.assertEqual(self.donor.call("delete", f"/api/listings/{lid}").status_code, 404)

    # ---------- browsing: filters + pagination ----------
    def test_pagination_and_filters(self):
        for i in range(15):
            self.add_listing(item_name=f"Item {i}", category="Bakery" if i % 3 == 0 else "Cooked meal",
                             food_type="nonveg" if i % 5 == 0 else "veg")
        p1 = self.r1.get("/api/available?page=1&limit=12").get_json()
        p2 = self.r1.get("/api/available?page=2&limit=12").get_json()
        self.assertEqual((len(p1["listings"]), p1["total"], p1["has_more"]), (12, 15, True))
        self.assertEqual((len(p2["listings"]), p2["has_more"]), (3, False))
        self.assertEqual(self.r1.get("/api/available?category=bakery&limit=50").get_json()["total"], 5)
        self.assertEqual(self.r1.get("/api/available?type=nonveg&limit=50").get_json()["total"], 3)
        self.assertEqual(self.r1.get("/api/available?q=item 7&limit=50").get_json()["total"], 1)

    def test_expired_food_is_hidden(self):
        lid = self.add_listing()
        import sqlite3
        con = sqlite3.connect(appmod.DB)
        con.execute("UPDATE food_listings SET expiry_time='2000-01-01 10:00:00' WHERE id=?", (lid,))
        con.commit(); con.close()
        self.assertEqual(self.r1.get("/api/available").get_json()["total"], 0)

    # ---------- claim, OTP, cancel ----------
    def test_double_claim_is_blocked(self):
        lid = self.add_listing()
        self.assertEqual(self.r1.post(f"/api/claim/{lid}").status_code, 200)
        self.assertEqual(self.r2.post(f"/api/claim/{lid}").status_code, 409)

    def test_pickup_otp_flow(self):
        lid = self.add_listing()
        self.r1.post(f"/api/claim/{lid}")
        claim = self.r1.get("/api/my-claims").get_json()["claims"][0]
        self.assertRegex(claim["otp"], r"^\d{4}$")
        wrong = "0000" if claim["otp"] != "0000" else "1111"
        self.assertEqual(self.donor.post(f"/api/listings/{lid}/complete", {"otp": wrong}).status_code, 400)
        self.assertEqual(self.donor.post(f"/api/listings/{lid}/complete", {}).status_code, 400)
        self.assertEqual(self.donor.post(f"/api/listings/{lid}/complete", {"otp": claim["otp"]}).status_code, 200)
        self.assertIsNone(self.r1.get("/api/my-claims").get_json()["claims"][0]["otp"])   # hidden once completed

    def test_cancel_claim_makes_food_available_again(self):
        lid = self.add_listing()
        self.r1.post(f"/api/claim/{lid}")
        self.assertEqual(self.r2.post(f"/api/claim/{lid}/cancel").status_code, 404)       # only the claimer can cancel
        self.assertEqual(self.r1.post(f"/api/claim/{lid}/cancel").status_code, 200)
        self.assertEqual(self.r2.post(f"/api/claim/{lid}").status_code, 200)

    # ---------- ratings, notifications ----------
    def test_rating_rules(self):
        lid = self.add_listing()
        self.r1.post(f"/api/claim/{lid}")
        self.assertEqual(self.r1.post(f"/api/rate/{lid}", {"stars": 5}).status_code, 400)   # not completed yet
        otp = self.r1.get("/api/my-claims").get_json()["claims"][0]["otp"]
        self.donor.post(f"/api/listings/{lid}/complete", {"otp": otp})
        self.assertEqual(self.r1.post(f"/api/rate/{lid}", {"stars": 9}).status_code, 400)
        self.assertEqual(self.r1.post(f"/api/rate/{lid}", {"stars": 4}).status_code, 200)
        self.assertEqual(self.r1.post(f"/api/rate/{lid}", {"stars": 4}).status_code, 409)   # only once
        self.add_listing()
        item = self.r2.get("/api/available").get_json()["listings"][0]
        self.assertEqual(item["donor_rating"], 4.0)

    def test_notifications_created(self):
        lid = self.add_listing()
        self.r1.post(f"/api/claim/{lid}")
        notes = self.donor.get("/api/notifications").get_json()
        self.assertGreaterEqual(notes["unread"], 1)
        self.donor.post("/api/notifications/read")
        self.assertEqual(self.donor.get("/api/notifications").get_json()["unread"], 0)

    def test_new_listing_notifies_receivers_in_same_city(self):
        self.add_listing()
        self.assertGreaterEqual(self.r1.get("/api/notifications").get_json()["unread"], 1)

    # ---------- verified donors, reports ----------
    def test_verified_badge(self):
        donor_id = self.donor.get("/api/me").get_json()["user"]["id"]
        self.add_listing()
        self.assertEqual(self.r1.get("/api/available").get_json()["listings"][0]["donor_verified"], 0)
        self.assertEqual(self.r1.post(f"/api/admin/users/{donor_id}/verify", {"verified": True}).status_code, 403)
        self.assertEqual(self.admin.post(f"/api/admin/users/{donor_id}/verify", {"verified": True}).status_code, 200)
        self.assertEqual(self.r1.get("/api/available").get_json()["listings"][0]["donor_verified"], 1)

    def test_report_flow(self):
        lid = self.add_listing()
        self.assertEqual(self.r1.post(f"/api/report/{lid}", {"reason": "x"}).status_code, 400)
        self.assertEqual(self.r1.post(f"/api/report/{lid}", {"reason": "Looks spoiled"}).status_code, 200)
        self.assertEqual(self.r1.post(f"/api/report/{lid}", {"reason": "Again"}).status_code, 409)
        reports = self.admin.get("/api/admin/summary").get_json()["reports"]
        self.assertEqual(len(reports), 1)
        self.assertEqual(self.admin.post(f"/api/admin/reports/{reports[0]['id']}/dismiss").status_code, 200)
        self.assertEqual(self.admin.get("/api/admin/summary").get_json()["reports"], [])

    # ---------- forgot / reset password ----------
    def test_password_reset_flow(self):
        sent = []
        original = appmod.send_email
        appmod.send_email = lambda to, subject, text: sent.append(text) or True
        try:
            self.assertEqual(self.anon.post("/api/forgot", {"email": "nobody@t.com"}).status_code, 200)
            self.assertEqual(sent, [])                                          # unknown email: nothing is sent, same answer
            self.assertEqual(self.anon.post("/api/forgot", {"email": "r1@t.com"}).status_code, 200)
        finally:
            appmod.send_email = original
        token = sent[0].split("token=")[1].split()[0]
        self.assertEqual(self.anon.post("/api/reset", {"token": "wrong", "password": "newpass1"}).status_code, 400)
        self.assertEqual(self.anon.post("/api/reset", {"token": token, "password": "newpass1"}).status_code, 200)
        self.assertEqual(Client().login("r1@t.com", "newpass1").status_code, 200)
        self.assertEqual(self.anon.post("/api/reset", {"token": token, "password": "newpass2"}).status_code, 400)  # single use

    def test_expired_reset_token(self):
        sent = []
        original = appmod.send_email
        appmod.send_email = lambda to, subject, text: sent.append(text) or True
        try:
            self.anon.post("/api/forgot", {"email": "r1@t.com"})
        finally:
            appmod.send_email = original
        import sqlite3
        con = sqlite3.connect(appmod.DB)
        con.execute("UPDATE password_resets SET expires_at='2000-01-01 00:00:00'")
        con.commit(); con.close()
        token = sent[0].split("token=")[1].split()[0]
        self.assertEqual(self.anon.post("/api/reset", {"token": token, "password": "newpass1"}).status_code, 400)

    # ---------- admin ----------
    def test_admin_summary_and_csv(self):
        self.add_listing()
        summary = self.admin.get("/api/admin/summary").get_json()
        self.assertEqual(summary["stats"]["total"], 1)
        self.assertEqual(self.admin.get("/api/admin/export/listings.csv").mimetype, "text/csv")

    def test_contact_form(self):
        self.assertEqual(self.anon.post("/api/contact", {"name": "A", "email": "bad", "message": "hi"}).status_code, 400)
        self.assertEqual(self.anon.post("/api/contact", {"name": "Asha", "email": "a@t.com", "message": "Hello team!"}).status_code, 200)
        messages = self.admin.get("/api/admin/summary").get_json()["messages"]
        self.assertEqual(messages[0]["name"], "Asha")
        self.assertEqual(self.admin.call("delete", f"/api/admin/messages/{messages[0]['id']}").status_code, 200)

    def test_pages_open(self):
        c = appmod.app.test_client()
        for url in ["/", "/login", "/register", "/forgot", "/reset"]:
            self.assertEqual(c.get(url).status_code, 200, url)
        self.assertEqual(c.get("/notifications").status_code, 302)          # needs login
        self.assertEqual(c.get("/nope").status_code, 404)
        self.assertNotIn(b"{{", c.get("/").data)                            # no template syntax anywhere


if __name__ == "__main__":
    unittest.main()
