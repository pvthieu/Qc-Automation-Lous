(() => {
  const form = document.getElementById("loginForm");
  const err = document.getElementById("loginError");

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    err.hidden = true;
    const username = document.getElementById("username").value.trim();
    const password = document.getElementById("password").value;
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify({ username, password }),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      err.textContent = data.detail || "Login failed";
      err.hidden = false;
      return;
    }
    location.href = "/";
  });
})();
