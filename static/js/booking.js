"use strict";

(function () {
  const state = {
    selectedPackage: null,
    packages: [],
    addons: [],
    eventDate: null,
    startTime: "18:00",
    endTime: "22:00",
    guestCount: null,
    venueName: "",
    venueAddress: "",
    customerName: "",
    customerEmail: "",
    customerPhone: "",
    promoCode: "",
    loading: false,
  };

  const els = {
    packageOptions: document.getElementById("package-options"),
    stepContents: document.querySelectorAll(".step-content"),
    circles: document.querySelectorAll("[id^='step-'][id$='-circle']"),
    labels: document.querySelectorAll("[id^='step-'][id$='-label']"),
    addonOptions: document.getElementById("addon-options"),
    availabilityChip: document.getElementById("availability-chip"),
    reviewSummary: document.getElementById("review-summary"),
    quoteBreakdown: document.getElementById("quote-breakdown"),
    notesText: document.getElementById("notes-text"),
    pkgPrice: document.getElementById("pkg-price"),
    submitBtn: document.getElementById("submit-btn"),
    errorMsg: document.getElementById("error-msg"),
    form: document.getElementById("booking-form"),
    eventDate: document.getElementById("event_date"),
    startTime: document.getElementById("start_time"),
    endTime: document.getElementById("end_time"),
    guestCount: document.getElementById("guest_count"),
    venueName: document.getElementById("venue_name"),
    venueAddress: document.getElementById("venue_address"),
    customerName: document.getElementById("customer_name"),
    customerEmail: document.getElementById("customer_email"),
    customerPhone: document.getElementById("customer_phone"),
    promoCode: document.getElementById("promo_code"),
  };

  // --------------------------------------------------------------- init
  async function init() {
    try {
      const [pkgs, adds] = await Promise.all([
        window.apiFetch("/api/catalog/packages"),
        window.apiFetch("/api/catalog/addons"),
      ]);
      state.packages = pkgs;
      state.addons = adds.filter((a) => a.is_addon);
    } catch (e) {
      showError("Could not load catalogue. Please refresh.");
      return;
    }

    const initial = window.initialPackage || null;
    renderPackages(initial);
    renderAddons();

    // date min = today
    const today = new Date().toISOString().split("T")[0];
    els.eventDate.min = today;

    // wire availability check on change
    els.eventDate.addEventListener("change", () => checkAvailability());
    els.startTime.addEventListener("change", () => checkAvailability());
    els.endTime.addEventListener("change", () => checkAvailability());

    // live pricing summary
    [els.eventDate, els.startTime, els.endTime, els.guestCount, els.promoCode].forEach(
      (el) => el && el.addEventListener("input", updateQuotePreview)
    );
  }

  // --------------------------------------------------------------- rendering
  function renderPackages(preSelectSlug) {
    els.packageOptions.innerHTML = "";
    state.packages.forEach((p) => {
      const card = document.createElement("div");
      card.className =
        "border rounded-xl p-4 cursor-pointer hover:ring-2 hover:ring-amber-500 hover:border-amber-500 transition flex flex-col gap-2";
      card.dataset.slug = p.slug;
      if (p.slug === preSelectSlug) {
        card.classList.add("ring-2", "ring-amber-500", "border-amber-500", "bg-amber-50");
        state.selectedPackage = p;
      }
      card.innerHTML = `
        <div class="flex justify-between items-start">
          <div>
            <div class="font-bold text-slate-900">${escapeHtml(p.name)}</div>
            <div class="text-xs text-slate-500">${escapeHtml(p.tagline || "")}</div>
          </div>
          <span class="text-xs font-bold bg-amber-100 text-amber-800 px-2 py-1 rounded">${window.formatMoney(p.base_price)}</span>
        </div>
        <div class="text-sm text-slate-600">${escapeHtml((p.description || "").slice(0, 160))}</div>
        <div class="text-xs text-slate-500 mt-1">${p.min_guests}-${p.max_guests || "many"} guests · ${p.pricing_model === "per_guest" ? "per guest" : "flat"}</div>
      `;
      card.addEventListener("click", () => {
        document.querySelectorAll("#package-options > div").forEach((c) => {
          c.classList.remove("ring-2", "ring-amber-500", "border-amber-500", "bg-amber-50");
          c.classList.add("border-slate-200");
        });
        card.classList.remove("border-slate-200");
        card.classList.add("ring-2", "ring-amber-500", "border-amber-500", "bg-amber-50");
        state.selectedPackage = p;
        updateQuotePreview();
      });
      els.packageOptions.appendChild(card);
    });
  }

  function renderAddons() {
    els.addonOptions.innerHTML = "";
    state.addons.forEach((a) => {
      const wrap = document.createElement("div");
      wrap.className = "flex items-start gap-3 p-2 border rounded-lg bg-white hover:bg-slate-50 transition";
      wrap.innerHTML = `
        <input type="checkbox" id="addon-${a.id}" value="${a.id}" class="mt-1 text-amber-600 focus:ring-amber-500">
        <div>
          <div class="font-medium text-slate-800">${escapeHtml(a.name)}</div>
          <div class="text-xs text-slate-500">${escapeHtml(a.description || "")}</div>
          <div class="text-sm font-medium text-slate-700 mt-0.5">${window.formatMoney(a.addon_price || a.unit_price)} each</div>
        </div>
      `;
      wrap.querySelector("input").addEventListener("change", updateQuotePreview);
      els.addonOptions.appendChild(wrap);
    });
  }

  function showStep(n) {
    els.stepContents.forEach((c) => c.classList.add("hidden"));
    document.getElementById("step-" + n).classList.remove("hidden");
    els.circles.forEach((c, i) => {
      const done = i < n - 1;
      c.className = `w-8 h-8 rounded-full border flex items-center justify-center text-xs font-bold mb-1 transition ${done ? "bg-amber-600 border-amber-600 text-white" : "border-slate-200 bg-slate-100 text-slate-500"}`;
      c.textContent = done ? "\u2713" : i + 1;
    });
    els.labels.forEach((l, i) => {
      l.className = `text-xs font-medium transition ${i < n - 1 ? "text-amber-700" : i === n - 1 ? "text-slate-900" : "text-slate-500"}`;
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
    if (n === 5) updateReview();
  }

  // --------------------------------------------------------------- availability
  async function checkAvailability() {
    if (!state.selectedPackage) return;
    const date = els.eventDate.value;
    const start = els.startTime.value;
    const end = els.endTime.value;
    if (!date || !start || !end) return;

    els.availabilityChip.classList.add("hidden");
    try {
      const res = await window.apiFetch("/api/availability", {
        method: "POST",
        body: {
          package_slug: state.selectedPackage.slug,
          event_date: date,
          start_time: start,
          end_time: end,
        },
      });
      showChip(res.available, res);
    } catch (e) {
      // silent - availability is advisory
    }
  }

  function showChip(available, res) {
    const chip = els.availabilityChip;
    chip.classList.remove("hidden");
    if (available) {
      chip.className = "p-3 rounded border border-green-200 bg-green-50 text-green-800 flex items-center gap-3 text-sm";
      chip.innerHTML = `<span>&#10004;</span> <span>Available for ${els.eventDate.value} ${els.startTime.value}-${els.endTime.value}</span>`;
    } else {
      const names = (res.conflicts || []).map((c) => c.name).join(", ");
      chip.className = "p-3 rounded border border-red-200 bg-red-50 text-red-800 flex items-center gap-3 text-sm";
      chip.innerHTML = `<span>&#10007;</span> <span>Some gear taken: ${names || "some equipment"}</span>`;
    }
  }

  // --------------------------------------------------------------- navigation
  window.nextStep = function (n) {
    if (n === 2 && !state.selectedPackage) {
      showError("Please choose a package first.");
      return;
    }
    if (n === 3) {
      if (!els.eventDate.value || !els.startTime.value || !els.endTime.value) {
        showError("Please pick a date and time.");
        return;
      }
      checkAvailability();
    }
    if (n === 4 && !els.guestCount.value) {
      showError("Please enter a guest count.");
      return;
    }
    if (n === 5 && (!els.customerName.value || !els.customerEmail.value)) {
      showError("Please enter your name and email.");
      return;
    }
    showStep(n);
  };

  window.prevStep = function (n) {
    showStep(n);
  };

  // expose for inline handlers
  window.nextStep = window.nextStep;
  window.prevStep = window.prevStep;

  // --------------------------------------------------------------- quote preview
  async function updateQuotePreview() {
    if (!state.selectedPackage) {
      els.pkgPrice.textContent = "$0.00";
      return;
    }
    const guests = Number(els.guestCount.value) || 0;
    const addons = Array.from(els.addonOptions.querySelectorAll("input:checked")).map((i) => ({
      equipment_id: Number(i.value),
      quantity: 1,
    }));
    try {
      const res = await window.apiFetch("/api/bookings/quote", {
        method: "POST",
        body: {
          package_slug: state.selectedPackage.slug,
          guest_count: guests || null,
          add_ons: addons,
          extras: [],
          promo_code: els.promoCode.value || undefined,
        },
      });
      els.pkgPrice.textContent = window.formatMoney(res.total);
    } catch (e) {
      // keep last price
    }
  }

  async function updateReview() {
    if (!state.selectedPackage) return;
    const guests = Number(els.guestCount.value) || 0;
    const addons = Array.from(els.addonOptions.querySelectorAll("input:checked")).map((i) => {
      const a = state.addons.find((x) => x.id === Number(i.value));
      return { name: a.name, quantity: 1 };
    });
    els.reviewSummary.innerHTML = `
      <div class="flex justify-between text-sm"><span>Package</span><span class="font-medium">${escapeHtml(state.selectedPackage.name)}</span></div>
      <div class="flex justify-between text-sm"><span>Date</span><span class="font-medium">${els.eventDate.value}</span></div>
      <div class="flex justify-between text-sm"><span>Time</span><span class="font-medium">${els.startTime.value} - ${els.endTime.value}</span></div>
      <div class="flex justify-between text-sm"><span>Guests</span><span class="font-medium">${guests}</span></div>
      <div class="flex justify-between text-sm"><span>Venue</span><span class="font-medium">${escapeHtml(els.venueName.value || "—")}</span></div>
      <div class="flex justify-between text-sm"><span>Contact</span><span class="font-medium">${escapeHtml(els.customerName.value)} &lt;${els.customerEmail.value}&gt;</span></div>
      ${addons.length ? `<div class="flex justify-between text-sm"><span>Add-ons</span><span class="font-medium">${addons.map((a) => a.name + " ×" + a.quantity).join(", ")}</span></div>` : ""}
    `;

    try {
      const res = await window.apiFetch("/api/bookings/quote", {
        method: "POST",
        body: {
          package_slug: state.selectedPackage.slug,
          guest_count: guests || null,
          add_ons: Array.from(els.addonOptions.querySelectorAll("input:checked")).map((i) => ({
            equipment_id: Number(i.value),
            quantity: 1,
          })),
          extras: [],
          promo_code: els.promoCode.value || undefined,
        },
      });
      els.quoteBreakdown.innerHTML = `
        <div class="border-b pb-2 text-xs text-slate-500"><span>Package</span><span>${window.formatMoney(res.package_price)}</span></div>
        ${res.extras_total > 0 ? `<div class="border-b pb-2 text-xs text-slate-500"><span>Add-ons</span><span>+${window.formatMoney(res.extras_total)}</span></div>` : ""}
        <div class="border-b pb-2 text-xs text-slate-500"><span>Delivery</span><span>${window.formatMoney(res.delivery_fee)}</span></div>
        ${res.discount > 0 ? `<div class="border-b pb-2 text-xs text-slate-500"><span>Discount (${res.promo_code})</span><span>-${window.formatMoney(res.discount)}</span></div>` : ""}
        <div class="border-b pb-2 text-xs text-slate-500"><span>Tax</span><span>+${window.formatMoney(res.tax_amount)}</span></div>
        <div class="flex justify-between text-sm font-bold mt-2 pt-2 border-t"><span>Total</span><span>${window.formatMoney(res.total)}</span></div>
        <div class="text-xs text-slate-500 mt-2">Deposit due: ${window.formatMoney(res.deposit_amount)} · Balance: ${window.formatMoney(res.balance_due)}</div>
      `;
    } catch (e) {
      showError("Could not calculate quote.");
    }
  }

  // --------------------------------------------------------------- submit
  els.form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.selectedPackage) {
      showError("Choose a package.");
      return;
    }
    if (!els.eventDate.value || !els.startTime.value || !els.endTime.value) {
      showError("Pick a date and time.");
      return;
    }
    if (!els.customerName.value || !els.customerEmail.value) {
      showError("Name and email are required.");
      return;
    }

    const payload = {
      package_slug: state.selectedPackage.slug,
      event_date: els.eventDate.value,
      start_time: els.startTime.value,
      end_time: els.endTime.value,
      timezone: "America/New_York",
      event_type: "other",
      guest_count: Number(els.guestCount.value) || null,
      venue_name: els.venueName.value || null,
      venue_address: els.venueAddress.value || null,
      customer_name: els.customerName.value,
      customer_email: els.customerEmail.value,
      customer_phone: els.customerPhone.value || null,
      customer_notes: null,
      add_ons: Array.from(els.addonOptions.querySelectorAll("input:checked")).map((i) => ({
        equipment_id: Number(i.value),
        quantity: 1,
      })),
      extras: [],
      promo_code: els.promoCode.value || null,
      source: "web",
    };

    els.submitBtn.disabled = true;
    els.submitBtn.textContent = "Creating booking…";
    els.errorMsg.classList.add("hidden");

    try {
      const booking = await window.apiFetch("/api/bookings", { method: "POST", body: payload });
      window.location.href = `/booking/${booking.reference}`;
    } catch (e) {
      els.submitBtn.disabled = false;
      els.submitBtn.textContent = "Create booking";
      if (e.status === 409 && e.error && e.error.details && e.error.details.conflicts) {
        const names = e.error.details.conflicts.map((c) => c.name).join(", ");
        showError(`Some equipment is already booked: ${names}. Try a different time or package.`);
      } else {
        showError(e.message || "Booking failed. Please try again.");
      }
    }
  });

  function showError(msg) {
    els.errorMsg.textContent = msg;
    els.errorMsg.classList.remove("hidden");
    setTimeout(() => (els.errorMsg.classList.add("hidden")), 5000);
  }

  function escapeHtml(str) {
    const d = document.createElement("div");
    d.textContent = str;
    return d.innerHTML;
  }

  document.addEventListener("DOMContentLoaded", init);
})();
