/* Conversation thread view shared by the customer portal and the admin console.
 *
 * <div id="thread" data-api="/api/customer/messages/12" data-me="customer"></div>
 */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", () => {
    const root = document.getElementById("thread");
    if (!root) return;
    const api = root.dataset.api;
    const me = root.dataset.me; // "customer" | "admin"
    const log = document.getElementById("thread-log");
    const form = document.getElementById("reply-form");
    const input = form.elements.content;
    const subjectEl = document.getElementById("thread-subject");
    const metaEl = document.getElementById("thread-meta");
    let lastCount = -1;

    function dayLabel(iso) {
      const d = FD.parseDate(iso);
      const today = new Date();
      const yest = new Date(Date.now() - 86400000);
      if (d.toDateString() === today.toDateString()) return "Today";
      if (d.toDateString() === yest.toDateString()) return "Yesterday";
      return FD.fmtDate(iso, { weekday: "short", month: "short", day: "numeric", year: "numeric" });
    }

    function render(conv) {
      subjectEl.textContent = conv.subject;
      const bits = [];
      if (conv.booking_reference) bits.push(`Booking <span class="font-mono">${FD.escapeHtml(conv.booking_reference)}</span>`);
      if (me === "admin" && conv.customer_name) bits.push(FD.escapeHtml(conv.customer_name));
      bits.push(`<span class="badge badge--${conv.status}">${FD.titleCase(conv.status)}</span>`);
      metaEl.innerHTML = bits.join(" · ");
      document.dispatchEvent(new CustomEvent("thread:loaded", { detail: conv }));

      if (conv.messages.length === lastCount) return;
      const atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 80;
      lastCount = conv.messages.length;
      let html = "";
      let lastDay = "";
      conv.messages.forEach((m) => {
        const day = dayLabel(m.created_at);
        if (day !== lastDay) {
          html += `<div class="text-center my-2"><span class="text-[11px] font-semibold text-slate-400 bg-slate-100 rounded-full px-2.5 py-0.5">${day}</span></div>`;
          lastDay = day;
        }
        const mine = m.sender_type === me;
        const who = mine ? "You" : (m.sender_type === "admin" ? `${m.sender_name} · Team` : m.sender_name);
        const time = FD.parseDate(m.created_at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
        html += `<div class="flex flex-col ${mine ? "items-end" : "items-start"}">
          <div class="bubble ${mine ? "bubble-user" : "bubble-bot"}">${FD.escapeHtml(m.content)}</div>
          <span class="text-[11px] text-slate-400 mt-1 px-1">${FD.escapeHtml(who)} · ${time}</span></div>`;
      });
      log.innerHTML = html || `<p class="text-center text-sm text-slate-500 py-10">No messages yet.</p>`;
      if (atBottom || lastCount <= conv.messages.length) log.scrollTop = log.scrollHeight;
    }

    async function load(markRead) {
      try {
        const conv = await FD.api(api);
        render(conv);
        if (markRead && conv.unread_count > 0) FD.api(`${api}/read`, { method: "PATCH" }).catch(() => {});
      } catch (err) {
        log.innerHTML = `<div class="alert alert-danger m-4">${FD.icon("alert")}<div>${FD.escapeHtml(err.message)}</div></div>`;
      }
    }

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const content = input.value.trim();
      if (!content) return input.focus();
      const btn = form.querySelector("button[type=submit]");
      FD.setLoading(btn, true, "Sending…");
      try {
        const conv = await FD.api(`${api}/reply`, { method: "POST", body: { content } });
        input.value = "";
        input.style.height = "";
        render(conv);
        log.scrollTop = log.scrollHeight;
      } catch (err) {
        FD.toast(err.message, "error");
      } finally {
        FD.setLoading(btn, false);
        input.focus();
      }
    });
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) form.requestSubmit();
    });
    input.addEventListener("input", () => {
      input.style.height = "auto";
      input.style.height = Math.min(input.scrollHeight, 200) + "px";
    });

    window.FDThread = { reload: () => load(false) };
    load(true);
    setInterval(() => document.visibilityState === "visible" && load(true), 20000);
  });
})();
