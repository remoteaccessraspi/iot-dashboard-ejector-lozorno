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
  const driveControls = document.getElementById("driveControls");
  const valveBox = document.getElementById("valveBox");
  const valveInput = document.getElementById("valveInput");

  if (refreshEl) refreshEl.textContent = String(REFRESH_MS);

  let state = null;
  let freqDirty = false;
  let kpaDirty = false;
  let valveDirty = false;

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
    if (plan && document.activeElement !== selectEl) {
      selectEl.value = plan.id;
    }
    selectEl.disabled = false;
    confirmBtn.hidden = false;
    endBtn.hidden = !plan;
    controls.hidden = !plan;

    const valvePlan = !!(plan && (plan.kind === "valve" || plan.id === "valve_test"));
    const automatic = plan && state.mode === "automatic";
    if (driveControls) driveControls.hidden = !plan;
    const runBtn = document.getElementById("planRun");
    if (runBtn) runBtn.disabled = !state.set_ready;
    if (valveBox) valveBox.hidden = !valvePlan;
    manualBtn.hidden = true;
    autoBtn.hidden = true;
    manualBox.hidden = !plan || valvePlan;
    autoBox.hidden = true;

    if (!valvePlan && plan) {
      freqInput.min = String(plan.frequency_min_hz);
      freqInput.max = String(plan.frequency_max_hz);
      freqInput.step = String(plan.frequency_step_hz);
      const freqLabel = document.getElementById("freqLabel");
      if (freqLabel) {
        freqLabel.replaceChildren();
        const mark = document.createElement("span");
        mark.className = "plan-mark";
        mark.textContent = "FRQ";
        freqLabel.append(mark, document.createTextNode(" " + plan.frequency_min_hz + "–" + plan.frequency_max_hz + " Hz"));
      }
      if (!freqDirty) freqInput.value = state.frequency_hz !== "" ? state.frequency_hz : "0";
      const shown = Number(freqInput.value);
      document.getElementById("freqDown").disabled = Number.isFinite(shown) && shown <= plan.frequency_min_hz;
      document.getElementById("freqUp").disabled = Number.isFinite(shown) && shown >= plan.frequency_max_hz;
    }
    if (valvePlan) {
      const shown = Number(valveInput.value);
      document.getElementById("valveDown").disabled = Number.isFinite(shown) && shown <= 0;
      document.getElementById("valveUp").disabled = Number.isFinite(shown) && shown >= 100;
      const stored = state.valve_set_pct !== "" && state.valve_set_pct != null
        ? state.valve_set_pct
        : state.valve_target_pct;
      if (!valveDirty && stored !== null && stored !== undefined && stored !== "") {
        valveInput.value = String(stored);
      }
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

    const readings = document.getElementById("planReadings");
    if (readings) readings.hidden = !plan;
    const phase = String(state.valve_phase || "").toUpperCase();
    const activity = !phase || phase === "IDLE" ? "Idle" : (phase === "ALARM" ? "Alarm" : "Active");
    const actual = state.valve_actual_pct == null ? "-" : num(state.valve_actual_pct, 1) + " %";
    const setSource = state.valve_set_pct !== "" && state.valve_set_pct != null
      ? state.valve_set_pct
      : state.valve_target_pct;
    const set = setSource == null || setSource === "" ? "-" : num(setSource, 1) + " %";
    const top = [
      row("FRQ Drive", state.drive_running ? "RUN" : "STOP"),
      row("External stop", state.external_stop ? "ON" : "off"),
      row("Frequency", num(state.frequency_actual_hz, 2) + " Hz"),
      row("Set frequency", num(state.frequency_set_hz, 2) + " Hz"),
      row("Frequency source", sourceLabel),
      row(pressureName, pressureText),
    ];
    const bottom = [
      row("Valve Actual Position", actual),
      row("Set position", set),
      row("State", activity),
    ];
    const posTable = document.getElementById("planPosTable");
    const posWrap = document.getElementById("planPos");
    if (posTable) {
      tableEl.replaceChildren(...top);
      posTable.replaceChildren(...bottom);
    } else {
      tableEl.replaceChildren(...top, ...bottom);
    }
    if (posWrap) posWrap.hidden = !plan;
    const ringText = document.getElementById("planRingText");
    const ringArc = document.getElementById("planRingArc");
    const shownPct = Number(state.valve_actual_pct);
    if (ringText) ringText.textContent = Number.isFinite(shownPct) ? Math.round(shownPct) + "%" : "-";
    if (ringArc) {
      const turn = 2 * Math.PI * 28;
      const part = Number.isFinite(shownPct) ? Math.max(0, Math.min(100, shownPct)) / 100 * turn : 0;
      ringArc.setAttribute("stroke-dasharray", part.toFixed(1) + " " + turn.toFixed(1));
    }
    const bits = [];
    if (state.valve_position_valid === 0) bits.push("Homing required before a position move");
    if (plan && plan.alarms === false) bits.push("Alarms off");
    if (plan) {
      bits.push("Switching plans does not move the valve");
      bits.push("End test or leaving this card restores the state from when the card was opened");
    }
    noteEl.textContent = bits.join(". ");
    statusEl.textContent = "";
  }

  // Sensor columns: the service sees every live reading while a test runs.
  const sensorEls = {
    temps: document.getElementById("planTemps"),
    pressures: document.getElementById("planPressures"),
    flows: document.getElementById("planFlows"),
  };

  function unitText(unit) {
    return String(unit || "").replace(/\s*\(.*\)\s*$/, "").trim();
  }

  function sensorRow(label, value, unit, digits) {
    const text = Number.isFinite(Number(value)) && value !== null ? Number(value).toFixed(digits === undefined ? 1 : digits) : "-";
    const wrap = document.createElement("div");
    const a = document.createElement("span");
    const b = document.createElement("b");
    wrap.className = "plan-sensor";
    a.textContent = label;
    b.textContent = unit ? text + " " + unit : text;
    wrap.append(a, b);
    return wrap;
  }

  function usable(name) {
    const n = String(name === undefined || name === null ? "" : name).trim().toLowerCase();
    return n !== "" && n !== "na";
  }

  function fillSensors(root, rows) {
    if (!root) return;
    root.replaceChildren(...(rows.length ? rows : [sensorRow("No sensors", null, "")]));
  }

  function renderSensors(data) {
    const temps = [];
    const pressures = [];
    const flows = [];

    (data.t || []).forEach((value, i) => {
      const label = data.t_names && data.t_names[i];
      if (usable(label)) temps.push(sensorRow(label, value, unitText(data.t_units && data.t_units[i])));
    });

    (data.p || []).forEach((value, i) => {
      const label = data.p_names && data.p_names[i];
      if (!usable(label)) return;
      const unit = unitText(data.p_units && data.p_units[i]);
      const pressure = unit.toLowerCase() === "kpa";
      const row = sensorRow(label, value, unit, pressure ? 1 : 2);
      (pressure ? pressures : flows).push(row);
    });

    const gd20 = data.gd20;
    if (gd20 && usable(gd20.ai2_alias)) {
      pressures.push(sensorRow(gd20.ai2_alias, gd20.ai2_kpa, "kPa"));
    }

    fillSensors(sensorEls.temps, temps);
    fillSensors(sensorEls.pressures, pressures);
    fillSensors(sensorEls.flows, flows);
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
      const connection = document.getElementById("connState");
      try {
        const latest = await fetch("/api/latest", {cache: "no-store"});
        if (!latest.ok) throw new Error("latest");
        const data = await latest.json();
        renderSensors(data);
        if (connection) {
          const up = data.ssh_connected === true;
          connection.textContent = up ? "Connected" : "No connection";
          connection.classList.toggle("ok", up);
        }
      } catch (error) {
        if (connection) {
          connection.textContent = "No connection";
          connection.classList.remove("ok");
        }
      }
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

  selectEl.addEventListener("change", () => {
    if (!state || !state.active || selectEl.value === state.active.id) return;
    post("/api/test-plans/confirm", {id: selectEl.value}).then(refresh).catch((error) => {
      noteEl.textContent = error.message;
    });
  });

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

  function sendValve(percent) {
    post("/api/test-plans/valve", {position_pct: percent}).then(() => {
      statusEl.textContent = percent + " % set";
      refresh();
    }).catch((error) => {
      statusEl.textContent = error.message;
    });
  }

  function stepValve(direction) {
    if (!activePlan() || activePlan().kind !== "valve") return;
    const current = valveInput.value === "" ? Number(state.valve_target_pct) : Number(valveInput.value);
    const base = Number.isFinite(current) ? current : 0;
    let next = Math.round(base + direction);
    if (next < 0) next = 0;
    if (next > 100) next = 100;
    if (next === base) return;
    valveInput.value = String(next);
    valveDirty = false;
    sendValve(next);
  }

  document.getElementById("valveDown").addEventListener("click", () => stepValve(-1));
  document.getElementById("valveUp").addEventListener("click", () => stepValve(1));
  document.getElementById("valveSet").addEventListener("click", () => {
    const percent = Math.round(Number(valveInput.value));
    if (!Number.isFinite(percent) || percent < 0 || percent > 100) {
      statusEl.textContent = "Position is 0–100 %";
      return;
    }
    valveDirty = false;
    valveInput.value = String(percent);
    sendValve(percent);
  });
  valveInput.addEventListener("input", () => {
    valveDirty = true;
  });

  function valvePlanOpen() {
    const plan = activePlan();
    return !!(plan && (plan.kind === "valve" || plan.id === "valve_test"));
  }

  document.getElementById("planRun").addEventListener("click", async () => {
    try {
      if (valvePlanOpen()) await post("/api/test-plans/valve/run", {});
      else await post("/api/gd20/command", {run: true, service: true, test_plan: true});
      refresh();
    } catch (error) {
      statusEl.textContent = error.message;
    }
  });
  document.getElementById("planStop").addEventListener("click", async () => {
    try {
      if (valvePlanOpen()) await post("/api/test-plans/valve/stop", {});
      else await post("/api/gd20/command", {run: false});
      refresh();
    } catch (error) {
      statusEl.textContent = error.message;
    }
  });

  refresh();
  window.setInterval(refresh, REFRESH_MS);
})();
