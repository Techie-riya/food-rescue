/* auth.js  -  login, register, forgot password and reset password pages.
   Each page has a different form id, so we check which one exists. */

// handleForm("loginForm", function) runs the function when the form is submitted
function handleForm(formId, action) {
  const form = $("#" + formId);
  if (!form) return;
  form.addEventListener("submit", async function (event) {
    event.preventDefault();                                   // do not reload the page
    const message = $("#formMessage");
    message.className = "message";
    message.textContent = "";
    const button = form.querySelector("button[type=submit]");
    button.disabled = true;
    try {
      await action(Object.fromEntries(new FormData(form)), message);   // the form values as an object
    } catch (error) {
      message.textContent = "⚠️ " + error.message;
    }
    button.disabled = false;
  });
}

async function main() {
  const data = await startPage();
  if (!data) return;
  // a logged-in person does not need the login / register pages
  if (data.user && !$("#resetForm")) { location.href = "/dashboard"; return; }

  // register page: /register?role=donor selects "donor" automatically
  const role = new URLSearchParams(location.search).get("role");
  if (role && $("#registerForm")) $("#registerForm").elements.role.value = role;

  handleForm("loginForm", async function (values) {
    await api("/api/login", { method: "POST", json: values });
    location.href = "/dashboard";
  });

  handleForm("registerForm", async function (values, message) {
    await api("/api/register", { method: "POST", json: values });
    message.className = "message ok";
    message.textContent = "✅ Account created! Taking you to the login page...";
    setTimeout(function () { location.href = "/login"; }, 1000);
  });

  handleForm("forgotForm", async function (values, message) {
    const result = await api("/api/forgot", { method: "POST", json: values });
    message.className = "message ok";
    message.textContent = result.email_configured
      ? "✅ If this email is registered, a reset link has been sent."
      : "✅ Done. Email is not set up on this computer, so the reset link is printed in the black terminal window where python app.py is running.";
  });

  handleForm("resetForm", async function (values, message) {
    const token = new URLSearchParams(location.search).get("token") || "";
    await api("/api/reset", { method: "POST", json: { token: token, password: values.password } });
    message.className = "message ok";
    message.textContent = "✅ Password changed! Taking you to the login page...";
    setTimeout(function () { location.href = "/login"; }, 1200);
  });
}
main();
