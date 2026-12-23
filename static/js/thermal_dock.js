// Pripnutý Thermal dock (len service mode, nie na Main).
// Len na čítanie: nič nezapisuje, neovláda zariadenia a nemá vstupy.
// Dáta: /api/latest -> power (výpočet je v iot_core/thermal_power.py).
(function () {

  const STATE_KEY = "hmi_thermal_dock";
  const HIST_KEY = "hmi_thermal_hist";
  const POLL_MS = 5000;
  const WINDOW_MS = 10 * 60 * 1000;
  const GAP_MS = 15000;
  const MAX_SAMPLES = 150;
  const NS = "http://www.w3.org/2000/svg";
  const STATES = ["hidden", "strip", "expanded"];

  const dock = document.getElementById("thermalDock");
  const handle = document.getElementById("thermalHandle");

  if (!window.HMI_SERVICE || !dock || !handle) {
    return;
  }

  const el = (id) => document.getElementById(id);
  const toggle = el("thermalToggle");
  const hide = el("thermalHide");
  const detail = el("thermalDetail");
  const note = el("thermalNote");
  const drive = el("thermalDrive");

  const REASONS = {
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

  // Hodnoty série: index vo vzorke [čas, Q0, Qk, Qgen, EER].
  const SERIES = [
    {key: "Q0", idx: 1, color: "#36c5ed"},
    {key: "Qk", idx: 2, color: "#b69cff"},
    {key: "Qg", idx: 3, color: "#e8eef2"},
    {key: "Eer", idx: 4, color: "#7eebff"},
  ];

  let state = "hidden";
  let timer = 0;
  let busy = false;
  let history = [];
  const graphs = {};

  function readStore(key) {
    try {
      return window.sessionStorage.getItem(key);
    } catch (error) {
      return null;
    }
  }

  function writeStore(key, value) {
    try {
      window.sessionStorage.setItem(key, value);
    } catch (error) {
      // Bez úložiska dock funguje ďalej, len si nepamätá stav.
    }
  }

  function number(value) {
    if (value === null || value === undefined || value === "") {
      return null;
    }

    const n = Number(value);

    return Number.isFinite(n) ? n : null;
  }

  function fixed(value, digits) {
    const n = number(value);

    if (n === null) {
      return null;
    }

    const text = n.toFixed(digits);

    return n < 0 && Number(text) !== 0 ? "\u2212" + text.slice(1) : text;
  }

  function setText(id, text) {
    const node = el(id);

    if (node && node.textContent !== text) {
      node.textContent = text;
    }
  }

  // Hodnota v riadku pásu; pri "-" sa jednotka skryje (trieda na).
  function setKv(id, text) {
    const node = el(id);

    setText(id, text);

    if (node && node.parentElement) {
      node.parentElement.classList.toggle("na", text === "-");
    }
  }

  // Výška docku sa meria, takže stránka rezervuje presne toľko miesta, koľko dock zaberá.
  function syncPadding() {
    const shown = state !== "hidden";
    const height = shown ? dock.offsetHeight : 0;

    if (shown && height > 0) {
      document.body.style.setProperty("--thermal-dock-h", height + "px");
    } else {
      document.body.style.removeProperty("--thermal-dock-h");
    }
  }

  function reason(code) {
    return REASONS[code] || "no data";
  }

  function loadHistory() {
    try {
      const rows = JSON.parse(readStore(HIST_KEY) || "[]");

      return Array.isArray(rows) ? rows.filter((row) => Array.isArray(row) && row.length === 5) : [];
    } catch (error) {
      return [];
    }
  }

  function saveHistory() {
    writeStore(HIST_KEY, JSON.stringify(history));
  }

  function trimHistory(now) {
    history = history.filter((row) => now - row[0] <= WINDOW_MS).slice(-MAX_SAMPLES);
  }

  // ---- sparklines (lokálne SVG, bez knižníc) ----

  function buildGraph(key, color) {
    const host = el("tdG" + key);

    if (!host) {
      return;
    }

    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("viewBox", "0 0 200 40");
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("aria-hidden", "true");

    const area = document.createElementNS(NS, "path");
    area.setAttribute("fill", color);
    area.setAttribute("opacity", "0.12");

    const line = document.createElementNS(NS, "path");
    line.setAttribute("fill", "none");
    line.setAttribute("stroke", color);
    line.setAttribute("stroke-width", "2");
    line.setAttribute("stroke-linejoin", "round");

    svg.append(area, line);
    host.replaceChildren(svg);
    graphs[key] = {area: area, line: line};
  }

  function drawGraph(series, now) {
    const graph = graphs[series.key];

    if (!graph) {
      return;
    }

    const width = 200;
    const height = 40;
    const points = history
      .map((row) => ({t: row[0], v: number(row[series.idx])}))
      .filter((p) => now - p.t <= WINDOW_MS);
    const values = points.filter((p) => p.v !== null).map((p) => p.v);

    if (!values.length) {
      graph.line.setAttribute("d", "");
      graph.area.setAttribute("d", "");
      return;
    }

    const lo = Math.min(...values);
    const span = (Math.max(...values) - lo) || 1;
    const x = (t) => 2 + (width - 4) * (1 - (now - t) / WINDOW_MS);
    const y = (v) => height - 4 - (height - 8) * (v - lo + 0.2 * span) / (span * 1.4);

    let lineD = "";
    let areaD = "";
    let run = [];

    const flush = () => {
      if (run.length) {
        lineD += "M" + run.map((p) => x(p.t).toFixed(1) + "," + y(p.v).toFixed(1)).join(" L");
        areaD += "M" + x(run[0].t).toFixed(1) + "," + (height - 4)
          + " L" + run.map((p) => x(p.t).toFixed(1) + "," + y(p.v).toFixed(1)).join(" L")
          + " L" + x(run[run.length - 1].t).toFixed(1) + "," + (height - 4) + " Z";
      }
      run = [];
    };

    // Medzera (chýbajúca hodnota alebo dlhá pauza) čiaru preruší, nič sa nedopočítava.
    points.forEach((p) => {
      const last = run[run.length - 1];

      if (p.v === null || (last && p.t - last.t > GAP_MS)) {
        flush();
      }

      if (p.v !== null) {
        run.push(p);
      }
    });
    flush();

    graph.line.setAttribute("d", lineD);
    graph.area.setAttribute("d", areaD);
  }

  // ---- vykreslenie ----

  function sub(item, withFlow, manual) {
    const dt = fixed(item.dt_k, 1);
    const flow = fixed(item.flow_ls, 2);
    const parts = [];

    if (dt !== null) {
      parts.push("\u0394T " + dt + " K");
    }

    if (withFlow && flow !== null) {
      parts.push("F " + flow + " l/s" + (manual ? " manual" : ""));
    }

    return parts.join(" \u00b7 ");
  }

  function setTile(key, value, subText, off) {
    const tile = el("tdTile" + key);

    setText("tdV" + key, value === null ? "-" : value);
    setText("tdS" + key, subText);

    if (tile) {
      tile.classList.toggle("off", off);
    }
  }

  function renderDrive(gd20) {
    const running = gd20 ? number(gd20.running) : null;

    if (running === null) {
      drive.textContent = "GD20 ?";
      drive.className = "thermal-pill idle";
    } else if (running) {
      drive.textContent = "GD20 RUN";
      drive.className = "thermal-pill ok";
    } else {
      drive.textContent = "GD20 STOP";
      drive.className = "thermal-pill idle";
    }
  }

  function render(data) {
    const power = data && data.power ? data.power : null;
    const cooling = (power && power.cooling) || {};
    const condenser = (power && power.condenser) || {};
    const generator = (power && power.generator) || {};
    const eer = (power && power.eer) || {};
    const balance = (power && power.energy_balance) || {};

    const q0 = fixed(cooling.kw, 1);
    const qk = fixed(condenser.kw, 1);
    const qg = fixed(generator.kw, 1);
    const ee = fixed(eer.value, 2);
    const bal = fixed(balance.kw, 1);

    renderDrive(data ? data.gd20 : null);

    setKv("tdQ0", q0 === null ? "-" : q0);
    setKv("tdQk", qk === null ? "-" : qk);
    setKv("tdQg", qg === null ? "-" : qg);
    setKv("tdEer", ee === null ? "-" : ee);
    setKv("tdBal", bal === null ? "-" : bal);

    const fgen = power ? fixed(power.generator_flow_ls, 1) : null;
    note.textContent = "estimate \u00b7 Fgen = " + (fgen === null ? "-" : fgen + " l/s manual") + " \u00b7 last 10 min";

    setTile("Q0", q0, q0 === null ? reason(cooling.reason) : sub(cooling, true, false), q0 === null);
    setTile("Qk", qk, qk === null ? reason(condenser.reason) : sub(condenser, true, false), qk === null);
    setTile("Qg", qg, qg === null ? reason(generator.reason) : sub(generator, true, true), qg === null);
    setTile("Eer", ee, ee === null ? reason(eer.reason) : "Cooling / Generator", ee === null);

    const row = el("tdBalRow");
    const sum = number(cooling.kw) !== null && number(generator.kw) !== null
      ? number(cooling.kw) + number(generator.kw)
      : null;
    const pct = bal !== null && sum !== null && sum > 0 ? fixed(number(balance.kw) / sum * 100, 1) : null;

    if (bal === null) {
      setText("tdBalV", "- " + reason(balance.reason));
    } else {
      setText("tdBalV", bal + " kW" + (pct === null ? "" : " / " + pct + " %"));
    }

    if (row) {
      row.classList.toggle("off", bal === null);
    }

    if (state === "expanded") {
      const now = Date.now();
      SERIES.forEach((series) => drawGraph(series, now));
    }

    syncPadding();
  }

  function remember(data) {
    const now = Date.now();
    const power = data && data.power ? data.power : null;
    const pick = (item, name) => (item && number(item[name]) !== null ? number(item[name]) : null);

    if (power) {
      const last = history[history.length - 1];

      if (!last || now - last[0] >= 1000) {
        history.push([
          now,
          pick(power.cooling, "kw"),
          pick(power.condenser, "kw"),
          pick(power.generator, "kw"),
          pick(power.eer, "value"),
        ]);
      }
    }

    trimHistory(now);
    saveHistory();
  }

  // ---- načítanie ----

  async function poll() {
    timer = 0;

    if (state === "hidden" || document.hidden || busy) {
      return;
    }

    busy = true;

    try {
      const response = await fetch("/api/latest", {cache: "no-store"});

      if (!response.ok) {
        throw new Error("status");
      }

      const data = await response.json();

      remember(data);
      render(data);
    } catch (error) {
      render(null);
    } finally {
      busy = false;
    }

    schedule();
  }

  function schedule() {
    window.clearTimeout(timer);
    timer = 0;

    if (state !== "hidden" && !document.hidden) {
      timer = window.setTimeout(poll, POLL_MS);
    }
  }

  function start() {
    window.clearTimeout(timer);
    timer = 0;

    if (state !== "hidden" && !document.hidden && !busy) {
      poll();
    }
  }

  // ---- stav docku ----

  function apply(next, persist) {
    state = STATES.indexOf(next) >= 0 ? next : "hidden";

    const shown = state !== "hidden";
    const open = state === "expanded";

    dock.hidden = !shown;
    handle.hidden = shown;
    detail.hidden = !open;
    note.hidden = !open;
    toggle.textContent = open ? "\u25BC" : "\u25B2";
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
    toggle.setAttribute("aria-label", open ? "Collapse Thermal power" : "Expand Thermal power");
    handle.setAttribute("aria-expanded", shown ? "true" : "false");

    document.body.classList.toggle("thermal-strip", state === "strip");
    document.body.classList.toggle("thermal-expanded", open);

    if (persist) {
      writeStore(STATE_KEY, state);
    }

    if (open) {
      const now = Date.now();
      SERIES.forEach((series) => drawGraph(series, now));
    }

    syncPadding();

    if (shown) {
      start();
    } else {
      window.clearTimeout(timer);
      timer = 0;
    }
  }

  SERIES.forEach((series) => buildGraph(series.key, series.color));
  history = loadHistory();

  handle.addEventListener("click", () => apply("strip", true));
  hide.addEventListener("click", () => apply("hidden", true));
  toggle.addEventListener("click", () => apply(state === "expanded" ? "strip" : "expanded", true));

  // Esc skryje dock. Fáza capture: bočné menu (nav.js) má pri otvorení prednosť.
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || state === "hidden" || document.body.classList.contains("nav-open")) {
      return;
    }

    const tag = event.target && event.target.tagName;

    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") {
      return;
    }

    apply("hidden", true);
    handle.focus({preventScroll: true});
  }, true);

  if (typeof ResizeObserver === "function") {
    new ResizeObserver(syncPadding).observe(dock);
  }

  window.addEventListener("resize", syncPadding);

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      window.clearTimeout(timer);
      timer = 0;
    } else {
      start();
    }
  });

  // Po zatvorení servisu sa stav maže aj tu (okrem toho ho maže hlavička mimo servisu).
  el("serviceClose")?.addEventListener("click", () => {
    try {
      window.sessionStorage.removeItem(STATE_KEY);
      window.sessionStorage.removeItem(HIST_KEY);
    } catch (error) {
      // Nič.
    }
  });

  const saved = readStore(STATE_KEY);

  apply(STATES.indexOf(saved) >= 0 ? saved : "hidden", false);

})();
