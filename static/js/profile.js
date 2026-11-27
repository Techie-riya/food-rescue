/* profile.js  -  change my details and my password */

// sends a form to the server and shows a message under it
async function sendForm(form, messageBox, url, method, successText, afterSuccess) {
  messageBox.className = "message";
  messageBox.textContent = "";
  try {
    await api(url, { method: method, json: Object.fromEntries(new FormData(form)) });
    messageBox.className = "message ok";
    messageBox.textContent = "✅ " + successText;
    if (afterSuccess) afterSuccess();
  } catch (error) {
    messageBox.textContent = "⚠️ " + error.message;
  }
}

async function main() {
  const data = await startPage(["donor", "receiver", "admin"]);     // any logged-in person
  if (!data) return;
  $("#profileEmail").value = ME.email;
  $("#profileName").value = ME.name;
  $("#profileCity").value = ME.city || "";
  $("#profilePhone").value = ME.phone || "";

  $("#profileForm").addEventListener("submit", function (event) {
    event.preventDefault();
    sendForm(event.target, $("#profileMessage"), "/api/profile", "PUT", "Your details are saved.");
  });
  $("#passwordForm").addEventListener("submit", function (event) {
    event.preventDefault();
    sendForm(event.target, $("#passwordMessage"), "/api/profile/password", "POST", "Your password is changed.", function () { event.target.reset(); });
  });
}
main();
