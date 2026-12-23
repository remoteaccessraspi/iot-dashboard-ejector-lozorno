(function () {

  const log = document.getElementById("manualInfoLog");
  const form = document.getElementById("manualInfoForm");
  const input = document.getElementById("manualInfoText");
  const send = document.getElementById("manualInfoSend");
  const agentNote = document.getElementById("manualInfoAgentNote");
  const usageLine = document.getElementById("manualInfoUsage");

  const history = [];

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function renderUsage(u) {
    if (!u) return;
    const now = Number(u.questions_today);
    const limit = Number(u.daily_limit);
    const nowNode = document.getElementById("manualInfoUsageNow");
    const limitNode = document.getElementById("manualInfoUsageLimit");
    const fill = document.getElementById("manualInfoUsageFill");
    if (nowNode) nowNode.textContent = Number.isFinite(now) ? String(now) : "-";
    if (limitNode) limitNode.textContent = Number.isFinite(limit) ? String(limit) : "-";
    const ratio = limit > 0
      ? Math.min(1, Math.max(0, now / limit))
      : (now > 0 ? 1 : 0);
    if (fill) fill.style.width = (ratio * 100) + "%";
    usageLine.classList.toggle("setup-error", Number.isFinite(now) && Number.isFinite(limit) && now >= limit);
  }

  function scroll() {
    log.scrollTop = log.scrollHeight;
  }

  function say(role, text) {
    log.appendChild(el("div", "setup-msg setup-" + role, text));
    scroll();
  }

  async function post(url, body) {
    const response = await fetch(url, {
      method: "POST",
      cache: "no-store",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body || {}),
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
      throw new Error(typeof data.detail === "string" ? data.detail : "The request failed.");
    }

    return data;
  }

  async function ask(text) {
    say("user", text);
    send.disabled = input.disabled = true;
    const waiting = el("div", "setup-msg setup-wait", "The agent is thinking…");
    log.appendChild(waiting);
    scroll();

    try {
      const data = await post("/api/manual-info/chat", {text: text, history: history});
      waiting.remove();
      renderUsage(data.usage);
      say("agent", data.reply);
      history.push({role: "user", content: text});
      history.push({role: "assistant", content: data.reply});
      refresh();
    } catch (error) {
      waiting.remove();
      say("error", error.message);
    } finally {
      send.disabled = input.disabled = false;
      input.focus();
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const text = input.value.trim();
    if (!text || send.disabled) return;
    input.value = "";
    ask(text);
  });

  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      form.requestSubmit();
    }
  });

  async function refresh() {
    try {
      const response = await fetch("/api/manual-info/status", {cache: "no-store"});
      if (!response.ok) return;
      const data = await response.json();
      renderUsage(data.usage);
      agentNote.textContent = data.agent
        ? ""
        : "The agent is disabled in common.yaml.";
    } catch (error) {
      return;
    }
  }

  refresh();
  window.setInterval(refresh, 10000);
  input.focus();

})();
