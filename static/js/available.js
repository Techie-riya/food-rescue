/* available.js  -  "Find Food" page for receivers.
   Features: search, filters, sorting, "Load more" (pagination), India map, live location, claim, report. */

// What the person has chosen right now
let state = { category: "all", type: "all", search: "", sort: "soon" };
let foods = [];            // the food cards we have loaded
let page = 1;              // which page of results we are on (12 foods per page)
let total = 0;             // how many foods match in total
let hasMore = false;       // are there more pages?
let newestId = 0;          // newest food id (used for the "new food" banner)
let myPosition = null;     // your live location {lat, lng}, once you press the live button
let map = null;
let searchTimer = null;

// Build the HTML of ONE food card
function foodCardHtml(food) {
  const isVeg = food.food_type !== "nonveg";
  const picture = food.photo_url
    ? '<img src="' + esc(food.photo_url) + '" alt="">'
    : '<span class="big-emoji">' + foodEmoji(food.category) + "</span>";
  const rating = food.donor_rating ? ' <span class="stars" title="' + food.donor_rating_count + ' ratings">★ ' + food.donor_rating + "</span>" : "";
  const distance = food.distance !== undefined ? '<p class="muted small">📍 ' + food.distance.toFixed(1) + " km away</p>" : "";
  const share = "https://wa.me/?text=" + encodeURIComponent("Free food available: " + food.item_name + " (" + food.quantity + ") - " + location.origin + "/register");

  return '<div class="card food" id="food-' + food.id + '">' +
    '<div class="food-head ' + foodClass(food.category) + '">' + picture +
      '<span class="tag ' + (isVeg ? "veg" : "nonveg") + '">' + (isVeg ? "Veg" : "Non-veg") + "</span>" +
      '<span class="timer">⏳ <b class="countdown" data-expiry="' + esc(food.expiry_time) + '"></b></span>' +
    "</div>" +
    '<div class="food-body">' +
      "<h3>" + esc(food.item_name) + "</h3>" +
      "<p>📦 " + esc(food.quantity) + ' · <span class="muted small">' + esc(food.category) + "</span></p>" +
      "<p>🏪 " + esc(food.donor_name) + " (" + esc(food.donor_city) + ")" + verifiedMark(food.donor_verified) + rating + "</p>" +
      safetyHtml(food) +
      (food.description ? '<p class="muted small">💬 ' + esc(food.description) + "</p>" : "") +
      distance +
      '<div class="btn-row">' +
        '<button class="btn" type="button" data-action="claim" data-id="' + food.id + '">Claim</button>' +
        '<a class="btn btn-whatsapp" href="' + share + '" target="_blank" rel="noopener" title="Share on WhatsApp">📲</a>' +
      "</div>" +
      '<div class="right"><button class="link-button" type="button" data-action="report" data-id="' + food.id + '">Report</button></div>' +
    "</div></div>";
}

// Show all loaded foods on the page
function showFoods() {
  if (myPosition) {                                              // work out the distance of every food from you
    foods.forEach(function (f) { f.distance = f.lat === null ? undefined : distanceKm(myPosition.lat, myPosition.lng, f.lat, f.lng); });
  }
  const list = foods.slice();
  if (state.sort === "near") list.sort(function (a, b) { return (a.distance === undefined ? 1e9 : a.distance) - (b.distance === undefined ? 1e9 : b.distance); });

  $("#foodGrid").innerHTML = list.map(foodCardHtml).join("");
  const filtered = state.search || state.category !== "all" || state.type !== "all";
  $("#emptyMessage").hidden = list.length > 0;
  $("#emptyMessage").textContent = filtered ? "No food matches your filters." : "😕 No food is available right now. Please check again soon!";
  $("#moreBtn").hidden = !hasMore;
  $("#countInfo").textContent = list.length ? "Showing " + list.length + " of " + total : "";
}

// Ask the server for foods. reset = true means "start again from page 1".
async function loadFoods(reset) {
  page = reset ? 1 : page + 1;
  const near = state.sort === "near";           // "nearest" needs all foods at once, so we load up to 200
  const params = new URLSearchParams({
    page: near ? 1 : page, limit: near ? 200 : 12,
    q: state.search, category: state.category, type: state.type, sort: near ? "soon" : state.sort
  });
  const result = await api("/api/available?" + params);
  foods = reset || near ? result.listings : foods.concat(result.listings);
  total = result.total;
  hasMore = !near && result.has_more;
  newestId = result.newest_id;
  $("#newFoodBanner").hidden = true;
  showFoods();
}

async function claimFood(id) {
  if (!confirm("Claim this food? You will get a 4-digit pickup code.")) return;
  try {
    await api("/api/claim/" + id, { method: "POST" });
    toast("Claimed! Your pickup code is in My Claims.", "success");
    setTimeout(function () { location.href = "/my-claims"; }, 900);
  } catch (error) {
    toast(error.message, "error");
    loadFoods(true);
  }
}

async function reportFood(id) {
  const reason = prompt("Why are you reporting this food? (a short reason)");
  if (!reason) return;
  try {
    await api("/api/report/" + id, { method: "POST", json: { reason: reason } });
    toast("Thank you! The admin will check it.", "success");
  } catch (error) {
    toast(error.message, "error");
  }
}

async function main() {
  const data = await startPage(["receiver"]);
  if (!data) return;

  // map + live location. When you move, the distances are updated.
  map = createMap("foodMap");
  let lastShown = null;
  setupLiveButton(map, function (lat, lng) {
    myPosition = { lat: lat, lng: lng };
    if (!lastShown || distanceKm(lastShown.lat, lastShown.lng, lat, lng) > 0.05) { lastShown = myPosition; showFoods(); }   // redraw only if you moved 50 m
  });

  // clicks on the Claim / Report buttons inside the cards
  $("#foodGrid").addEventListener("click", function (event) {
    const button = event.target.closest("[data-action]");
    if (!button) return;
    if (button.dataset.action === "claim") claimFood(button.dataset.id);
    if (button.dataset.action === "report") reportFood(button.dataset.id);
  });

  // search box: wait 0.3 seconds after typing stops, then search
  $("#searchBox").addEventListener("input", function (event) {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(function () { state.search = event.target.value.trim(); loadFoods(true); }, 300);
  });

  // sorting
  $("#sortBox").addEventListener("change", function (event) {
    if (event.target.value === "near" && !myPosition) {
      toast("First press 'Show my live location' so we know where you are.", "info");
      event.target.value = state.sort;
      return;
    }
    state.sort = event.target.value;
    loadFoods(true);
  });

  // category chips and veg / non-veg chips
  $$("#chips .chip").forEach(function (chip) {
    chip.addEventListener("click", function () {
      $$('#chips .chip[data-kind="' + chip.dataset.kind + '"]').forEach(function (c) { c.classList.remove("active"); });
      chip.classList.add("active");
      state[chip.dataset.kind === "cat" ? "category" : "type"] = chip.dataset.value;
      loadFoods(true);
    });
  });

  $("#moreBtn").addEventListener("click", function () { loadFoods(false); });
  $("#refreshBtn").addEventListener("click", function () { loadFoods(true); });

  await loadFoods(true);
  try { addFoodPins(map, (await api("/api/map-points")).points); } catch (error) { /* ignore */ }

  // every 20 seconds, check if new food was posted
  setInterval(async function () {
    try {
      const result = await api("/api/available?limit=1&sort=new");
      if (result.newest_id > newestId) $("#newFoodBanner").hidden = false;
    } catch (error) { /* ignore */ }
  }, 20000);
}
main();
