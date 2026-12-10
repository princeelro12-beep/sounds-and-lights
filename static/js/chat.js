/* Booking assistant chat — works as the full /chat page and as the floating widget.
 *
 * Replies may come from the AI model (Grok) or the rule engine; both can attach
 * action buttons (e.g. a pre-filled booking link).  The session is stored in
 * localStorage so the page and the widget share one conversation.
 */
(function () {
  "use strict";

  const STORAGE_KEY = "fd_chat_session";
  const BOT_ICON =
    '<svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<rect x="3" y="8" width="18" height="12" rx="2"/><path d="M12 8V4M8 4h8"/><circle cx="8.5" cy="14" r="1"/><circle cx="15.5" cy="14" r="1"/></svg>';
  const DEFAULT_SUGGESTIONS = [
    { label: "📦 Which package fits my event?", value: "Which package would suit my event?" },
    { label: "📅 Is my date free?", value: "I'd like to check if a date is available" },
    { label: "💰 Prices", value: "How much do your packages cost?" },
    { label: "✅ Book an event", value: "I want to book an event" },
    { label: "🚚 Delivery area", value: "Where do you deliver?" },
  ];

  const store = {
    get: () => { try { return localStorage.getItem(STORAGE_KEY); } catch (e) { return null; } },
    set: (v) => { try { localStorage.setItem(STORAGE_KEY, v); } catch (e) {} },
    clear: () => { try { localStorage.removeItem(STORAGE_KEY); } catch (e) {} },
  };

  /** Escape, then allow **bold**, [label](/path) links and bare /book… links. */
  function richText(text) {
    let html = FD.escapeHtml(text);
    html = html.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    html = html.replace(/\[([^\]]{1,80})\]\(((?:\/|https?:\/\/)[^\s)]{1,300})\)/g, (_, label, url) => {
      const external = /^https?:/.test(url);
      return `<a class="font-semibold underline underline-offset-2" href="${url}"${external ? ' target="_blank" rel="noopener"' : ""}>${label}</a>`;
    });
    return html;
  }

  document.addEventListener("DOMContentLoaded", () => {
    const log = document.getElementById("chat-log");
    const form = document.getElementById("chat-form");
    if (!log || !form) return;
    const input = document.getElementById("chat-input");
    const send = document.getElementById("chat-send");
    const sugg = document.getElementById("chat-suggestions");
    const panel = document.getElementById("chat-panel"); // only present in widget mode
    const launcher = document.getElementById("chat-launcher");
    const engineLabel = document.getElementById("chat-engine");
    const greeting = log.innerHTML;
    let sessionKey = null;
    let busy = false;
    let started = false;

    const scrollDown = () => { log.scrollTop = log.scrollHeight; };

    function addBubble(role, text, actions) {
      const row = document.createElement("div");
      row.className = "flex gap-2.5" + (role === "user" ? " justify-end" : "");
      if (role !== "user") row.innerHTML = `<span class="avatar !w-8 !h-8 !bg-ink !text-amber-300 shrink-0">${BOT_ICON}</span>`;
      const bubble = document.createElement("div");
      bubble.className = "bubble " + (role === "user" ? "bubble-user" : "bubble-bot");
      if (role === "user") bubble.textContent = text;
      else bubble.innerHTML = richText(text);
      row.appendChild(bubble);
      log.appendChild(row);
      addActions(actions);
      scrollDown();
    }

    function addActions(actions) {
      const safe = (actions || []).filter((a) => a && a.url && a.url.startsWith("/"));
      if (!safe.length) return;
      const wrap = document.createElement("div");
      wrap.className = "pl-10 flex flex-wrap gap-2";
      safe.forEach((a, i) => {
        const link = document.createElement("a");
        link.href = a.url;
        link.className = `btn btn-sm ${i === 0 ? "btn-primary" : "btn-outline"}`;
        link.textContent = `${a.label} →`;
        wrap.appendChild(link);
      });
      log.appendChild(wrap);
    }

    function addBookingCard(booking) {
      const card = document.createElement("div");
      card.className = "ml-10 card p-4 max-w-sm border-emerald-200 bg-emerald-50";
      card.innerHTML = `<p class="font-semibold text-emerald-800">Booking ${FD.escapeHtml(booking.reference)}</p>
        <p class="text-sm text-emerald-900/80 mt-1">${FD.escapeHtml(booking.package || "")} · ${FD.money(booking.total)}</p>
        <a class="btn btn-dark btn-sm mt-3" href="${FD.escapeHtml(booking.manage_url || "/booking/lookup")}">View booking</a>`;
      log.appendChild(card);
      scrollDown();
    }

    function typing(on) {
      let el = log.querySelector("[data-typing]");
      if (on && !el) {
        el = document.createElement("div");
        el.dataset.typing = "1";
        el.className = "flex gap-2.5";
        el.innerHTML = `<span class="avatar !w-8 !h-8 !bg-ink !text-amber-300 shrink-0">${BOT_ICON}</span><div class="bubble bubble-bot typing" aria-label="Assistant is typing"><span></span><span></span><span></span></div>`;
        log.appendChild(el);
        scrollDown();
      } else if (!on && el) el.remove();
    }

    function renderSuggestions(list) {
      sugg.innerHTML = "";
      (list && list.length ? list : sessionKey ? [] : DEFAULT_SUGGESTIONS).forEach((s) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "chip !py-1.5 !text-[0.8rem] shrink-0";
        b.textContent = s.label;
        b.addEventListener("click", () => sendText(s.value));
        sugg.appendChild(b);
      });
      sugg.hidden = !sugg.children.length;
    }

    async function ensureSession() {
      if (sessionKey) return sessionKey;
      const res = await FD.api("/api/chat/sessions", { method: "POST", body: {} });
      sessionKey = res.session_key;
      store.set(sessionKey);
      return sessionKey;
    }

    async function restore() {
      const saved = store.get();
      if (!saved) return;
      try {
        const msgs = await FD.api(`/api/chat/sessions/${encodeURIComponent(saved)}/messages`);
        sessionKey = saved;
        msgs.slice(-30).forEach((m) => addBubble(m.role === "user" ? "user" : "bot", m.content, m.actions));
      } catch (e) {
        store.clear();
      }
    }

    async function loadEngine() {
      if (!engineLabel) return;
      try {
        const s = await FD.api("/api/chat/status");
        engineLabel.textContent = s.ai
          ? `AI assistant · powered by ${s.engine === "grok" ? "Grok" : s.engine}`
          : "Online · instant answers";
      } catch (e) {}
    }

    async function post(text) {
      return FD.api(`/api/chat/sessions/${encodeURIComponent(sessionKey)}/messages`, { method: "POST", body: { message: text } });
    }

    async function sendText(text) {
      text = (text || "").trim();
      if (!text || busy) return;
      busy = true;
      send.disabled = true;
      input.value = "";
      autosize();
      addBubble("user", text);
      sugg.hidden = true;
      typing(true);
      try {
        await ensureSession();
        let res;
        try {
          res = await post(text);
        } catch (err) {
          if (err.status !== 404) throw err;
          sessionKey = null; // session vanished on the server: start over once
          store.clear();
          await ensureSession();
          res = await post(text);
        }
        typing(false);
        addBubble("bot", res.reply, res.actions);
        if (res.booking) addBookingCard(res.booking);
        renderSuggestions(res.suggestions);
      } catch (err) {
        typing(false);
        const msg = err.status === 429 ? err.message : `Sorry, I couldn't answer that just now. You can call us at ${FD.config.contactPhone}.`;
        addBubble("bot", msg);
      } finally {
        busy = false;
        send.disabled = false;
        input.focus();
      }
    }

    function autosize() {
      input.style.height = "auto";
      input.style.height = Math.min(input.scrollHeight, 140) + "px";
    }

    function start() {
      if (started) return;
      started = true;
      renderSuggestions();
      loadEngine();
      restore();
    }

    form.addEventListener("submit", (e) => { e.preventDefault(); sendText(input.value); });
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendText(input.value); }
    });
    input.addEventListener("input", autosize);
    document.getElementById("chat-reset")?.addEventListener("click", () => {
      sessionKey = null;
      store.clear();
      log.innerHTML = greeting;
      renderSuggestions();
      input.focus();
    });

    if (!panel) {
      start(); // full chat page
      input.focus();
      return;
    }

    // ---------------------------------------------------------- widget mode
    const open = () => {
      panel.hidden = false;
      launcher.hidden = true;
      launcher.setAttribute("aria-expanded", "true");
      start();
      setTimeout(() => { input.focus(); scrollDown(); }, 50);
    };
    const close = () => {
      panel.hidden = true;
      launcher.hidden = false;
      launcher.setAttribute("aria-expanded", "false");
      launcher.focus();
    };
    launcher.addEventListener("click", open);
    document.getElementById("chat-close").addEventListener("click", close);
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !panel.hidden) close(); });
    // any element with data-open-chat="question" opens the widget (and optionally asks it)
    document.addEventListener("click", (e) => {
      const trigger = e.target.closest("[data-open-chat]");
      if (!trigger) return;
      e.preventDefault();
      open();
      if (trigger.dataset.openChat) sendText(trigger.dataset.openChat);
    });
  });
})();
