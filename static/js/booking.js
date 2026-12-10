/* Booking wizard: 4 validated steps, live availability + quote, guest or signed-in checkout. */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", () => {
    const { config, initial, packageInfo } = window.BOOKING;
    const form = document.getElementById("booking-form");
    const $ = (id) => document.getElementById(id);
    const steps = FD.$$("[data-step]", form);
    const indicators = FD.$$("[data-step-indicator]");
    const TOTAL = steps.length;

    const state = {
      step: 1,
      availability: null, // null = unknown, true/false after a check
      checking: false,
      quote: null,
      promoChecked: "",
      firstRender: true,
    };

    // ---------------------------------------------------------- helpers
    const pkgSlug = () => (form.querySelector("input[name=package_slug]:checked") || {}).value || "";
    const pkg = () => packageInfo[pkgSlug()] || null;
    const val = (name) => (form.elements[name] ? String(form.elements[name].value || "").trim() : "");

    function addons() {
      return FD.$$("[data-addon]", form)
        .map((q) => ({ equipment_id: Number(q.dataset.addon), quantity: Number(q.querySelector("input").value) || 0, name: q.dataset.name }))
        .filter((a) => a.quantity > 0);
    }

    function minDate() {
      const d = new Date(Date.now() + config.minLeadHours * 3600 * 1000);
      return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    }

    function durationText() {
      const s = val("start_time"), e = val("end_time");
      if (!s || !e) return "";
      const [sh, sm] = s.split(":").map(Number);
      const [eh, em] = e.split(":").map(Number);
      let mins = eh * 60 + em - (sh * 60 + sm);
      const overnight = mins <= 0;
      if (overnight) mins += 24 * 60;
      const h = Math.floor(mins / 60), m = mins % 60;
      return `${h ? h + " hr" + (h > 1 ? "s" : "") : ""}${m ? " " + m + " min" : ""}${overnight ? " — ends the next day" : ""}`;
    }

    // ---------------------------------------------------------- prefill
    function prefill() {
      const dateInput = $("event_date");
      dateInput.min = minDate();
      const max = new Date(Date.now() + config.maxDaysAhead * 86400000);
      dateInput.max = `${max.getFullYear()}-${String(max.getMonth() + 1).padStart(2, "0")}-${String(max.getDate()).padStart(2, "0")}`;
      if (initial.date) dateInput.value = initial.date;
      if (initial.start) $("start_time").value = initial.start;
      if (initial.end) $("end_time").value = initial.end;
      if (initial.guests) $("guest_count").value = initial.guests;
      if (initial.addons) {
        initial.addons.split(",").forEach((pair) => {
          const [id, qty] = pair.split(":");
          const q = form.querySelector(`[data-addon="${Number(id)}"] input`);
          if (q) q.value = Math.min(Number(q.max) || 50, Math.max(0, Number(qty) || 0));
        });
      }
      if (config.customer) {
        $("customer_name").value = config.customer.name || "";
        $("customer_email").value = config.customer.email || "";
      }
      if (initial.package) {
        const radio = form.querySelector(`input[name=package_slug][value="${CSS.escape(initial.package)}"]`);
        if (radio) radio.checked = true;
      }
      syncPackageCards();
    }

    function syncPackageCards() {
      FD.$$(".option-card[data-package]", form).forEach((card) => {
        const on = card.dataset.package === pkgSlug();
        card.classList.toggle("is-selected", on);
        card.querySelector("input").setAttribute("aria-checked", on);
      });
      const p = pkg();
      const hint = $("guest-hint");
      if (p) {
        const g = $("guest_count");
        g.min = p.min || 1;
        if (p.max) g.max = p.max; else g.removeAttribute("max");
        hint.textContent = p.max ? `${p.name} suits ${p.min}–${p.max} guests.` : `${p.name} suits ${p.min}+ guests.`;
        if (!g.value) g.value = p.min || "";
      }
    }

    // ---------------------------------------------------------- steps
    function showStep(n) {
      state.step = n;
      steps.forEach((s) => (s.hidden = Number(s.dataset.step) !== n));
      indicators.forEach((ind) => {
        const i = Number(ind.dataset.stepIndicator);
        ind.classList.toggle("is-done", i < n);
        ind.classList.toggle("is-current", i === n);
        const label = ind.querySelector(".step-label");
        label.classList.toggle("!text-white", i === n);
        label.classList.toggle("!text-brand-300", i < n);
        label.classList.toggle("!text-white/50", i > n);
      });
      $("back-btn").hidden = n === 1;
      const last = n === TOTAL;
      $("next-btn").hidden = last;
      $("submit-btn").hidden = !last;
      $("m-next-btn").innerHTML = last ? `${FD.icon("check", "w-4 h-4")} Send request` : `Continue ${FD.icon("chevron-right", "w-4 h-4")}`;
      if (n === 2) checkAvailability();
      if (n === TOTAL) renderReview();
      FD.clearErrors(form);
      if (!state.firstRender) {
        window.scrollTo({ top: 0, behavior: "smooth" });
        const heading = steps[n - 1].querySelector("h2");
        if (heading) { heading.setAttribute("tabindex", "-1"); heading.focus({ preventScroll: true }); }
      }
      state.firstRender = false;
    }

    function error(msg) {
      FD.showFormError(form, { message: msg });
      return false;
    }

    function validateStep(n) {
      FD.clearErrors(form);
      if (n === 1 && !pkgSlug()) return error("Please choose a package to continue.");
      if (n === 2) {
        let ok = true;
        if (!val("event_date")) ok = FD.fieldError(form, "event_date", "Pick your event date") && false;
        else if (val("event_date") < $("event_date").min) ok = FD.fieldError(form, "event_date", `Bookings need at least ${config.minLeadHours} hours' notice`) && false;
        if (!val("start_time")) ok = FD.fieldError(form, "start_time", "Add a start time") && false;
        if (!val("end_time")) ok = FD.fieldError(form, "end_time", "Add an end time") && false;
        if (!ok) return false;
        if (state.availability === false) return error("Those times aren't available for this package. Try another time, date or one of the suggested packages.");
      }
      if (n === 3) {
        const g = Number(val("guest_count"));
        const p = pkg();
        if (!g || g < 1) return FD.fieldError(form, "guest_count", "How many guests are you expecting?") && false;
        if (p && g < p.min) return FD.fieldError(form, "guest_count", `${p.name} needs at least ${p.min} guests — consider a smaller package`) && false;
        if (p && p.max && g > p.max) return FD.fieldError(form, "guest_count", `${p.name} supports up to ${p.max} guests — consider a larger package`) && false;
      }
      if (n === 4) {
        let ok = true;
        if (val("customer_name").length < 2) { FD.fieldError(form, "customer_name", "Please enter your full name"); ok = false; }
        if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(val("customer_email"))) { FD.fieldError(form, "customer_email", "Enter a valid email address"); ok = false; }
        if (!val("venue_address")) { FD.fieldError(form, "venue_address", "Where should we deliver the equipment?"); ok = false; }
        if (!form.elements.agree.checked) { FD.fieldError(form, "agree", "Please tick to confirm"); ok = false; }
        if (!ok) { const f = form.querySelector("[aria-invalid=true]"); if (f) f.focus(); }
        return ok;
      }
      return true;
    }

    function next() {
      if (state.step === TOTAL) return form.requestSubmit();
      if (state.step === 2 && state.checking) return; // wait for availability
      if (!validateStep(state.step)) return;
      showStep(state.step + 1);
    }

    // ---------------------------------------------------------- availability
    const availBox = $("availability");
    let availSeq = 0;
    async function checkAvailability() {
      $("duration-hint").textContent = durationText() ? `Event length: ${durationText()}` : "";
      if (!pkgSlug() || !val("event_date") || !val("start_time") || !val("end_time")) {
        state.availability = null;
        availBox.innerHTML = "";
        return;
      }
      const seq = ++availSeq;
      state.checking = true;
      availBox.innerHTML = `<div class="flex items-center gap-2 text-sm text-slate-500"><span class="spinner w-4 h-4"></span> Checking live availability…</div>`;
      try {
        const res = await FD.api("/api/availability", {
          method: "POST",
          body: { package_slug: pkgSlug(), event_date: val("event_date"), start_time: val("start_time"), end_time: val("end_time"), timezone: config.timezone },
        });
        if (seq !== availSeq) return;
        state.availability = res.available;
        const p = pkg();
        if (res.available) {
          availBox.innerHTML = `<div class="alert alert-success">${FD.icon("check")}<div><strong>Available!</strong> ${FD.escapeHtml(p.name)} is free on ${FD.escapeHtml(FD.fmtDate(val("event_date")))}.
            <span class="block text-xs opacity-80 mt-0.5">We'll arrive ${p.setup} min before to set up.</span></div></div>`;
        } else {
          const items = (res.conflicts || []).map((c) => FD.escapeHtml(c.name)).join(", ");
          const alts = (res.alternatives || []).map((a) =>
            `<button type="button" class="chip" data-switch="${FD.escapeHtml(a.slug)}">${FD.escapeHtml(a.name)} · ${FD.money(a.base_price)}</button>`).join("");
          availBox.innerHTML = `<div class="alert alert-warning">${FD.icon("alert")}<div><strong>Not available at that time.</strong>
            Some equipment (${items || "gear"}) is already booked. Try a different time or date${alts ? ", or switch to a package that's free:" : "."}
            ${alts ? `<div class="flex flex-wrap gap-2 mt-3">${alts}</div>` : ""}</div></div>`;
          FD.$$("[data-switch]", availBox).forEach((b) => b.addEventListener("click", () => {
            const radio = form.querySelector(`input[name=package_slug][value="${CSS.escape(b.dataset.switch)}"]`);
            if (radio) { radio.checked = true; syncPackageCards(); refreshQuote(); checkAvailability(); }
          }));
        }
      } catch (err) {
        if (seq !== availSeq) return;
        state.availability = err.status === 422 ? false : null;
        availBox.innerHTML = `<div class="alert alert-${err.status === 422 ? "warning" : "info"}">${FD.icon("info")}<div>${FD.escapeHtml(err.message)}</div></div>`;
      } finally {
        if (seq === availSeq) state.checking = false;
      }
    }
    const checkSoon = FD.debounce(checkAvailability, 350);

    // ---------------------------------------------------------- quote
    let quoteSeq = 0;
    async function refreshQuote() {
      const p = pkg();
      $("sum-package").textContent = p ? p.name : "Choose a package";
      const d = val("event_date");
      $("sum-when").textContent = d ? `${FD.fmtDate(d)}, ${FD.fmtTime(val("start_time"))} – ${FD.fmtTime(val("end_time"))}` : "Date not set";
      const g = Number(val("guest_count")) || 0;
      $("sum-guests").textContent = g ? `${g} guests` : "Guests not set";
      if (!p) return;
      const seq = ++quoteSeq;
      const promo = val("promo_code").toUpperCase();
      try {
        const q = await FD.api("/api/bookings/quote", {
          method: "POST",
          body: { package_slug: pkgSlug(), guest_count: g || null, add_ons: addons().map(({ equipment_id, quantity }) => ({ equipment_id, quantity })), promo_code: promo || null },
        });
        if (seq !== quoteSeq) return;
        state.quote = q;
        const line = (label, v, cls = "") => `<div class="price-line ${cls}"><span>${label}</span><span>${v}</span></div>`;
        $("sum-lines").innerHTML =
          line("Package", FD.money(q.package_price)) +
          (q.extras_total > 0 ? line("Extras", FD.money(q.extras_total)) : "") +
          (q.technician_total > 0 ? line("Technician", FD.money(q.technician_total)) : "") +
          (q.delivery_fee > 0 ? line("Delivery", FD.money(q.delivery_fee)) : "") +
          (q.discount > 0 ? line(`Discount (${FD.escapeHtml(q.promo_code)})`, "−" + FD.money(q.discount), "!text-emerald-700") : "") +
          line(`Tax (${Math.round(q.tax_rate * 1000) / 10}%)`, FD.money(q.tax_amount));
        $("sum-total").textContent = FD.money(q.total);
        $("m-sum-total").textContent = FD.money(q.total);
        $("m-sum-label").textContent = `${p.name} · estimated total`;
        $("sum-deposit").textContent = `${FD.money(q.deposit_amount)} deposit confirms your booking`;
        const msg = $("promo-msg");
        if (promo) {
          msg.textContent = q.promo_message || "";
          msg.className = `hint ${q.promo_valid ? "!text-emerald-700" : "!text-red-600"}`;
        } else {
          msg.textContent = "";
        }
        state.promoChecked = promo;
      } catch (err) {
        if (seq === quoteSeq) $("sum-lines").innerHTML = `<p class="text-sm text-red-600">${FD.escapeHtml(err.message)}</p>`;
      }
    }
    const quoteSoon = FD.debounce(refreshQuote, 250);

    // ---------------------------------------------------------- review
    function renderReview() {
      const p = pkg();
      const rows = [
        ["Package", p ? p.name : "—"],
        ["When", `${FD.fmtDate(val("event_date"))}, ${FD.fmtTime(val("start_time"))} – ${FD.fmtTime(val("end_time"))}`],
        ["Guests", val("guest_count") || "—"],
        ["Extras", addons().map((a) => `${a.quantity}× ${a.name}`).join(", ") || "None"],
        ["Total", state.quote ? FD.money(state.quote.total) : "—"],
        ["Deposit to confirm", state.quote ? FD.money(state.quote.deposit_amount) : "—"],
      ];
      $("review").innerHTML = rows.map(([k, v]) => `<div class="kv"><dt>${k}</dt><dd>${FD.escapeHtml(v)}</dd></div>`).join("");
    }

    // ---------------------------------------------------------- events
    form.addEventListener("change", (e) => {
      if (e.target.name === "package_slug") {
        syncPackageCards();
        refreshQuote();
        state.availability = null;
        // picking a package is the whole of step 1 — move on automatically
        if (state.step === 1) setTimeout(() => showStep(2), 150);
      }
    });
    ["event_date", "start_time", "end_time"].forEach((id) => $(id).addEventListener("input", () => { state.availability = null; checkSoon(); quoteSoon(); }));
    $("guest_count").addEventListener("input", quoteSoon);
    FD.$$("[data-addon]", form).forEach((q) => {
      const input = q.querySelector("input");
      q.querySelectorAll("[data-step-by]").forEach((b) => b.addEventListener("click", () => {
        input.value = Math.min(Number(input.max) || 50, Math.max(0, (Number(input.value) || 0) + Number(b.dataset.stepBy)));
        quoteSoon();
      }));
      input.addEventListener("input", quoteSoon);
    });
    $("promo-apply").addEventListener("click", refreshQuote);
    $("promo_code").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); refreshQuote(); } });
    $("next-btn").addEventListener("click", next);
    $("m-next-btn").addEventListener("click", next);
    $("back-btn").addEventListener("click", () => showStep(Math.max(1, state.step - 1)));
    $("m-sum-toggle").addEventListener("click", () => {
      const lines = state.quote ? $("sum-lines").innerText.replace(/\n+/g, " · ") : "Choose a package to see your price.";
      FD.toast(lines, "info", 6000);
    });

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!validateStep(4)) return;
      if (val("promo_code") && state.quote && !state.quote.promo_valid) {
        FD.fieldError(form, "promo_code", "Remove or fix the promo code first");
        FD.toast(state.quote.promo_message || "That promo code can't be used.", "error");
        return;
      }
      const btn = $("submit-btn");
      FD.setLoading(btn, true, "Sending request…");
      FD.setLoading($("m-next-btn"), true, "Sending…");
      const payload = {
        package_slug: pkgSlug(),
        event_date: val("event_date"),
        start_time: val("start_time"),
        end_time: val("end_time"),
        timezone: config.timezone,
        event_type: val("event_type") || "other",
        guest_count: Number(val("guest_count")) || null,
        venue_name: val("venue_name") || null,
        venue_address: val("venue_address") || null,
        customer_name: val("customer_name"),
        customer_email: val("customer_email"),
        customer_phone: val("customer_phone") || null,
        customer_notes: val("customer_notes") || null,
        add_ons: addons().map(({ equipment_id, quantity }) => ({ equipment_id, quantity })),
        promo_code: val("promo_code").toUpperCase() || null,
      };
      try {
        const b = await FD.api("/api/bookings", { method: "POST", body: payload });
        window.location.href = `/booking/${encodeURIComponent(b.reference)}?t=${encodeURIComponent(b.access_token)}&new=1`;
      } catch (err) {
        FD.setLoading(btn, false);
        FD.setLoading($("m-next-btn"), false);
        if (err.status === 409) {
          state.availability = false;
          showStep(2);
          availBox.innerHTML = `<div class="alert alert-warning">${FD.icon("alert")}<div><strong>Someone just booked that slot.</strong> ${FD.escapeHtml(err.message)}</div></div>`;
          return;
        }
        const field = err.details && err.details.field;
        if (field === "promo_code") {
          FD.toast(err.message, "error");
          $("promo-msg").textContent = err.message;
          $("promo-msg").className = "hint !text-red-600";
          return;
        }
        FD.showFormError(form, err);
      }
    });

    // ---------------------------------------------------------- go
    prefill();
    refreshQuote();
    // a package chosen on a previous page (or from the home-page checker) skips step 1
    showStep(pkgSlug() ? 2 : 1);
  });
})();
