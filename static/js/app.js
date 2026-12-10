// Shared frontend helpers.

(function () {
  const toastContainer = document.createElement("div");
  toastContainer.id = "toast-container";
  document.body.appendChild(toastContainer);

  window.toast = function ({ message, type = "info", duration = 4000 } = {}) {
    const el = document.createElement("div");
    el.className = `toast toast--${type}`;
    el.innerHTML = `<span>${escapeHtml(message)}</span>`;
    toastContainer.appendChild(el);
    setTimeout(() => { el.style.opacity = "0"; setTimeout(() => el.remove(), 300); }, duration);
  };

  window.escapeHtml = function (str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
  };

  window.apiFetch = async function (path, { method = "GET", body, headers = {}, ...opts } = {}) {
    const csrf = window.getCsrfToken ? window.getCsrfToken() : null;
    const allHeaders = { "Accept": "application/json", ...headers };
    if (body && !(body instanceof FormData)) {
      allHeaders["Content-Type"] = "application/json";
    }
    if (csrf && (method === "POST" || method === "PATCH" || method === "DELETE" || method === "PUT")) {
      allHeaders["X-CSRF-Token"] = csrf;
    }
    const res = await fetch(path, { method, headers: allHeaders, body: body ? (typeof body === "string" ? body : JSON.stringify(body)) : undefined, ...opts });
    let data;
    const ct = res.headers.get("content-type") || "";
    if (ct.includes("application/json")) {
      data = await res.json();
    } else {
      data = await res.text();
    }
    if (!res.ok) {
      const err = data && data.error ? data.error : { message: "Request failed", code: "http_error" };
      const e = new Error(err.message || "Request failed");
      e.status = res.status;
      e.error = err;
      throw e;
    }
    return data;
  };

  window.formatMoney = function (n) {
    return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(Number(n || 0));
  };
})();
