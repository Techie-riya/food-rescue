/* claims.js  -  "My claims" page for receivers: pickup code, directions, cancel, rating */

let ratingChoice = {};     // the stars the person selected for each food: {foodId: 4}

function claimCardHtml(claim) {
  const picture = claim.photo_url ? '<img src="' + esc(claim.photo_url) + '" alt="">' : '<span class="big-emoji">' + foodEmoji(claim.category) + "</span>";
  let html = '<div class="card food"><div class="food-head ' + foodClass(claim.category) + '" style="height:92px">' + picture +
    '<span class="tag ' + claim.status + '">' + claim.status + "</span></div><div class=\"food-body\">" +
    "<h3>" + esc(claim.item_name) + "</h3>" +
    "<p>📦 " + esc(claim.quantity) + " · " + (claim.food_type === "nonveg" ? "🔴 Non-veg" : "🟢 Veg") + "</p>" +
    "<p>📍 " + esc(claim.pickup_address) + "</p>" +
    "<p>🏪 " + esc(claim.donor_name) + verifiedMark(claim.donor_verified) +
      (claim.contact_phone ? ' · 📞 <a href="tel:' + esc(claim.contact_phone) + '">' + esc(claim.contact_phone) + "</a>" : "") + "</p>" +
    safetyHtml(claim) +
    (claim.description ? '<p class="muted small">💬 ' + esc(claim.description) + "</p>" : "") +
    '<p>⏳ Pickup before ' + esc(claim.expiry_time) + ' (<b class="countdown" data-expiry="' + esc(claim.expiry_time) + '"></b>)</p>';

  // the 4-digit pickup code (only while the food is waiting to be picked up)
  if (claim.otp) {
    html += '<div class="otp-box"><div class="small muted">Your pickup code</div><div class="otp">' + esc(claim.otp) + '</div><div class="small muted">Show this code to the donor</div></div>';
  }

  html += '<div class="btn-row">';
  if (claim.lat !== null) html += '<a class="btn btn-small btn-outline" target="_blank" rel="noopener" href="https://www.google.com/maps/dir/?api=1&destination=' + claim.lat + "," + claim.lng + '">🧭 Directions</a>';
  if (claim.status === "claimed") html += '<button class="btn btn-small btn-danger" type="button" data-action="cancel" data-id="' + claim.id + '">Cancel claim</button>';
  html += "</div>";

  // rating: only after the food is completed
  if (claim.my_rating) {
    html += '<p class="stars">Your rating: ' + starsText(claim.my_rating) + "</p>";
  } else if (claim.status === "completed") {
    html += '<div class="rate-box"><b>Rate this donor</b><div class="star-pick" data-food="' + claim.id + '">' +
      [1, 2, 3, 4, 5].map(function (n) { return '<button type="button" data-action="star" data-id="' + claim.id + '" data-stars="' + n + '">★</button>'; }).join("") + "</div>" +
      '<input id="comment-' + claim.id + '" placeholder="Short feedback (optional)" maxlength="200">' +
      '<button class="btn btn-small" type="button" data-action="rate" data-id="' + claim.id + '">Send rating</button></div>';
  }
  return html + "</div></div>";
}

async function loadClaims() {
  const result = await api("/api/my-claims");
  $("#claimsGrid").innerHTML = result.claims.map(claimCardHtml).join("");
  $("#emptyMessage").hidden = result.claims.length > 0;

  // map with the pickup places
  const points = result.claims.filter(function (c) { return c.lat !== null; })
    .map(function (c) { return { id: c.id, name: c.item_name, qty: c.quantity, donor: c.donor_name, lat: c.lat, lng: c.lng }; });
  $("#claimsMap").hidden = points.length === 0;
  if (points.length && !loadClaims.map) { loadClaims.map = createMap("claimsMap"); addFoodPins(loadClaims.map, points); }
}

async function main() {
  const data = await startPage(["receiver"]);
  if (!data) return;

  $("#claimsGrid").addEventListener("click", async function (event) {
    const button = event.target.closest("[data-action]");
    if (!button) return;
    const id = button.dataset.id, action = button.dataset.action;
    try {
      if (action === "cancel" && confirm("Cancel this claim?")) {
        await api("/api/claim/" + id + "/cancel", { method: "POST" });
        toast("Claim cancelled.", "info");
        loadClaims();
      }
      if (action === "star") {                                      // highlight the stars up to the clicked one
        ratingChoice[id] = Number(button.dataset.stars);
        button.parentElement.querySelectorAll("button").forEach(function (b, index) { b.classList.toggle("on", index < ratingChoice[id]); });
      }
      if (action === "rate") {
        if (!ratingChoice[id]) { toast("Please select the stars first.", "error"); return; }
        await api("/api/rate/" + id, { method: "POST", json: { stars: ratingChoice[id], comment: $("#comment-" + id).value } });
        toast("Thank you for rating!", "success");
        loadClaims();
      }
    } catch (error) {
      toast(error.message, "error");
    }
  });
  loadClaims();
}
main();
