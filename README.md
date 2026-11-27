# 🍲 Food Rescue - Reduce Food Waste, Feed the Needy

A website where restaurants, hotels and shops (**donors**) share extra food, and NGOs or people in need (**receivers**) find it on an **India map**, claim it and pick it up before it expires.

**Made with:** Python (Flask) + SQLite + plain HTML, CSS and JavaScript. **No Jinja / no template engine.**

## ▶ How to run (easiest way)
- **Windows:** double-click **`run.bat`**. It installs everything, adds demo data, starts the site and opens the browser.
- **Mac / Linux:** run `sh run.sh`
- **Manual:**
  ```
  python -m venv venv
  venv\Scripts\activate          (Mac/Linux: source venv/bin/activate)
  pip install -r requirements.txt
  python seed_data.py            (optional demo data)
  python app.py
  ```
  Then open the link shown in the black window (usually http://127.0.0.1:5000).

> Do not double-click the .html files. The pages need the Python server to be running.

## Demo logins
| Role | Email | Password |
|---|---|---|
| Admin | admin@food.com | admin123 |
| Donor | donor@demo.com | demo123 |
| Receiver | ngo@demo.com | demo123 |

## 📖 How the code is organised (easy guide)
```
app.py                 BACKEND. Database, login, security and all the /api/... URLs
seed_data.py           puts demo data in the database
run.bat / run.sh       one-click start
pages/                 one plain HTML file for each page (the structure of the page)
static/css/style.css   the look: colours, fonts, layout (colours are at the top)
static/js/common.js    shared code: menu bar, footer, India map, live location, helper functions
static/js/<page>.js    the code of ONE page (home.js, available.js, donor.js ...)
static/images/         logo and the hero photo
uploads/               photos uploaded by donors
tests/test_app.py      automated tests
```

**How a page works (example: Find Food)**
1. You open `/available`. `app.py` checks you are a receiver and sends `pages/available.html`.
2. `available.js` asks the server for data: `api("/api/available")`.
3. `app.py` reads the database and answers with JSON.
4. `available.js` turns the JSON into food cards on the page.

**Where to change things**
- Colours: top of `static/css/style.css` (`:root { --green: ... }`)
- Menu bar and footer: `renderHeader()` and `renderFooter()` in `static/js/common.js`
- Home page text: `pages/index.html`
- A new feature: add a function with a URL in `app.py`, then call it from a JS file with `api()`

## ✨ Features
- Light green design with a menu bar that stays fixed at the top
- India-only map, **live location** (blue dot follows you), distance and "nearest" sorting
- Donate food with photo, allergens, prepared time and a pin on the map
- Find food: search, filters, sorting, "Load more", WhatsApp share, report button
- **4-digit pickup code**: the donor needs the receiver's code to mark food as picked up
- Verified donor badge (given by admin), ratings, notifications
- Forgot / reset password, profile page, contact form
- Admin panel: numbers, 7-day chart, reports, messages, verify donors, CSV download
- Security: hashed passwords, CSRF token, role checks, safe photo upload

## 🧪 Tests
```
python -m unittest discover -s tests -v
```

## ⚙️ Optional settings (environment variables)
| Name | What it does |
|---|---|
| `SECRET_KEY` | long random text. **Set it before going live.** |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM` | to send real "forgot password" emails (without them the link is printed in the terminal) |
| `APP_URL` | your website address, used inside reset emails |

## 🚀 Deploy (free)
**PythonAnywhere (recommended: database and photos are kept)**
1. Create a free account, open a Bash console, `git clone <your-repo>`.
2. `cd food_rescue && python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt`
3. Web tab -> Add a new web app -> Flask -> point to `app.py` (object name `app`).
4. In the WSGI file set `os.environ["SECRET_KEY"] = "long random text"`.
5. Reload the web app.

**Render:** build `pip install -r requirements.txt`, start `gunicorn app:app`, set `SECRET_KEY` and `FLASK_DEBUG=0`. (Free plan storage is temporary: database and photos reset on redeploy.)

## 🔮 Ideas for later
PostgreSQL, cloud photo storage (Cloudinary), live chat between donor and receiver, volunteer delivery, Hindi language, installable phone app (PWA).
