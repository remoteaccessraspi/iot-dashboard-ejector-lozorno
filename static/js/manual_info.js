(function () {

  const log = document.getElementById("manualInfoLog");
  const form = document.getElementById("manualInfoForm");
  const input = document.getElementById("manualInfoText");
  const send = document.getElementById("manualInfoSend");
  const agentNote = document.getElementById("manualInfoAgentNote");
  const usageLine = document.getElementById("manualInfoUsage");
  const costsBox = document.getElementById("manualInfoCosts");

  const history = [];

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function renderUsage(u) {
    if (!u) return;
    usageLine.textContent = `Questions today ${u.questions_today}/${u.daily_limit}`;
    usageLine.classList.toggle("setup-error", u.questions_today >= u.daily_limit);
  }

  function costStatus(status) {
    const text = {
      not_initialized: "Not loaded yet",
      missing_key: "Admin key is missing",
      missing_project: "Project id is missing",
      disabled: "Cost monitoring is off",
      unauthorized: "Admin key was rejected",
      rate_limit: "OpenAI rate limit, showing the last value",
      timeout: "OpenAI timed out, showing the last value",
      network: "OpenAI is unreachable, showing the last value",
      server: "OpenAI failed, showing the last value",
      bad_config: "Cost settings are invalid",
      stale: "stale",
    };
    return text[status] || status;
  }

  function renderCosts(costs) {
    costsBox.replaceChildren();
    if (!costs) return;
    costsBox.appendChild(el("div", "setup-cost-label", "OpenAI API costs"));
    [
      ["Today", costs.today_usd],
      ["This month", costs.month_usd],
      ["Since tracking start", costs.total_since_tracking_start_usd],
    ].forEach((pair) => {
      const row = el("div", "", pair[0] + "  " + pair[1] + " " + costs.currency);
      costsBox.appendChild(row);
    });
    const note = el("div", "small");
    const bits = [];
    if (costs.last_successful_update_utc) bits.push("Updated " + costs.last_successful_update_utc);
    if (costs.stale) bits.push(costStatus(costs.status));
    note.textContent = bits.join(" · ");
    note.classList.toggle("setup-error", Boolean(costs.stale));
    costsBox.appendChild(note);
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
      renderCosts(data.costs);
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
