/* Force Dynamic Pro — shared frontend helpers (no build step, no framework).
 *
 * Exposes `window.FD` plus a few legacy globals (apiFetch, toast, formatMoney,
 * escapeHtml) so older inline scripts keep working.
 */
(function () {
  "use strict";

  const CONFIG = Object.assign(
    { currency: "PHP", locale: "en-PH", symbol: "₱", timezone: "UTC", contactPhone: "" },
    window.APP_CONFIG || {}
  );

  // ------------------------------------------------------------ utilities
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function getCookie(name) {
    const match = document.cookie.match(new RegExp("(?:^|;\\s*)" + name + "=([^;]+)"));
    return match ? decodeURIComponent(match[1]) : null;
  }

  const ICONS = {
    check: '<path d="M20 6 9 17l-5-5"/>',
    x: '<path d="M18 6 6 18M6 6l12 12"/>',
    info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/>',
    alert: '<path d="m21.73 18-8-14a2 2 0 0 0-3.46 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><path d="M12 9v4M12 17h.01"/>',
  };
  function icon(name, cls = "") {
    return `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ""}</svg>`;
  }

  // ----------------------------------------------------------- formatting
  const moneyFmt = (() => {
    try {
      return new Intl.NumberFormat(CONFIG.locale, { style: "currency", currency: CONFIG.currency });
    } catch (e) {
      return null;
    }
  })();

  function money(n) {
    const v = Number(n || 0);
    return moneyFmt ? moneyFmt.format(v) : `${CONFIG.symbol}${v.toFixed(2)}`;
  }

  function parseDate(iso) {
    if (!iso) return null;
    // "YYYY-MM-DD" is a calendar date — build it in local time so it never shifts a day
    if (/^\d{4}-\d{2}-\d{2}$/.test(iso)) {
      const [y, m, d] = iso.split("-").map(Number);
      return new Date(y, m - 1, d);
    }
    const dt = new Date(iso);
    return isNaN(dt) ? null : dt;
  }

  function fmtDate(iso, opts = { weekday: "short", month: "short", day: "numeric", year: "numeric" }) {
    const d = parseDate(iso);
    return d ? d.toLocaleDateString(undefined, opts) : "";
  }

  function fmtTime(hhmm) {
    if (!hhmm) return "";
    const [h, m] = String(hhmm).split(":").map(Number);
    const suffix = h < 12 ? "AM" : "PM";
    return `${h % 12 || 12}:${String(m || 0).padStart(2, "0")} ${suffix}`;
  }

  function fmtDateTime(iso) {
    const d = parseDate(iso);
    if (!d) return "";
    return d.toLocaleString(undefined, { month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit" });
  }

  /** Time of an instant in the business timezone (not the viewer's), e.g. "5:15 PM". */
  function fmtTimeTZ(iso) {
    const d = parseDate(iso);
    if (!d) return "";
    try {
      return new Intl.DateTimeFormat("en-US", { hour: "numeric", minute: "2-digit", timeZone: CONFIG.timezone }).format(d);
    } catch (e) {
      return d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    }
  }

  function timeAgo(iso) {
    const d = parseDate(iso);
    if (!d) return "";
    const s = Math.round((Date.now() - d.getTime()) / 1000);
    if (s < 60) return "just now";
    if (s < 3600) return `${Math.floor(s / 60)}m ago`;
    if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
    if (s < 604800) return `${Math.floor(s / 86400)}d ago`;
    return fmtDate(iso, { month: "short", day: "numeric" });
  }

  function todayISO(offsetDays = 0) {
    const d = new Date();
    d.setDate(d.getDate() + offsetDays);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  }

  const STATUS = {
    pending: "Awaiting approval",
    confirmed: "Confirmed",
    completed: "Completed",
    cancelled: "Cancelled",
    rejected: "Declined",
  };
  const PAYMENT = {
    unpaid: "Unpaid",
    deposit_paid: "Deposit paid",
    partial: "Partially paid",
    paid: "Paid in full",
    refunded: "Refunded",
    overdue: "Overdue",
  };
  const titleCase = (s) => String(s || "").replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
  const statusBadge = (s) => `<span class="badge badge--${escapeHtml(s)}">${escapeHtml(STATUS[s] || titleCase(s))}</span>`;
  const paymentBadge = (s) => `<span class="badge badge--${escapeHtml(s)}">${escapeHtml(PAYMENT[s] || titleCase(s))}</span>`;

  // ------------------------------------------------------------------ API
  class ApiError extends Error {
    constructor(message, status, code, details) {
      super(message);
      this.status = status;
      this.code = code;
      this.details = details || {};
      this.fields = (details && details.fields) || {};
    }
  }

  async function api(path, { method = "GET", body, headers = {}, ...opts } = {}) {
    const h = { Accept: "application/json", ...headers };
    const isForm = body instanceof FormData;
    if (body !== undefined && !isForm) h["Content-Type"] = "application/json";
    if (method !== "GET" && method !== "HEAD") {
      const csrf = path.startsWith("/api/admin") ? getCookie("fd_csrf") : getCookie("fd_customer_csrf");
      if (csrf) h["X-CSRF-Token"] = csrf;
    }
    let res;
    try {
      res = await fetch(path, {
        method,
        headers: h,
        credentials: "same-origin",
        body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
        ...opts,
      });
    } catch (e) {
      throw new ApiError("We couldn't reach the server. Check your connection and try again.", 0, "network");
    }
    const ct = res.headers.get("content-type") || "";
    const data = res.status === 204 ? null : ct.includes("application/json") ? await res.json() : await res.text();
    if (!res.ok) {
      const err = (data && data.error) || {};
      let message = err.message || (typeof data === "string" && data) || "Something went wrong. Please try again.";
      if (res.status === 401 && !path.includes("/auth/")) message = "Your session has expired. Please sign in again.";
      throw new ApiError(message, res.status, err.code || "http_error", err.details);
    }
    return data;
  }

  // --------------------------------------------------------------- toasts
  function toastRegion() {
    let el = document.getElementById("toast-region");
    if (!el) {
      el = document.createElement("div");
      el.id = "toast-region";
      el.setAttribute("role", "status");
      el.setAttribute("aria-live", "polite");
      document.body.appendChild(el);
    }
    return el;
  }

  function toast(message, type = "info", duration = 4500) {
    if (typeof message === "object" && message !== null) {
      ({ message, type = "info", duration = 4500 } = message);
    }
    const el = document.createElement("div");
    el.className = `toast toast--${type}`;
    const ic = type === "success" ? "check" : type === "error" ? "alert" : "info";
    el.innerHTML = `${icon(ic)}<div class="flex-1">${escapeHtml(message)}</div>
      <button type="button" class="opacity-60 hover:opacity-100" aria-label="Dismiss">${icon("x", "w-4 h-4")}</button>`;
    const close = () => {
      el.classList.add("is-leaving");
      setTimeout(() => el.remove(), 200);
    };
    el.querySelector("button").addEventListener("click", close);
    toastRegion().appendChild(el);
    if (duration) setTimeout(close, duration);
  }

  // Persist a toast across a redirect (e.g. "Booking cancelled")
  function flash(message, type = "success") {
    try {
      sessionStorage.setItem("fd_flash", JSON.stringify({ message, type }));
    } catch (e) {}
  }
  function showFlash() {
    try {
      const raw = sessionStorage.getItem("fd_flash");
      if (raw) {
        sessionStorage.removeItem("fd_flash");
        const { message, type } = JSON.parse(raw);
        toast(message, type);
      }
    } catch (e) {}
  }

  // --------------------------------------------------------------- modals
  let lastFocus = null;
  function openModal(el) {
    if (typeof el === "string") el = document.getElementById(el);
    if (!el) return;
    lastFocus = document.activeElement;
    el.hidden = false;
    document.body.style.overflow = "hidden";
    const focusable = el.querySelector("[autofocus], input:not([type=hidden]), select, textarea, button.btn-primary, button");
    setTimeout(() => focusable && focusable.focus(), 30);
  }
  function closeModal(el) {
    if (typeof el === "string") el = document.getElementById(el);
    if (!el) return;
    el.hidden = true;
    if (!$$(".modal").some((m) => !m.hidden)) document.body.style.overflow = "";
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }

  /** Promise-based confirmation dialog (replaces window.confirm). */
  function confirmDialog({
    title = "Are you sure?",
    message = "",
    confirmText = "Confirm",
    cancelText = "Cancel",
    danger = false,
    input = null, // { label, placeholder, required }
  } = {}) {
    return new Promise((resolve) => {
      const wrap = document.createElement("div");
      wrap.className = "modal";
      wrap.setAttribute("role", "dialog");
      wrap.setAttribute("aria-modal", "true");
      wrap.innerHTML = `
        <div class="modal-backdrop" data-close></div>
        <div class="modal-panel">
          <div class="modal-head"><h2 class="text-lg font-bold">${escapeHtml(title)}</h2></div>
          <div class="modal-body">
            ${message ? `<p class="text-[0.95rem] text-slate-600 leading-relaxed">${escapeHtml(message)}</p>` : ""}
            ${input ? `<label class="label mt-4" for="fd-confirm-input">${escapeHtml(input.label || "")}</label>
              <textarea id="fd-confirm-input" class="textarea" rows="3" placeholder="${escapeHtml(input.placeholder || "")}"></textarea>` : ""}
          </div>
          <div class="modal-foot">
            <button type="button" class="btn btn-ghost" data-close>${escapeHtml(cancelText)}</button>
            <button type="button" class="btn ${danger ? "btn-danger" : "btn-primary"}" data-ok>${escapeHtml(confirmText)}</button>
          </div>
        </div>`;
      document.body.appendChild(wrap);
      document.body.style.overflow = "hidden";
      const prev = document.activeElement;
      const done = (val) => {
        wrap.remove();
        if (!$$(".modal").some((m) => !m.hidden)) document.body.style.overflow = "";
        if (prev && prev.focus) prev.focus();
        document.removeEventListener("keydown", onKey);
        resolve(val);
      };
      const onKey = (e) => {
        if (e.key === "Escape") done(input ? null : false);
      };
      document.addEventListener("keydown", onKey);
      wrap.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => done(input ? null : false)));
      wrap.querySelector("[data-ok]").addEventListener("click", () => {
        if (input) {
          const val = wrap.querySelector("#fd-confirm-input").value.trim();
          if (input.required && !val) {
            wrap.querySelector("#fd-confirm-input").setAttribute("aria-invalid", "true");
            return;
          }
          done(val);
        } else done(true);
      });
      setTimeout(() => (wrap.querySelector("#fd-confirm-input") || wrap.querySelector("[data-ok]")).focus(), 30);
    });
  }

  // ---------------------------------------------------------------- forms
  function setLoading(btn, loading, label) {
    if (!btn) return;
    if (loading) {
      btn.dataset.label = btn.dataset.label || btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = `<span class="spinner" aria-hidden="true"></span><span>${escapeHtml(label || "Please wait…")}</span>`;
    } else {
      btn.disabled = false;
      if (btn.dataset.label) btn.innerHTML = btn.dataset.label;
      delete btn.dataset.label;
    }
  }

  function clearErrors(form) {
    $$("[aria-invalid]", form).forEach((el) => el.removeAttribute("aria-invalid"));
    $$(".field-error[data-generated]", form).forEach((el) => el.remove());
    const box = $("[data-form-error]", form);
    if (box) {
      box.hidden = true;
      box.textContent = "";
    }
  }

  function fieldError(form, name, message) {
    const input = form.querySelector(`[name="${name}"]`);
    if (!input) return false;
    input.setAttribute("aria-invalid", "true");
    const p = document.createElement("p");
    p.className = "field-error";
    p.dataset.generated = "1";
    p.innerHTML = `${icon("alert", "w-3.5 h-3.5")}<span>${escapeHtml(message)}</span>`;
    const anchor = input.closest(".input-group") || input;
    anchor.insertAdjacentElement("afterend", p);
    return true;
  }

  /** Show an ApiError on a form: per-field messages where possible, banner otherwise. */
  function showFormError(form, err) {
    clearErrors(form);
    let placed = false;
    const fields = (err && err.fields) || {};
    Object.entries(fields).forEach(([name, msg]) => {
      if (fieldError(form, name, msg)) placed = true;
    });
    if (err && err.details && err.details.field && fieldError(form, err.details.field, err.message)) placed = true;
    const box = $("[data-form-error]", form);
    if (box && (!placed || !Object.keys(fields).length)) {
      box.innerHTML = `${icon("alert")}<div>${escapeHtml(err.message || "Something went wrong.")}</div>`;
      box.hidden = false;
    } else if (!box && !placed) {
      toast(err.message || "Something went wrong.", "error");
    }
    const first = form.querySelector("[aria-invalid=true]");
    if (first) first.focus();
  }

  function formData(form) {
    const out = {};
    new FormData(form).forEach((v, k) => {
      out[k] = typeof v === "string" ? v.trim() : v;
    });
    return out;
  }

  // ------------------------------------------------------------- UI glue
  function initToggles(root = document) {
    // data-toggle="#id": toggles hidden on target; closes on outside click for dropdowns
    $$("[data-toggle]", root).forEach((btn) => {
      if (btn.dataset.bound) return;
      btn.dataset.bound = "1";
      const target = document.querySelector(btn.dataset.toggle);
      if (!target) return;
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const open = target.hidden;
        $$(".dropdown-menu").forEach((m) => m !== target && (m.hidden = true));
        target.hidden = !open;
        btn.setAttribute("aria-expanded", String(open));
      });
    });
    $$("[data-password-toggle]", root).forEach((btn) => {
      if (btn.dataset.bound) return;
      btn.dataset.bound = "1";
      btn.addEventListener("click", () => {
        const input = btn.closest(".input-group").querySelector("input");
        const show = input.type === "password";
        input.type = show ? "text" : "password";
        btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
        btn.classList.toggle("text-amber-600", show);
      });
    });
    $$("[data-modal-open]", root).forEach((btn) => {
      if (btn.dataset.bound) return;
      btn.dataset.bound = "1";
      btn.addEventListener("click", () => openModal(btn.dataset.modalOpen));
    });
    $$(".modal [data-modal-close]", root).forEach((btn) => {
      if (btn.dataset.bound) return;
      btn.dataset.bound = "1";
      btn.addEventListener("click", () => closeModal(btn.closest(".modal")));
    });
    $$("[data-logout]", root).forEach((btn) => {
      if (btn.dataset.bound) return;
      btn.dataset.bound = "1";
      btn.addEventListener("click", async (e) => {
        e.preventDefault();
        const url = btn.dataset.logout;
        try {
          await api(url, { method: "POST" });
        } catch (err) {}
        flash("You've been signed out.", "info");
        window.location.href = btn.dataset.redirect || "/";
      });
    });
    $$("[data-copy]", root).forEach((btn) => {
      if (btn.dataset.bound) return;
      btn.dataset.bound = "1";
      btn.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(btn.dataset.copy);
          toast("Link copied to clipboard", "success", 2500);
        } catch (e) {
          window.prompt("Copy this link:", btn.dataset.copy);
        }
      });
    });
  }

  document.addEventListener("click", (e) => {
    $$(".dropdown-menu").forEach((m) => {
      if (!m.hidden && !m.contains(e.target)) m.hidden = true;
    });
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    $$(".dropdown-menu").forEach((m) => (m.hidden = true));
    const open = $$(".modal").filter((m) => !m.hidden && m.id);
    if (open.length) closeModal(open[open.length - 1]);
  });
  document.addEventListener("click", (e) => {
    const backdrop = e.target.closest(".modal-backdrop[data-modal-close]");
    if (backdrop) closeModal(backdrop.closest(".modal"));
  });

  function debounce(fn, ms = 250) {
    let t;
    return (...args) => {
      clearTimeout(t);
      t = setTimeout(() => fn(...args), ms);
    };
  }

  document.addEventListener("DOMContentLoaded", () => {
    initToggles();
    showFlash();
  });

  const FD = {
    config: CONFIG,
    $,
    $$,
    api,
    ApiError,
    toast,
    flash,
    escapeHtml,
    icon,
    money,
    fmtDate,
    fmtTime,
    fmtDateTime,
    fmtTimeTZ,
    timeAgo,
    todayISO,
    parseDate,
    statusBadge,
    paymentBadge,
    STATUS,
    PAYMENT,
    titleCase,
    openModal,
    closeModal,
    confirmDialog,
    setLoading,
    clearErrors,
    fieldError,
    showFormError,
    formData,
    initToggles,
    debounce,
    getCookie,
  };
  window.FD = FD;

  // legacy globals
  window.apiFetch = api;
  window.toast = toast;
  window.formatMoney = money;
  window.escapeHtml = escapeHtml;
})();
