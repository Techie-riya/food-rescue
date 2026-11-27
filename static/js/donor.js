/* donor.js  -  "My listings" page for donors: edit, repost, delete, mark picked up (with the receiver's code) */

function rowHtml(food) {
  const expired = food.status === "available" && parseDate(food.expiry_time) < new Date();
  const status = expired ? "expired" : food.status;
  const picture = food.photo_url ? '<img class="thumb" src="' + esc(food.photo_url) + '" alt="">' : '<div class="thumb">' + foodEmoji(food.category) + "</div>";

  let buttons = "";
  if (food.status === "claimed") buttons += '<button class="btn btn-small" type="button" data-action="complete" data-id="' + food.id + '">Mark picked up</button>';
  if (food.status === "available") {
    buttons += '<a class="btn btn-small btn-outline" href="/donor/add?edit=' + food.id + '">Edit</a>';
    buttons += '<button class="btn btn-small btn-danger" type="button" data-action="delete" data-id="' + food.id + '">Delete</button>';
  }
  buttons += '<a class="btn btn-small btn-outline" href="/donor/add?copy=' + food.id + '" title="Post the same food again">Repost</a>';

  return "<tr><td>" + picture + "</td>" +
    "<td><b>" + esc(food.item_name) + '</b><br><span class="muted small">' + esc(food.category) + "</span></td>" +
    "<td>" + esc(food.quantity) + "</td>" +
    "<td>" + (food.food_type === "nonveg" ? "🔴 Non-veg" : "🟢 Veg") + "</td>" +
    "<td>" + esc(food.expiry_time) + '<br><span class="small countdown" data-expiry="' + esc(food.expiry_time) + '"></span></td>' +
    '<td><span class="tag ' + status + '">' + status + "</span></td>" +
    '<td><div class="btn-row" style="margin:0">' + buttons + "</div></td></tr>";
}

async function loadListings() {
  const result = await api("/api/donor/listings");
  $("#countTotal").textContent = result.counts.total;
  $("#countClaimed").textContent = result.counts.claimed;
  $("#countDone").textContent = result.counts.completed;
  $("#countRating").textContent = result.rating.avg ? "★ " + result.rating.avg : "-";
  $("#ratingText").textContent = result.rating.count ? result.rating.count + " rating(s)" : "No ratings yet";
  $("#listBody").innerHTML = result.listings.map(rowHtml).join("");
  $("#emptyMessage").hidden = result.listings.length > 0;
  $("#tableWrap").hidden = result.listings.length === 0;
}

async function main() {
  const data = await startPage(["donor"]);
  if (!data) return;
  $("#verifyNote").textContent = ME.verified ? "✅ You are a verified donor." : "You are not verified yet. Ask the admin to verify your account to build trust.";

  $("#listBody").addEventListener("click", async function (event) {
    const button = event.target.closest("[data-action]");
    if (!button) return;
    const id = button.dataset.id;
    try {
      if (button.dataset.action === "delete" && confirm("Delete this listing?")) {
        await api("/api/listings/" + id, { method: "DELETE" });
        toast("Listing deleted.", "info");
        loadListings();
      }
      if (button.dataset.action === "complete") {
        const code = prompt("Enter the 4-digit pickup code shown by the receiver:");
        if (code === null) return;
        await api("/api/listings/" + id + "/complete", { method: "POST", json: { otp: code.trim() } });
        toast("Marked as picked up. Thank you!", "success");
        loadListings();
      }
    } catch (error) {
      toast(error.message, "error");
    }
  });
  loadListings();
}
main();
