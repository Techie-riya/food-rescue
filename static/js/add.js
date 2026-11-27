/* add.js  -  "Donate food" page. It is used for 3 things:
     /donor/add              -> post new food
     /donor/add?edit=5       -> change food number 5
     /donor/add?copy=5       -> post the same food again (repost)
   Also: quick expiry buttons, photo preview and the India map to pin the pickup place. */

async function main() {
  const data = await startPage(["donor"]);
  if (!data) return;

  const params = new URLSearchParams(location.search);
  const editId = params.get("edit");
  const copyId = params.get("copy");
  const form = $("#listingForm");
  const message = $("#formMessage");
  const mapStatus = $("#mapStatus");
  const addressBox = form.elements.pickup_address;
  const expiryBox = $("#expiry");

  // --- 1. date boxes: a Date -> "2026-11-21T10:30" (the format datetime-local boxes need)
  function toInputValue(date) {
    return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  }
  expiryBox.min = toInputValue(new Date());           // expiry cannot be in the past
  $("#madeAt").max = toInputValue(new Date());        // "prepared at" cannot be in the future
  $$("[data-hours]").forEach(function (button) {      // the +2 / +4 / +8 / +24 hours buttons
    button.addEventListener("click", function () {
      expiryBox.value = toInputValue(new Date(Date.now() + Number(button.dataset.hours) * 3600000));
    });
  });

  // --- 2. photo preview
  $("#photoInput").addEventListener("change", function (event) {
    const file = event.target.files[0];
    const preview = $("#photoPreview");
    if (!file) { preview.hidden = true; return; }
    if (file.size > 3 * 1024 * 1024) { toast("The photo must be smaller than 3 MB.", "error"); event.target.value = ""; preview.hidden = true; return; }
    preview.src = URL.createObjectURL(file);
    preview.hidden = false;
  });

  // --- 3. India map: click to put the pin. Only places inside India are accepted.
  const map = createMap("pickerMap");
  let pin = null;
  let lastPlace = null;

  // when the address box is empty, fill it using the pin position (free OpenStreetMap service)
  function fillAddress(lat, lng) {
    fetch("https://nominatim.openstreetmap.org/reverse?format=json&lat=" + lat + "&lon=" + lng)
      .then(function (r) { return r.json(); })
      .then(function (d) { if (d.display_name && !addressBox.value.trim()) addressBox.value = d.display_name.slice(0, 200); })
      .catch(function () { /* ignore */ });
  }

  function placePin(lat, lng, zoom, wantAddress) {
    if (!inIndia(lat, lng)) {
      mapStatus.textContent = "⚠️ Please choose a place inside India.";
      if (pin && lastPlace) pin.setLatLng(lastPlace);
      return;
    }
    lastPlace = [lat, lng];
    if (map) {
      if (pin) pin.setLatLng(lastPlace);
      else {
        pin = L.marker(lastPlace, { icon: pinIcon(), draggable: true }).addTo(map);
        pin.on("dragend", function () { const p = pin.getLatLng(); placePin(p.lat, p.lng, 0, true); });   // you can drag the pin
      }
      if (zoom) map.setView(lastPlace, zoom);
    }
    $("#lat").value = lat.toFixed(6);
    $("#lng").value = lng.toFixed(6);
    mapStatus.textContent = "✅ Place pinned (you can drag the pin)";
    if (wantAddress) fillAddress(lat, lng);
  }

  if (map) map.on("click", function (event) { placePin(event.latlng.lat, event.latlng.lng, 0, true); });

  $("#myLocationBtn").addEventListener("click", function () {
    if (!navigator.geolocation) { mapStatus.textContent = "Your browser does not support location."; return; }
    mapStatus.textContent = "Finding your location...";
    navigator.geolocation.getCurrentPosition(
      function (position) { placePin(position.coords.latitude, position.coords.longitude, 16, true); },
      function () { mapStatus.textContent = "Could not get your location. Click on the map instead."; }
    );
  });

  $("#findAddressBtn").addEventListener("click", function () {
    const text = addressBox.value.trim();
    if (!text) { mapStatus.textContent = "Type an address first."; return; }
    mapStatus.textContent = "Searching in India...";
    fetch("https://nominatim.openstreetmap.org/search?format=json&limit=1&countrycodes=in&q=" + encodeURIComponent(text))
      .then(function (r) { return r.json(); })
      .then(function (results) {
        if (results.length) placePin(Number(results[0].lat), Number(results[0].lon), 16, false);
        else mapStatus.textContent = "Address not found in India. Click on the map to pin it.";
      })
      .catch(function () { mapStatus.textContent = "Search failed. Click on the map to pin it."; });
  });

  // --- 4. edit / repost: fill the form with the old food
  const oldId = editId || copyId;
  if (oldId) {
    try {
      const old = (await api("/api/listings/" + oldId)).listing;
      $("#formTitle").textContent = editId ? "Edit food ✏️" : "Post this food again 🔁";
      $("#submitBtn").textContent = editId ? "Save changes" : "Post food";
      form.elements.item_name.value = old.item_name;
      form.elements.quantity.value = old.quantity;
      form.elements.category.value = old.category;
      form.elements.food_type.value = old.food_type;
      form.elements.description.value = old.description || "";
      form.elements.contact_phone.value = old.contact_phone || "";
      form.elements.made_at.value = (old.made_at || "").slice(0, 16);
      addressBox.value = old.pickup_address;
      const allergens = (old.allergens || "").split(",");
      $$("input[name=allergens]").forEach(function (box) { box.checked = allergens.includes(box.value); });
      if (old.lat !== null) placePin(old.lat, old.lng, 14, false);
      if (editId) {
        expiryBox.value = old.expiry_time.slice(0, 16);
        if (old.photo_url) { $("#photoPreview").src = old.photo_url; $("#photoPreview").hidden = false; $("#removePhotoRow").hidden = false; }
      }
    } catch (error) {
      toast(error.message, "error");
    }
  }

  // --- 5. send the form to the server
  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    message.className = "message";
    message.textContent = "";
    const button = $("#submitBtn");
    button.disabled = true;
    try {
      const formData = new FormData(form);              // FormData = all fields + the photo file
      if (editId) await api("/api/listings/" + editId, { method: "PUT", form: formData });
      else await api("/api/listings", { method: "POST", form: formData });
      toast(editId ? "Food updated!" : "Food posted! Thank you 💚", "success");
      setTimeout(function () { location.href = "/donor"; }, 800);
    } catch (error) {
      message.textContent = "⚠️ " + error.message;
      button.disabled = false;
    }
  });
}
main();
