let homeTickInFlight = false;
let homeCommandBusy = false;

function homeEscape(value) {

  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}


function homeFmt(value, unit) {

  if (value === null || value === undefined) {
    return null;
  }

  const number = Number(value);

  if (!Number.isFinite(number)) {
    return null;
  }

  return number.toFixed(1);
}


function homeLabelHidden(name) {

  if (name === undefined || name === null) {
    return true;
  }

  const text = String(name).trim().toLowerCase();

  return text === "" || text === "na";
}


function homeChannel(names, values, units, wanted, ids) {

  if (!Array.isArray(names)) {
    return null;
  }

  const keys = Array.isArray(ids) ? ids : names;
  const index = keys.findIndex((name) => String(name).trim() === wanted);

  if (index < 0) {
    return null;
  }

  return {
    name: names[index],
    value: Array.isArray(values) ? values[index] : null,
    unit: Array.isArray(units) ? units[index] : "",
  };
}


function homeParseTime(value) {

  if (!value) {
    return null;
  }

  const parsed = new Date(String(value).replace(" ", "T"));

  return Number.isNaN(parsed.getTime()) ? null : parsed;
}


function homeStale(dbTime, serverTime) {

  const sample = homeParseTime(dbTime);
  const server = homeParseTime(serverTime);

  if (!sample || !server) {
    return false;
  }

  return (server - sample) / 1000 > 10;
}


function homeSetDb(status) {

  const element = document.getElementById("dbStatus");

  if (!element) {
    return;
  }

  if (status === "OK") {
    element.textContent = "OK";
    element.className = "pill ok";
    return;
  }

  element.textContent = status || "ERR";
  element.className = "pill bad";
}


function homeShowChannel(labelId, valueId, channel, stale) {

  const label = document.getElementById(labelId);
  const reading = document.getElementById(valueId);

  const hidden = !channel || homeLabelHidden(channel.name);

  if (label) {
    label.textContent = hidden ? "-" : channel.name;
  }

  if (!reading) {
    return;
  }

  const text = hidden ? null : homeFmt(channel.value, channel.unit);
  const unit = channel && text !== null && channel.unit ? " " + channel.unit : "";
  reading.textContent = text === null ? "-" : text + unit;
  reading.classList.toggle("stale", Boolean(stale) && text !== null);
}


const POWER_REASONS = {
  "no data": "no data",
  "stale": "stale data",
  "unpaired": "samples not aligned",
  "no flow": "no flow",
  "dT <= 0": "dT <= 0",
  "drive stopped": "drive stopped",
  "drive unknown": "drive unknown",
  "no F_gen": "F_gen not set",
  "power too low": "generator power too low",
};


function homePowerReason(reason) {

  return POWER_REASONS[reason] || "no data";
}


function homeFixed(value, digits) {

  const number = Number(value);

  return value === null || value === undefined || !Number.isFinite(number)
    ? null
    : number.toFixed(digits);
}


function homePowerSub(item, withFlow, manual) {

  const dt = homeFixed(item.dt_k, 1);
  const flow = homeFixed(item.flow_ls, 2);
  const parts = [];

  if (dt !== null) {
    parts.push("\u0394T " + dt + " K");
  }

  if (withFlow && flow !== null) {
    parts.push("F " + flow + " l/s" + (manual ? " (manual)" : ""));
  }

  return parts.join(" \u00b7 ");
}


function homeShowPower(prefix, value, unit, sub, reason) {

  const tile = document.getElementById("power" + prefix);
  const reading = document.getElementById("power" + prefix + "Value");
  const note = document.getElementById("power" + prefix + "Sub");

  if (!tile || !reading || !note) {
    return;
  }

  const shown = value !== null;
  tile.classList.toggle("off", !shown);
  reading.textContent = "";

  if (shown) {
    reading.append(value);
    const unitNode = document.createElement("span");
    unitNode.className = "power-unit";
    unitNode.textContent = unit.trim();
    if (unit) {
      reading.append(unitNode);
    }
    note.textContent = sub;
  } else {
    reading.textContent = "-";
    note.textContent = homePowerReason(reason);
  }
}


function homeShowBalance(balance) {

  const info = document.getElementById("powerBalanceInfo");

  if (!info) {
    return;
  }

  const kw = balance ? homeFixed(balance.kw, 1) : null;

  info.textContent = "energy_balance = " + (kw === null ? "-" : kw + " kW");
  info.title = kw === null
    ? "energy_balance: " + homePowerReason(balance ? balance.reason : "no data")
    : "energy_balance = Qk - Q0 - Qgen";
}


function homeRenderPower(power) {

  // Panel sa renderuje len v service mode.
  if (!document.getElementById("homePower")) {
    return;
  }

  const note = document.getElementById("powerNote");

  if (!power) {
    homeShowPower("Cooling", null, "", "", "no data");
    homeShowPower("Condenser", null, "", "", "no data");
    homeShowPower("Generator", null, "", "", "no data");
    homeShowPower("Eer", null, "", "", "no data");
    if (note) {
      note.textContent = "estimate";
    }
    homeShowBalance(null);
    return;
  }

  const fgen = homeFixed(power.generator_flow_ls, 1);

  if (note) {
    note.textContent = "estimate \u00b7 Fgen = " + (fgen === null ? "-" : fgen + " l/s manual");
  }

  homeShowBalance(power.energy_balance || {});

  const cooling = power.cooling || {};
  const condenser = power.condenser || {};
  const generator = power.generator || {};
  const eer = power.eer || {};

  homeShowPower("Cooling", homeFixed(cooling.kw, 1), " kW", homePowerSub(cooling, true, false), cooling.reason);
  homeShowPower("Condenser", homeFixed(condenser.kw, 1), " kW", homePowerSub(condenser, true, false), condenser.reason);
  homeShowPower("Generator", homeFixed(generator.kw, 1), " kW", homePowerSub(generator, true, true), generator.reason);
  homeShowPower("Eer", homeFixed(eer.value, 2), "", "Cooling / Generator", eer.reason);
}


function homeServiceRun() {

  return window.HMI_SERVICE === 1;
}


function homeSetDriveButton(running, recovering) {

  const button = document.getElementById("homeDrive");

  if (!button) {
    return;
  }

  // Neznámy beh (null) aj čakajúci autoštart: bezpečnejší smer je STOP.
  const stopMode = running !== false || recovering === true;
  const serviceRun = homeServiceRun() && !stopMode;
  button.textContent = stopMode ? "STOP" : (serviceRun ? "RUN in service mode" : "RUN");
  button.classList.toggle("btn-run", !stopMode);
  button.classList.toggle("btn-stop", stopMode);

  if (!homeCommandBusy) {
    const temperatures = window.homeReady !== true;
    button.disabled = !stopMode && (
      Boolean(window.homeExternalStop) || (!serviceRun && temperatures)
    );
  }
}


function homeRenderReady(ready) {

  const status = document.getElementById("homeStatus");

  if (!status) {
    return;
  }

  const pill = document.createElement("span");
  pill.className = ready === true ? "pill ok" : "pill bad";
  pill.textContent = ready === true ? "READY" : "NOT READY";
  status.insertBefore(pill, status.firstChild);
}


function homeRenderGd20(gd20) {

  const status = document.getElementById("homeStatus");
  const note = document.getElementById("homeCmd");

  if (!gd20) {
    window.homeExternalStop = false;
    window.homeRunning = null;
    window.homeRecovering = false;

    if (status) {
      status.innerHTML = '<span class="pill bad">OFFLINE</span><span class="pill idle">UNKNOWN</span>';
    }

    homeSetDriveButton(null, false);
    return;
  }

  const externalStop = gd20.external_stop === 1;
  window.homeExternalStop = externalStop;
  // API: 1/0 = živá vzorka, null = offline alebo stará → neznámy beh.
  window.homeRunning = gd20.running === 1 ? true : (gd20.running === 0 ? false : null);
  window.homeRecovering = gd20.recovering === 1;

  const online = gd20.online === 1
    ? '<span class="pill ok">ONLINE</span>'
    : '<span class="pill bad">OFFLINE</span>';
  const run = gd20.running === 1
    ? '<span class="pill ok">RUN</span>'
    : (gd20.running === 0
      ? '<span class="pill idle">STOP</span>'
      : '<span class="pill idle">UNKNOWN</span>');
  const fault = gd20.running === null
    ? '<span class="pill idle">UNKNOWN</span>'
    : ((gd20.fault_code === null || gd20.fault_code === 0)
      ? '<span class="pill ok">NO FAULT</span>'
      : `<span class="pill bad">FAULT ${homeEscape(gd20.fault_code)}</span>`);
  const external = externalStop ? '<span class="pill bad">EXT STOP</span>' : "";
  const recovering = window.homeRecovering
    ? '<span class="pill idle">AUTO START</span>'
    : "";
  const hours = Number(gd20.run_hours);
  const hoursLabel = Number.isFinite(hours) ? hours.toFixed(1) : "-";
  const runHours = `<span class="pill idle">RUN HOURS ${homeEscape(hoursLabel)}</span>`;

  if (status) {
    status.innerHTML = online + run + runHours + fault + external + recovering;
  }

  homeSetDriveButton(window.homeRunning, window.homeRecovering);

  const temperatures = window.homeReady !== true;
  const serviceRun = homeServiceRun();

  if (note && externalStop) {
    note.textContent = serviceRun
      ? "External switch is open. Close it, then press RUN in service mode."
      : "External switch is open. Close it, then press RUN.";
    note.dataset.kind = "ext";
  } else if (note && window.homeRecovering && window.homeRunning !== true) {
    if (note.dataset.kind !== "command" && note.dataset.kind !== "error") {
      note.textContent = "Automatic start is waiting. Press STOP to cancel.";
      note.dataset.kind = "recover";
    }
  } else if (note && window.homeRunning === null) {
    if (note.dataset.kind !== "command" && note.dataset.kind !== "error") {
      note.textContent = "Drive state is unknown. Press STOP if the pump should not run.";
      note.dataset.kind = "unknown";
    }
  } else if (note && serviceRun && window.homeRunning === false) {
    if (note.dataset.kind !== "command" && note.dataset.kind !== "error") {
      note.textContent = "Service run ignores automatic stops. Use STOP to end it.";
      note.dataset.kind = "service";
    }
  } else if (note && temperatures && window.homeRunning === false) {
    if (note.dataset.kind !== "alarm" && note.dataset.kind !== "command") {
      note.textContent = "Temperatures do not allow start yet.";
      note.dataset.kind = "ready";
    }
  } else if (note && (note.dataset.kind === "ext" || note.dataset.kind === "ready" || note.dataset.kind === "service" || note.dataset.kind === "recover" || note.dataset.kind === "unknown")) {
    note.textContent = "";
    note.dataset.kind = "";
  }
}


function homeSetHost(host) {

  const element = document.getElementById("hostStat");

  if (!element) {
    return;
  }

  const temp = host && Number.isFinite(Number(host.cpu_temp_c)) && host.cpu_temp_c !== null
    ? Number(host.cpu_temp_c)
    : null;
  const load = host && Number.isFinite(Number(host.cpu_load_pct)) && host.cpu_load_pct !== null
    ? Number(host.cpu_load_pct)
    : null;

  element.textContent = "CPU "
    + (temp === null ? "-" : temp.toFixed(1)) + " °C\u2003USE "
    + (load === null ? "-" : load.toFixed(0)) + " %";
  element.classList.toggle("hot", (temp !== null && temp >= 80) || (load !== null && load >= 90));
  element.classList.toggle("warn", !element.classList.contains("hot")
    && ((temp !== null && temp >= 70) || (load !== null && load >= 75)));
}


async function homeTick() {

  if (homeTickInFlight) {
    return;
  }

  homeTickInFlight = true;

  try {
    const response = await fetch("/api/latest", {cache: "no-store"});

    if (!response.ok) {
      throw new Error("HTTP " + response.status);
    }

    const data = await response.json();
    window.homeReady = data.ready === true;
    const lastUpdate = document.getElementById("lastUpdate");
    const refresh = document.getElementById("refreshMs");
    const sample = document.getElementById("tLastDb");
    const stale = homeStale(data.t_last_db, data.server_time);

    if (lastUpdate) {
      lastUpdate.textContent = data.server_time || "-";
    }

    if (refresh) {
      refresh.textContent = data.refresh_ms || "-";
    }

    if (sample) {
      sample.textContent = data.t_last_db || "-";
      sample.classList.toggle("bad", stale);
    }

    homeSetDb(data.db_status);
    homeSetHost(data.host);
    homeShowChannel(
      "evapInLabel",
      "evapInValue",
      homeChannel(data.t_names, data.t, data.t_units, "t_evap_in", data.t_ids),
      stale
    );
    homeShowChannel(
      "evapOutLabel",
      "evapOutValue",
      homeChannel(data.t_names, data.t, data.t_units, "t_evap_out", data.t_ids),
      stale
    );
    homeRenderGd20(data.gd20);
    homeRenderPower(data.power);
    homeRenderReady(data.ready);
  } catch (error) {
    homeSetDb("ERR");
    homeSetHost(null);
    homeRenderPower(null);
  } finally {
    homeTickInFlight = false;
  }
}


async function homeCommand(run) {

  const driveButton = document.getElementById("homeDrive");
  const note = document.getElementById("homeCmd");
  homeCommandBusy = true;

  if (driveButton) {
    driveButton.disabled = true;
  }

  try {
    const response = await fetch("/api/gd20/command", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({run: run, service: run === true && homeServiceRun()}),
      cache: "no-store",
    });

    if (response.status === 409) {
      let detail = "";

      try {
        const payload = await response.json();
        detail = payload && payload.detail ? String(payload.detail) : "";
      } catch (error) {
        detail = "";
      }

      if (note) {
        if (detail === "alarm inhibits run") {
          note.textContent = "RUN is blocked by an alarm.";
          note.dataset.kind = "alarm";
        } else if (detail === "temperatures are not ready") {
          note.textContent = "Temperatures do not allow start yet.";
          note.dataset.kind = "ready";
        } else {
          note.textContent = homeServiceRun()
            ? "External switch is open. Close it, then press RUN in service mode."
            : "External switch is open. Close it, then press RUN.";
          note.dataset.kind = "ext";
        }
      }

      return;
    }

    if (!response.ok) {
      throw new Error("HTTP " + response.status);
    }

    if (note) {
      note.textContent = run ? "RUN queued" : "STOP queued";
      note.dataset.kind = "command";
    }
  } catch (error) {
    if (note) {
      note.textContent = "Command error";
      note.dataset.kind = "error";
    }
  } finally {
    homeCommandBusy = false;
    homeSetDriveButton(window.homeRunning, window.homeRecovering === true);
  }
}


function homeBindService() {

  const openButton = document.getElementById("serviceOpen");
  const form = document.getElementById("serviceForm");
  const input = document.getElementById("servicePassword");
  const error = document.getElementById("serviceError");
  const cancel = document.getElementById("serviceCancel");

  if (!openButton || !form) {
    return;
  }

  openButton.addEventListener("click", () => {
    if (error) {
      error.textContent = "";
    }

    if (input) {
      input.value = "";
    }

    form.hidden = false;
    input?.focus();
  });

  cancel?.addEventListener("click", () => {
    form.hidden = true;

    if (error) {
      error.textContent = "";
    }
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();

    const submit = document.getElementById("serviceSubmit");

    if (submit) {
      submit.disabled = true;
    }

    try {
      const response = await fetch("/api/hmi/service", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({password: input ? input.value : ""}),
        cache: "no-store",
      });

      if (response.ok) {
        location.reload();
        return;
      }

      if (error) {
        error.textContent = response.status === 401
          ? "Wrong password"
          : "Service is unavailable";
      }
    } catch (requestError) {
      if (error) {
        error.textContent = "Service is unavailable";
      }
    } finally {
      if (submit) {
        submit.disabled = false;
      }
    }
  });
}


document.getElementById("homeDrive")?.addEventListener("click", () => {
  const stopMode = window.homeRunning !== false || window.homeRecovering === true;
  homeCommand(!stopMode);
});
homeBindService();
homeTick();
setInterval(homeTick, typeof REFRESH_MS === "number" ? REFRESH_MS : 2000);
