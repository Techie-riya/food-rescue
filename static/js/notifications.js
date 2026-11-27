/* notifications.js  -  list of my notifications (new food, claims, pickups, ratings) */

// "5 min ago" style text. The server saves times in UTC, so we add "Z".
function timeAgo(text) {
  const seconds = Math.max(0, (new Date() - new Date(text.replace(" ", "T") + "Z")) / 1000);
  if (seconds < 60) return "just now";
  if (seconds < 3600) return Math.floor(seconds / 60) + " min ago";
  if (seconds < 86400) return Math.floor(seconds / 3600) + " hr ago";
  return Math.floor(seconds / 86400) + " days ago";
}

async function main() {
  const data = await startPage(["donor", "receiver", "admin"]);
  if (!data) return;
  const result = await api("/api/notifications");
  $("#emptyMessage").hidden = result.items.length > 0;
  $("#notificationList").innerHTML = result.items.map(function (item) {
    return '<div class="card" style="margin-bottom:10px;padding:14px 18px;' + (item.is_read ? "" : "background:#eef8e6;border-color:#9fd37f") + '">' +
      "<div>" + esc(item.message) + '</div><div class="muted small">' + timeAgo(item.created_at) + "</div></div>";
  }).join("");
  if (result.unread) await api("/api/notifications/read", { method: "POST" });     // mark them as read
}
main();
