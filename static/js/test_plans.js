(function () {
  const refreshEl = document.getElementById("refreshMs");
  const lastEl = document.getElementById("lastUpdate");
  const dbEl = document.getElementById("dbStatus");
  const selectEl = document.getElementById("planSelect");
  const confirmBtn = document.getElementById("planConfirm");
  const endBtn = document.getElementById("planEnd");
  const controls = document.getElementById("planControls");
  const noteEl = document.getElementById("planNote");
  const statusEl = document.getElementById("planStatus");
  const tableEl = document.getElementById("planTable");
  const manualBox = document.getElementById("manualBox");
  const autoBox = document.getElementById("autoBox");
  const freqInput = document.getElementById("freqInput");
  const kpaInput = document.getElementById("kpaInput");
  const manualBtn = document.getElementById("modeManual");
  const autoBtn = document.getElementById("modeAutomatic");

  if (refreshEl) refreshEl.textContent = String(REFRESH_MS);

  let state = null;
  let freqDirty = false;
  let kpaDirty = false;

  function num(value, digits) {
    const n = Number(value);
    return Number.isFinite(n) ? n.toFixed(digits) : "-";
  }

  function row(name, value) {
    const tr = document.createElement("tr");
    const a = document.createElement("td");
    const b = document.createElement("td");
    a.textContent = name;
    b.textContent = value;
    tr.append(a, b);
    return tr;
  }

  async function post(url, body) {
    const response = await fetch(url, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      cache: "no-store",
      body: JSON.stringify(body || {}),
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(payload.detail || response.statusText);
    }
    return payload;
  }

  function activePlan() {
    return state && state.active;
  }

  function render() {
    if (!state) return;
    const plan = activePlan();
    const ids = Array.from(selectEl.options).map((option) => option.value).join(",");
    const nextIds = state.plans.map((item) => item.id).join(",");
    if (ids !== nextIds) {
      const selected = selectEl.value;
      selectEl.replaceChildren();
      for (const item of state.plans) {
        const option = document.createElement("option");
        option.value = item.id;
        option.textContent = item.name;
        selectEl.append(option);
      }
      if (selected) selectEl.value = selected;
    }
    if (plan) {
      selectEl.value = plan.id;
      selectEl.disabled = true;
      confirmBtn.hidden = true;
      endBtn.hidden = false;
      controls.hidden = false;
    } else {
      selectEl.disabled = false;
      confirmBtn.hidden = false;
      endBtn.hidden = true;
      controls.hidden = true;
    }

    const manual = plan && state.mode === "manual";
    const automatic = plan && state.mode === "automatic";
    manualBox.hidden = !manual;
    autoBox.hidden = !automatic;
    manualBtn.classList.toggle("btn-run", manual);
    autoBtn.classList.toggle("btn-run", automatic);

    if (manual && plan) {
      freqInput.min = String(plan.frequency_min_hz);
      freqInput.max = String(plan.frequency_max_hz);
      freqInput.step = String(plan.frequency_step_hz);
      const freqLabel = document.getElementById("freqLabel");
      if (freqLabel) {
        freqLabel.textContent = "Frequency " + plan.frequency_min_hz + "–" + plan.frequency_max_hz + " Hz";
      }
      if (!freqDirty && state.frequency_hz !== "") freqInput.value = state.frequency_hz;
      const shown = Number(freqInput.value);
      document.getElementById("freqDown").disabled = Number.isFinite(shown) && shown <= plan.frequency_min_hz;
      document.getElementById("freqUp").disabled = Number.isFinite(shown) && shown >= plan.frequency_max_hz;
    }
    if (automatic && !kpaDirty && state.setpoint_kpa !== "") {
      kpaInput.min = String(state.setpoint_min);
      kpaInput.max = String(state.setpoint_max);
      kpaInput.value = state.setpoint_kpa;
    }

    const sourceNames = {
      "0": "Keypad",
      "1": "Analog input 1",
      "2": "Analog input 2",
      "3": "Analog input 3",
      "4": "Pulse input",
      "7": "Pressure control (internal PID regulator)",
      "8": "Manual frequency",
    };
    const sourceCode = String(state.frequency_source || "");
    const sourceLabel = sourceNames[sourceCode] || (sourceCode ? "Other" : "-");
    const pressureName = state.pressure_alias || "p_gen_prim_from_frq";
    const pressureText = num(state.pressure_kpa, 1) + " kPa";
    const pressureNameEl = document.getElementById("genPressureName");
    const pressureEl = document.getElementById("genPressure");
    if (pressureNameEl) pressureNameEl.textContent = pressureName;
    if (pressureEl) pressureEl.textContent = pressureText;

    tableEl.replaceChildren(
      row("Drive", state.drive_running ? "RUN" : "STOP"),
      row("External stop", state.external_stop ? "ON" : "off"),
      row("Frequency", num(state.frequency_actual_hz, 2) + " Hz"),
      row("Set frequency", num(state.frequency_set_hz, 2) + " Hz"),
      row("Frequency source", sourceLabel),
      row("Valve", (state.valve_mode || "-") + " / " + num(state.valve_actual_pct, 1) + " %"),
      row("Valve phase", state.valve_phase || "-"),
    );

    const bits = [];
    if (plan && plan.alarms === false) bits.push("Alarms off");
    if (plan) bits.push("Valve target " + plan.valve_percent + " %");
    if (plan && state.mode === "manual") {
      bits.push("Leaving this card switches back to Automatic");
    }
    if (plan && state.valve_phase && state.drive_running === 0) {
      bits.push("Valve moves to the target when the pump is running");
    }
    noteEl.textContent = bits.join(". ");
    statusEl.textContent = "";
  }

  async function refresh() {
    try {
      const response = await fetch("/api/test-plans", {cache: "no-store"});
      if (response.status === 401) {
        location.href = "/";
        return;
      }
      if (!response.ok) throw new Error("status");
      state = await response.json();
      dbEl.textContent = "OK";
      dbEl.className = "pill ok";
      lastEl.textContent = new Date().toISOString().slice(0, 19).replace("T", " ");
      render();
    } catch (error) {
      dbEl.textContent = "ERROR";
      dbEl.className = "pill bad";
    }
  }

  function frequencyLimits() {
    const plan = activePlan();
    return {
      min: plan ? Number(plan.frequency_min_hz) : 0,
      max: plan ? Number(plan.frequency_max_hz) : 50,
      step: plan ? Number(plan.frequency_step_hz) : 0.5,
    };
  }

  function stepFrequency(direction) {
    const plan = activePlan();
    if (!plan) return;
    const limits = frequencyLimits();
    const current = freqInput.value === "" ? Number(state.frequency_hz) : Number(freqInput.value);
    const base = Number.isFinite(current) ? current : limits.min;
    let next = Math.round((base + direction * limits.step) * 10) / 10;
    if (next < limits.min) next = limits.min;
    if (next > limits.max) next = limits.max;
    if (next === base) return;
    freqInput.value = String(next);
    freqDirty = false;
    sendFrequency(next);
  }

  async function sendFrequency(hz) {
    try {
      await post("/api/test-plans/frequency", {hz: hz});
      statusEl.textContent = hz + " Hz queued";
      refresh();
    } catch (error) {
      statusEl.textContent = error.message;
    }
  }

  confirmBtn.addEventListener("click", async () => {
    try {
      await post("/api/test-plans/confirm", {id: selectEl.value});
      refresh();
    } catch (error) {
      noteEl.textContent = error.message;
    }
  });

  endBtn.addEventListener("click", async () => {
    try {
      await post("/api/test-plans/end", {});
      refresh();
    } catch (error) {
      noteEl.textContent = error.message;
    }
  });

  function leaveToAutomatic() {
    if (!state || !state.active || state.mode === "automatic") return;
    const payload = new Blob(
      [JSON.stringify({mode: "automatic"})],
      {type: "application/json"},
    );
    navigator.sendBeacon("/api/test-plans/mode", payload);
  }

  window.addEventListener("pagehide", leaveToAutomatic);

  manualBtn.addEventListener("click", () => {
    freqDirty = false;
    freqInput.value = "0";
    post("/api/test-plans/mode", {mode: "manual"}).then(refresh).catch((error) => {
      statusEl.textContent = error.message;
    });
  });
  autoBtn.addEventListener("click", () => post("/api/test-plans/mode", {mode: "automatic"}).then(refresh).catch((error) => {
    statusEl.textContent = error.message;
  }));

  document.getElementById("freqDown").addEventListener("click", () => stepFrequency(-1));
  document.getElementById("freqUp").addEventListener("click", () => stepFrequency(1));
  document.getElementById("freqSet").addEventListener("click", () => {
    const limits = frequencyLimits();
    const hz = Math.round(Number(freqInput.value) * 10) / 10;
    if (!Number.isFinite(hz) || hz < limits.min || hz > limits.max) {
      statusEl.textContent = "Frequency is " + limits.min + "–" + limits.max + " Hz";
      return;
    }
    freqDirty = false;
    freqInput.value = String(hz);
    sendFrequency(hz);
  });
  freqInput.addEventListener("input", () => {
    freqDirty = true;
  });

  document.getElementById("kpaSet").addEventListener("click", async () => {
    try {
      await post("/api/gd20/setpoint", {setpoint_kpa: Number(kpaInput.value)});
      kpaDirty = false;
      statusEl.textContent = kpaInput.value + " kPa queued";
      refresh();
    } catch (error) {
      statusEl.textContent = error.message;
    }
  });
  kpaInput.addEventListener("input", () => {
    kpaDirty = true;
  });

  document.getElementById("planRun").addEventListener("click", async () => {
    try {
      await post("/api/gd20/command", {run: true, service: true});
      refresh();
    } catch (error) {
      statusEl.textContent = error.message;
    }
  });
  document.getElementById("planStop").addEventListener("click", async () => {
    try {
      await post("/api/gd20/command", {run: false});
      refresh();
    } catch (error) {
      statusEl.textContent = error.message;
    }
  });

  refresh();
  window.setInterval(refresh, REFRESH_MS);
})();
