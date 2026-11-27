/* home.js  -  the home page (hero, India map, numbers, contact form) */

// count up from 0 to a number, for the "Food posted" boxes
function countUp(selector, target) {
  const element = $(selector);
  let number = 0;
  const step = Math.max(1, Math.ceil(target / 40));
  const timer = setInterval(function () {
    number = Math.min(target, number + step);
    element.textContent = number;
    if (number >= target) clearInterval(timer);
  }, 30);
}

async function main() {
  const data = await startPage();                 // anyone can see the home page
  if (!data) return;

  // 1. The big green button changes depending on who you are
  const button = $("#heroBtn");
  if (ME && ME.role === "donor") button.href = "/donor/add";
  if (ME && ME.role === "receiver") { button.href = "/available"; $("#heroBtnText").textContent = "Find Food"; }
  if (ME && ME.role === "admin") { button.href = "/admin"; $("#heroBtnText").textContent = "Admin panel"; }

  // 2. The three numbers
  try {
    const stats = await api("/api/stats");
    countUp("#statListings", stats.listings);
    countUp("#statRescued", stats.rescued);
    countUp("#statUsers", stats.users);
  } catch (error) { /* ignore */ }

  // 3. The India map with green pins and the live location button
  const map = createMap("homeMap");
  try {
    const result = await api("/api/map-points");
    addFoodPins(map, result.points);
  } catch (error) { /* ignore */ }
  setupLiveButton(map);

  // 4. The contact form
  $("#contactForm").addEventListener("submit", async function (event) {
    event.preventDefault();
    const message = $("#contactMessage");
    message.className = "message";
    message.textContent = "";
    try {
      await api("/api/contact", { method: "POST", json: Object.fromEntries(new FormData(event.target)) });
      message.className = "message ok";
      message.textContent = "✅ Thank you! We received your message.";
      event.target.reset();
    } catch (error) {
      message.textContent = "⚠️ " + error.message;
    }
  });
}
main();
