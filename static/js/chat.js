"use strict";

(function () {
  const input = document.getElementById("chat-input");
  const send = document.getElementById("chat-send");
  const messages = document.getElementById("chat-messages");
  const suggestions = document.getElementById("chat-suggestions");

  let sessionKey = null;

  async function ensureSession() {
    if (sessionKey) return sessionKey;
    const res = await window.apiFetch("/api/chat/sessions", { method: "POST", body: {} });
    sessionKey = res.session_key;
    return sessionKey;
  }

  function addMessage(role, content, intent) {
    const wrap = document.createElement("div");
    wrap.className = "flex gap-3 " + (role === "user" ? "flex-row-reverse" : "");
    const bubble = document.createElement("div");
    bubble.className =
      role === "user"
        ? "bg-amber-600 text-white p-3 rounded-lg rounded-tl-none text-sm max-w-[80%]"
        : "bg-slate-100 p-3 rounded-lg rounded-tr-none text-sm text-slate-700 max-w-[80%]";
    bubble.textContent = content;
    wrap.appendChild(bubble);
    messages.appendChild(wrap);
    messages.scrollTop = messages.scrollHeight;
    return wrap;
  }

  function addSystem(content) {
    const el = document.createElement("div");
    el.className = "flex justify-center my-2";
    el.innerHTML = `<span class="text-[10px] text-slate-400 bg-slate-100 px-2 py-0.5 rounded">${content}</span>`;
    messages.appendChild(el);
    messages.scrollTop = messages.scrollHeight;
  }

  function renderSuggestions(list) {
    suggestions.innerHTML = "";
    list.forEach((s) => {
      const btn = document.createElement("button");
      btn.className = "suggestion text-xs border border-slate-200 rounded-full px-3 py-1 bg-white text-slate-700 hover:bg-slate-50 transition";
      btn.textContent = s.label;
      btn.addEventListener("click", () => {
        input.value = s.value;
        sendMessage();
      });
      suggestions.appendChild(btn);
    });
  }

  async function sendMessage() {
    const text = input.value.trim();
    if (!text || !sessionKey) return;
    input.value = "";
    send.disabled = true;
    addMessage("user", text);

    try {
      const res = await window.apiFetch(`/api/chat/sessions/${encodeURIComponent(sessionKey)}/messages`, {
        method: "POST",
        body: { message: text },
      });
      addMessage("bot", res.reply, res.intent);
      renderSuggestions(res.suggestions || []);
      if (res.booking) {
        addSystem("Booking created: " + res.booking.reference + " — " + window.formatMoney(res.booking.total));
        const go = document.createElement("button");
        go.className = "mt-2 text-sm text-amber-600 hover:underline font-medium";
        go.textContent = "View my booking →";
        go.addEventListener("click", () => (window.location.href = `/booking/${res.booking.reference}`));
        messages.appendChild(go);
        messages.scrollTop = messages.scrollHeight;
      }
    } catch (e) {
      addMessage("bot", "Sorry, something went wrong. Please try again or call +1 (555) 014-2200.");
    } finally {
      send.disabled = false;
      input.focus();
    }
  }

  send.addEventListener("click", sendMessage);
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") sendMessage(); });

  ensureSession().then(() => {
    input.focus();
  });
})();
