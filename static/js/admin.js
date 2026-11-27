/* admin.js  -  admin panel: numbers, chart, reports, messages, verify donors, users, listings */

// sends a request, shows a message, then reloads the tables
async function doAction(method, url, message, question, json) {
  if (question && !confirm(question)) return;
  try {
    await api(url, { method: method, json: json });
    toast(message, "info");
    loadAdmin();
  } catch (error) {
    toast(error.message, "error");
  }
}

function button(text, action, id, extra, style) {
  return '<button class="btn btn-small ' + (style || "") + '" type="button" data-action="' + action + '" data-id="' + id + '"' + (extra || "") + ">" + text + "</button>";
}

async function loadAdmin() {
  const d = await api("/api/admin/summary");

  // numbers
  $("#sTotal").textContent = d.stats.total;
  $("#sClaimed").textContent = d.stats.claimed;
  $("#sDone").textContent = d.stats.completed;
  $("#sUsers").textContent = d.stats.users;

  // bar chart of the last 7 days
  const top = Math.max(1, ...d.chart.map(function (c) { return c.count; }));
  $("#bars").innerHTML = d.chart.map(function (c) {
    return '<div class="bar"><span>' + c.count + '</span><i style="height:' + Math.round((c.count / top) * 100) + '%"></i><span>' + c.label + "</span></div>";
  }).join("");

  // reports
  $("#reportCount").textContent = d.reports.length;
  $("#noReports").hidden = d.reports.length > 0;
  $("#reportWrap").hidden = d.reports.length === 0;
  $("#reportBody").innerHTML = d.reports.map(function (r) {
    return "<tr><td>" + esc(r.item_name) + "</td><td>" + esc(r.donor_name) + "</td><td>" + esc(r.reporter_name) + "</td><td>" + esc(r.reason) + "</td>" +
      '<td><div class="btn-row" style="margin:0">' + button("Dismiss", "dismiss", r.id, "", "btn-outline") + button("Delete food", "delete-listing", r.listing_id, "", "btn-danger") + "</div></td></tr>";
  }).join("");

  // contact messages
  $("#noMessages").hidden = d.messages.length > 0;
  $("#messageWrap").hidden = d.messages.length === 0;
  $("#messageBody").innerHTML = d.messages.map(function (m) {
    return "<tr><td>" + esc(m.name) + '</td><td><a href="mailto:' + esc(m.email) + '">' + esc(m.email) + "</a></td><td>" + esc(m.message) + "</td><td>" + button("Delete", "delete-message", m.id, "", "btn-danger") + "</td></tr>";
  }).join("");

  // users (donors can be verified)
  $("#userBody").innerHTML = d.users.map(function (u) {
    const verifyCell = u.role === "donor"
      ? button(u.verified ? "✅ Unverify" : "Verify", "verify", u.id, ' data-verified="' + (u.verified ? 0 : 1) + '"', u.verified ? "" : "btn-outline")
      : "-";
    return "<tr><td>" + u.id + "</td><td>" + esc(u.name) + "</td><td>" + esc(u.email) + "</td><td>" + u.role + "</td><td>" + esc(u.city || "") + "</td><td>" + verifyCell + "</td>" +
      "<td>" + (u.role !== "admin" ? button("Delete", "delete-user", u.id, "", "btn-danger") : "") + "</td></tr>";
  }).join("");

  // all listings
  $("#listBody").innerHTML = d.listings.map(function (l) {
    return "<tr><td>" + l.id + "</td><td>" + esc(l.item_name) + "</td><td>" + esc(l.donor_name) + '</td><td><span class="tag ' + l.status + '">' + l.status + "</span></td><td>" + button("Delete", "delete-listing", l.id, "", "btn-danger") + "</td></tr>";
  }).join("");
  filterUsers();
}

function filterUsers() {
  const text = $("#userFilter").value.toLowerCase();
  $$("#userBody tr").forEach(function (row) { row.hidden = !row.textContent.toLowerCase().includes(text); });
}

async function main() {
  const data = await startPage(["admin"]);
  if (!data) return;

  // one click listener for all the buttons in all tables
  document.addEventListener("click", function (event) {
    const b = event.target.closest("[data-action]");
    if (!b) return;
    const id = b.dataset.id;
    if (b.dataset.action === "dismiss") doAction("POST", "/api/admin/reports/" + id + "/dismiss", "Report dismissed.");
    if (b.dataset.action === "delete-listing") doAction("DELETE", "/api/admin/listings/" + id, "Food deleted.", "Delete this food listing?");
    if (b.dataset.action === "delete-message") doAction("DELETE", "/api/admin/messages/" + id, "Message deleted.");
    if (b.dataset.action === "delete-user") doAction("DELETE", "/api/admin/users/" + id, "User deleted.", "Delete this user and all their data?");
    if (b.dataset.action === "verify") doAction("POST", "/api/admin/users/" + id + "/verify", "Done.", "", { verified: b.dataset.verified === "1" });
  });
  $("#userFilter").addEventListener("input", filterUsers);
  loadAdmin();
}
main();
