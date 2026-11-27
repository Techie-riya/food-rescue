/* =====================================================================
   common.js  -  code that is used by EVERY page
   It does these jobs:
     1. small helper functions ($, esc, api, toast)
     2. builds the top menu bar (header) and the footer
     3. India map + live location helpers
   Every page file (home.js, available.js ...) starts by calling startPage().
   ===================================================================== */

let CSRF = "";   // secret token. It is sent with every POST / PUT / DELETE (see app.py: csrf_protect)
let ME = null;   // the logged-in user, for example {id, name, role, ...}. It is null when nobody is logged in.

/* ---------------------------------------------------------------------
   1. SMALL HELPERS
   --------------------------------------------------------------------- */
function $(selector)  { return document.querySelector(selector); }          // find ONE element
function $$(selector) { return Array.from(document.querySelectorAll(selector)); }   // find ALL elements

// esc() makes text safe before we put it inside HTML. Always use it for text typed by users.
function esc(text) {
  if (text === null || text === undefined) return "";
  return String(text).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

// api() talks to the Python server and gives back the answer as an object.
// Example:  const data = await api("/api/stats");
// If the server says "error", api() throws an Error with a readable message.
async function api(url, options) {
  options = options || {};
  const settings = { method: options.method || "GET", headers: {}, credentials: "same-origin" };
  if (settings.method !== "GET") settings.headers["X-CSRF-Token"] = CSRF;
  if (options.json !== undefined) {                  // send JSON data
    settings.headers["Content-Type"] = "application/json";
    settings.body = JSON.stringify(options.json);
  }
  if (options.form) settings.body = options.form;   // send a form with a file (photo upload)
  const response = await fetch(url, settings);
  let data = {};
  try { data = await response.json(); } catch (error) { /* the answer was not JSON */ }
  if (!response.ok) throw new Error(data.error || "Something went wrong. Please try again.");
  return data;
}

// toast() shows a small message box in the top-right corner.  type: "success", "error" or "info"
function toast(message, type) {
  const box = document.createElement("div");
  box.className = "toast " + (type || "info");
  box.textContent = message;
  $("#toasts").appendChild(box);
  setTimeout(function () { box.remove(); }, 4500);
}

/* ---------------------------------------------------------------------
   2. DATES AND COUNTDOWN
   --------------------------------------------------------------------- */
function parseDate(text) { return new Date(text.replace(" ", "T")); }     // "2026-11-21 10:30:00" -> Date

function timeLeftText(milliseconds) {
  if (milliseconds <= 0) return "Expired";
  const hours = Math.floor(milliseconds / 3600000);
  const minutes = Math.floor((milliseconds % 3600000) / 60000);
  const seconds = Math.floor((milliseconds % 60000) / 1000);
  return (hours ? hours + "h " : "") + minutes + "m " + seconds + "s left";
}

// Every element like <b class="countdown" data-expiry="2026-11-21 10:30:00"></b> gets a live timer.
function startCountdowns() {
  function update() {
    $$(".countdown").forEach(function (element) {
      element.textContent = timeLeftText(parseDate(element.dataset.expiry) - new Date());
    });
  }
  update();
  setInterval(update, 1000);
}

/* ---------------------------------------------------------------------
   3. TOP MENU BAR (header) and FOOTER
   The header is "position: fixed" in style.css, so it stays at the top while the page scrolls.
   --------------------------------------------------------------------- */
const ICON_USER = '<svg viewBox="0 0 24 24"><circle cx="12" cy="8" r="4.5"/><path d="M3.5 21c0-4.700 3.800-8 8.500-8s8.500 3.300 8.500 8z"/></svg>';

function isActive(href) {                                   // is this menu link the page we are on?
  if (href === "/") return location.pathname === "/" && location.hash === "";
  if (href.startsWith("/#")) return location.pathname === "/" && location.hash === href.slice(1);
  return location.pathname === href.split("?")[0];
}

function renderHeader(data) {
  const user = data.user;
  const links = [{ text: "Home", href: "/" }, { text: "About", href: "/#about" }];
  if (!user)                    links.push({ text: "Donate Food", href: "/register?role=donor" }, { text: "Find Food", href: "/login" });
  if (user && user.role === "donor")    links.push({ text: "Donate Food", href: "/donor/add" });
  if (user && user.role === "receiver") links.push({ text: "Find Food", href: "/available" });
  if (user && user.role === "admin")    links.push({ text: "Admin", href: "/admin" });
  links.push({ text: "Contact", href: "/#contact" });

  let menu = "";
  links.forEach(function (link) {
    menu += '<a href="' + link.href + '"' + (isActive(link.href) ? ' class="active"' : "") + ">" + link.text + "</a>";
  });

  let right = '<a class="login-btn" href="/login">' + ICON_USER + " Login</a>";
  if (user) {
    right = '<a class="bell" href="/notifications" title="Notifications">🔔' + (data.unread ? "<b>" + data.unread + "</b>" : "") + "</a>" +
            '<a class="user-btn" href="/dashboard" title="My dashboard">' + ICON_USER + esc(user.name.split(" ")[0]) + "</a>" +
            '<button class="logout-btn" id="logoutBtn" type="button">Logout</button>';
  }

  $("#header").innerHTML =
    '<a class="logo" href="/"><img src="/static/images/logo.svg" alt="">Food <span>Rescue</span></a>' +
    '<nav class="nav" id="nav">' + menu + "</nav>" +
    '<div class="header-right">' + right + '<button class="menu-button" id="menuBtn" type="button" aria-label="Menu">☰</button></div>';

  $("#menuBtn").addEventListener("click", function () { $("#nav").classList.toggle("open"); });
  const logout = $("#logoutBtn");
  if (logout) logout.addEventListener("click", async function () {
    try { await api("/api/logout", { method: "POST" }); } catch (error) { /* ignore */ }
    location.href = "/";
  });
  // when you click About / Contact (same page), move the highlighted menu item
  window.addEventListener("hashchange", function () {
    $$("#nav a").forEach(function (a) { a.classList.toggle("active", isActive(a.getAttribute("href"))); });
  });
}

function renderFooter() {
  const facebook  = '<svg viewBox="0 0 24 24"><path d="M14 8h3V4h-3c-2.800 0-5 2.200-5 5v2H6v4h3v7h4v-7h3l1-4h-4V9c0-.6.400-1 1-1z"/></svg>';
  const instagram = '<svg viewBox="0 0 24 24"><path d="M7 3h10a4 4 0 0 1 4 4v10a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4V7a4 4 0 0 1 4-4zm0 2a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2H7zm5 3a4 4 0 1 1 0 8 4 4 0 0 1 0-8zm0 2a2 2 0 1 0 0 4 2 2 0 0 0 0-4zm5.500-3.500a1 1 0 1 1 0 2 1 1 0 0 1 0-2z"/></svg>';
  const youtube   = '<svg viewBox="0 0 24 24"><path d="M21.600 7.200a2.500 2.500 0 0 0-1.800-1.800C18.200 5 12 5 12 5s-6.200 0-7.800.4A2.500 2.500 0 0 0 2.400 7.200C2 8.800 2 12 2 12s0 3.200.4 4.800a2.500 2.500 0 0 0 1.800 1.800C5.800 19 12 19 12 19s6.200 0 7.800-.4a2.500 2.500 0 0 0 1.800-1.800c.4-1.600.4-4.800.4-4.800s0-3.200-.4-4.800zM10 15V9l5.200 3L10 15z"/></svg>';
  $("#footer").innerHTML =
    '<div class="footer-inner">' +
      '<a class="logo" href="/"><img src="/static/images/logo.svg" alt="">Food <span>Rescue</span></a>' +
      '<div class="footer-slogan">Together for a Hunger-Free World 💚</div>' +
      '<div class="social"><a href="#" aria-label="Facebook">' + facebook + '</a><a href="#" aria-label="Instagram">' + instagram + '</a><a href="#" aria-label="YouTube">' + youtube + "</a></div>" +
      '<a class="footer-contact" href="/#contact">Contact Us</a>' +
    "</div>" +
    '<div class="footer-bottom">Made with ❤️ in India · Map data © OpenStreetMap contributors</div>';
}

/* The Show / Hide buttons next to password boxes.  Show = see the password.  Hide = hide it. */
function setupPasswordButtons() {
  $$(".show-hide").forEach(function (box) {
    const input = box.parentElement.querySelector("input");
    box.querySelectorAll("button").forEach(function (button) {
      button.addEventListener("click", function () {
        input.type = button.dataset.show === "yes" ? "text" : "password";
        box.querySelectorAll("button").forEach(function (b) { b.classList.toggle("on", b === button); });
      });
    });
  });
}

// A list of Indian cities, so the "City" boxes can suggest names while you type.
function addCityList() {
  const cities = ["Delhi", "Mumbai", "Bengaluru", "Hyderabad", "Chennai", "Kolkata", "Pune", "Ahmedabad", "Jaipur", "Lucknow", "Kanpur", "Nagpur",
    "Indore", "Bhopal", "Patna", "Vadodara", "Surat", "Ludhiana", "Agra", "Nashik", "Varanasi", "Meerut", "Ranchi", "Raipur", "Guwahati",
    "Chandigarh", "Coimbatore", "Kochi", "Thiruvananthapuram", "Visakhapatnam", "Bhubaneswar", "Dehradun", "Noida", "Gurugram", "Ghaziabad",
    "Faridabad", "Amritsar", "Jodhpur", "Udaipur", "Mysuru", "Madurai", "Prayagraj", "Gwalior", "Jabalpur", "Srinagar", "Shimla", "Goa"];
  const list = document.createElement("datalist");
  list.id = "cities";
  list.innerHTML = cities.map(function (c) { return '<option value="' + c + '">'; }).join("");
  document.body.appendChild(list);
}

/* startPage() is the FIRST thing every page calls.
   allowedRoles (optional): for example ["donor"]. Other people are sent to the login page.  */
async function startPage(allowedRoles) {
  let data;
  try {
    data = await api("/api/me");
  } catch (error) {
    toast("Cannot reach the server. Is  python app.py  running?", "error");
    return null;
  }
  CSRF = data.csrf;
  ME = data.user;
  if (allowedRoles && (!ME || !allowedRoles.includes(ME.role))) {
    location.href = ME ? "/dashboard" : "/login";
    return null;
  }
  renderHeader(data);
  renderFooter();
  setupPasswordButtons();
  addCityList();
  startCountdowns();
  return data;
}

/* ---------------------------------------------------------------------
   4. FOOD HELPERS (used on several pages)
   --------------------------------------------------------------------- */
function foodEmoji(category) {
  return { "Cooked meal": "🍛", "Bakery": "🥖", "Fruits & Veg": "🥗", "Packaged": "📦" }[category] || "🍽️";
}
function foodClass(category) {
  return { "Bakery": "cat-bakery", "Fruits & Veg": "cat-fruits", "Packaged": "cat-packaged", "Other": "cat-other" }[category] || "";
}
function starsText(number) {
  const full = Math.round(number);
  return "★".repeat(full) + "☆".repeat(5 - full);
}
function verifiedMark(isVerified) {
  return isVerified ? ' <span title="Verified donor">✅</span>' : "";
}
// "Made 2 hr ago" and the allergen labels, as HTML
function safetyHtml(food) {
  let html = "";
  if (food.made_at) {
    const hours = Math.max(0, Math.floor((new Date() - parseDate(food.made_at)) / 3600000));
    html += '<p class="muted small">🕒 ' + (hours < 1 ? "Made less than 1 hr ago" : "Made " + hours + " hr ago") + "</p>";
  }
  if (food.allergens) {
    const names = { nuts: "Nuts", dairy: "Dairy", gluten: "Gluten", egg: "Egg", soy: "Soy" };
    html += '<p class="small">⚠️ ' + food.allergens.split(",").map(function (a) { return '<span class="allergen">' + (names[a] || esc(a)) + "</span>"; }).join("") + "</p>";
  }
  return html;
}

/* ---------------------------------------------------------------------
   5. INDIA MAP AND LIVE LOCATION  (uses the Leaflet library + OpenStreetMap)
   --------------------------------------------------------------------- */
const INDIA_BOUNDS = [[5.5, 67.5], [37.8, 98.5]];             // the map cannot be moved outside this box
function inIndia(lat, lng) { return lat >= 6 && lat <= 37.6 && lng >= 68 && lng <= 97.6; }

// distance between two points in kilometres
function distanceKm(lat1, lng1, lat2, lng2) {
  const rad = function (x) { return (x * Math.PI) / 180; };
  const a = Math.sin(rad(lat2 - lat1) / 2) ** 2 + Math.cos(rad(lat1)) * Math.cos(rad(lat2)) * Math.sin(rad(lng2 - lng1) / 2) ** 2;
  return 6371 * 2 * Math.asin(Math.sqrt(a));
}

// createMap("homeMap") puts an India-only map inside <div id="homeMap">
function createMap(id) {
  const element = document.getElementById(id);
  if (!element) return null;
  if (typeof L === "undefined") {                          // Leaflet did not load (no internet)
    element.innerHTML = '<p class="empty">🗺️ The map could not load. Please check your internet connection.</p>';
    return null;
  }
  const map = L.map(id, { minZoom: 4, maxBounds: INDIA_BOUNDS, maxBoundsViscosity: 1 }).setView([22.9, 79.0], 5);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { minZoom: 4, maxZoom: 18, attribution: "© OpenStreetMap contributors" }).addTo(map);
  return map;
}

function pinIcon() {
  return L.divIcon({ className: "", html: '<div class="map-pin"><span>🍲</span></div>', iconSize: [34, 34], iconAnchor: [17, 34], popupAnchor: [0, -30] });
}

// addFoodPins(map, points): one green pin for each food. points = [{id, name, qty, donor, lat, lng}]
function addFoodPins(map, points) {
  if (!map) return;
  const spots = [];
  points.forEach(function (point) {
    if (point.lat === null || point.lat === undefined) return;
    const popup = "<b>" + esc(point.name) + "</b><br>" + esc(point.qty) + " · " + esc(point.donor) +
                  (document.getElementById("food-" + point.id) ? '<br><a href="#food-' + point.id + '">View card</a>' : "");
    L.marker([point.lat, point.lng], { icon: pinIcon() }).addTo(map).bindPopup(popup);
    spots.push([point.lat, point.lng]);
  });
  if (spots.length === 1) map.setView(spots[0], 12);
  else if (spots.length > 1) map.fitBounds(spots, { padding: [40, 40], maxZoom: 12 });
}

/* setupLiveButton(map, onMove)
   Connects the button  <button id="liveBtn">  and the text  <span id="liveStatus">.
   Press once = start LIVE location (the blue dot follows you). Press again = stop.
   onMove(lat, lng) is called every time your position changes (optional).  */
function setupLiveButton(map, onMove) {
  const button = $("#liveBtn"), status = $("#liveStatus");
  if (!button) return;
  if (!map) { button.hidden = true; return; }
  let watchId = null, dot = null, circle = null, firstTime = true;

  function stop() {
    if (watchId !== null) navigator.geolocation.clearWatch(watchId);
    watchId = null; firstTime = true;
    if (dot) { dot.remove(); dot = null; }
    if (circle) { circle.remove(); circle = null; }
    button.textContent = "📍 Show my live location";
  }

  button.addEventListener("click", function () {
    if (watchId !== null) { stop(); status.textContent = "Live location stopped."; return; }
    if (!navigator.geolocation) { status.textContent = "Your browser does not support location."; return; }
    status.textContent = "Finding your location... please press Allow if the browser asks.";
    button.textContent = "⏹ Stop live location";
    watchId = navigator.geolocation.watchPosition(      // watchPosition = keeps updating while you move
      function (position) {
        const lat = position.coords.latitude, lng = position.coords.longitude;
        if (!inIndia(lat, lng)) { status.textContent = "You seem to be outside India. This map shows India only."; return; }
        if (!dot) {
          dot = L.marker([lat, lng], { icon: L.divIcon({ className: "", html: '<div class="you-dot"></div>', iconSize: [18, 18] }) }).addTo(map).bindPopup("You are here");
          circle = L.circle([lat, lng], { radius: position.coords.accuracy, color: "#1e6fd9", weight: 1, fillOpacity: 0.08 }).addTo(map);
        } else {
          dot.setLatLng([lat, lng]); circle.setLatLng([lat, lng]); circle.setRadius(position.coords.accuracy);
        }
        if (firstTime) { map.setView([lat, lng], 13); firstTime = false; }
        status.textContent = "✅ Live location is ON (accuracy about " + Math.round(position.coords.accuracy) + " m)";
        if (onMove) onMove(lat, lng);
      },
      function (error) {
        status.textContent = error.code === 1 ? "Location permission was denied. Please allow location in your browser settings." : "Could not get your location. Please try again.";
        stop();
      },
      { enableHighAccuracy: true, maximumAge: 5000, timeout: 20000 }
    );
  });
}
