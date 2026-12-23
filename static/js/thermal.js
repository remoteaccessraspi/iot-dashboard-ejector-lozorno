// Karta Thermal Performance (len service mode).
// Len na čítanie: nič nezapisuje, neovláda zariadenia a nemá vstupy okrem výberu okna.
// Živé hodnoty: /api/latest -> power. História: /api/thermal/history.
// Výpočet je len v iot_core/thermal_power.py, tu sa nič nepočíta z nameraných hodnôt.
(function () {

  const WIN_KEY = "hmi_thermal_win";
  const WINDOWS = [10, 30, 60, 720, 1440];
  // Krátke okná sa obnovujú každých 30 s, 12 h a 24 h len raz za minútu (väčší dotaz).
  const HISTORY_MS = 30000;
  const HISTORY_LONG_MS = 60000;
  const NS = "http://www.w3.org/2000/svg";
  const GREY = "#6f8796";

  const el = (id) => document.getElementById(id);
  const refreshEl = el("refreshMs");
  const lastEl = el("lastUpdate");
  const dbEl = el("dbStatus");
  const driveEl = el("tpDrive");
  const noteEl = el("tpNote");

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

  // Hodnota z power (cooling.kw ...) a kľúč v histórii.
  const TILES = [
    {key: "Q0", hist: "cooling", color: "#2fa8ff", caption: "Calculated value"},
    {key: "Qk", hist: "condenser", color: "#ff5a52", caption: "Calculated value"},
    {key: "Qg", hist: "generator", color: "#ffa21f", caption: "Estimated \u00b7 Manual flow"},
    {key: "Eer", hist: "eer", color: "#2fd39a", caption: "Calculated value"},
  ];

  let windowMin = 10;
  let history = null;
  let live = null;
  let liveBusy = false;
  let histBusy = false;
  let liveTimer = 0;
  let histTimer = 0;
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
      // Bez úložiska karta funguje ďalej, len si nepamätá okno.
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

  function reason(code) {
    return REASONS[code] || "no data";
  }

  // ---- sparklines (lokálne SVG, bez knižníc) ----

  function buildGraph(tile) {
    const host = el("tpG" + tile.key);

    if (!host) {
      return;
    }

    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("viewBox", "0 0 300 70");
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("aria-hidden", "true");

    const area = document.createElementNS(NS, "path");
    const line = document.createElementNS(NS, "path");

    line.setAttribute("fill", "none");
    line.setAttribute("stroke-width", "2.4");
    line.setAttribute("stroke-linejoin", "round");
    line.setAttribute("stroke-linecap", "round");
    line.setAttribute("vector-effect", "non-scaling-stroke");
    area.setAttribute("fill-opacity", "0.16");

    svg.append(area, line);
    host.replaceChildren(svg);
    graphs[tile.key] = {area: area, line: line};
  }

  function paint(tile, off) {
    const graph = graphs[tile.key];
    const color = off ? GREY : tile.color;

    if (graph) {
      graph.line.setAttribute("stroke", color);
      graph.area.setAttribute("fill", color);
    }
  }

  function drawGraph(tile) {
    const graph = graphs[tile.key];

    if (!graph) {
      return;
    }

    const width = 300;
    const height = 70;
    const times = history && Array.isArray(history.t) ? history.t : [];
    const values = history && Array.isArray(history[tile.hist]) ? history[tile.hist] : [];
    const windowS = windowMin * 60;
    const end = number(history && history.now) !== null ? Number(history.now) : (times[times.length - 1] || 0);
    const begin = end - windowS;
    const gap = number(history && history.gap_s) || 15;
    const points = [];

    for (let i = 0; i < times.length; i += 1) {
      const t = number(times[i]);

      if (t !== null && t >= begin) {
        points.push({t: t, v: number(values[i])});
      }
    }

    const valid = points.filter((p) => p.v !== null).map((p) => p.v);

    if (!valid.length) {
      graph.line.setAttribute("d", "");
      graph.area.setAttribute("d", "");
      return;
    }

    const lo = Math.min(...valid);
    const hi = Math.max(...valid);
    const span = (hi - lo) || (Math.abs(hi) * 0.1) || 1;
    const x = (t) => (width * (t - begin) / windowS);
    const y = (v) => height - 6 - (height - 14) * (v - lo + 0.1 * span) / (span * 1.2);

    let lineD = "";
    let areaD = "";
    let run = [];

    const flush = () => {
      if (run.length === 1) {
        // Osamotená hodnota sa ukáže ako bodka (nulovej dĺžky čiara by nebola vidieť).
        const px = x(run[0].t);
        const py = y(run[0].v).toFixed(1);

        lineD += "M" + px.toFixed(1) + "," + py + " L" + (px + 0.1).toFixed(1) + "," + py;
      } else if (run.length > 1) {
        const pts = run.map((p) => x(p.t).toFixed(1) + "," + y(p.v).toFixed(1));

        lineD += "M" + pts.join(" L");
        areaD += "M" + pts.join(" L")
          + " L" + x(run[run.length - 1].t).toFixed(1) + "," + height
          + " L" + x(run[0].t).toFixed(1) + "," + height + " Z";
      }

      run = [];
    };

    // Chýbajúca hodnota alebo dlhá pauza čiaru preruší. Nič sa nedopočítava.
    points.forEach((p) => {
      const last = run[run.length - 1];

      if (p.v === null || (last && p.t - last.t > gap)) {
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

  // Začiatok okna pod grafmi (koniec je "now"); pri 12 h a 24 h s dátumom.
  function renderAxis() {
    const end = number(history && history.now);

    if (end === null) {
      document.querySelectorAll(".tp-tile .tx span:first-child").forEach((node) => {
        node.textContent = "";
      });
      return;
    }

    const start = new Date((end - windowMin * 60) * 1000);
    const two = (n) => String(n).padStart(2, "0");
    const clock = two(start.getHours()) + ":" + two(start.getMinutes());
    const text = windowMin > 60 ? start.getDate() + "." + (start.getMonth() + 1) + ". " + clock : clock;

    document.querySelectorAll(".tp-tile .tx span:first-child").forEach((node) => {
      node.textContent = text;
    });
  }

  function hasHistory(tile) {
    const values = history && Array.isArray(history[tile.hist]) ? history[tile.hist] : [];

    return values.some((v) => number(v) !== null);
  }

  // ---- vykreslenie živých hodnôt ----

  function sub(item) {
    const dt = fixed(item.dt_k, 1);
    const flow = fixed(item.flow_ls, 2);
    const parts = [];

    if (dt !== null) {
      parts.push("\u0394T " + dt + " K");
    }

    if (flow !== null) {
      parts.push("F " + flow + " l/s");
    }

    return parts.join(" \u00b7 ");
  }

  function setTile(tile, text, caption, side, off) {
    const box = el("tpTile" + tile.key);

    setText("tpV" + tile.key, text === null ? "-" : text);
    setText("tpC" + tile.key, caption);
    setText("tpS" + tile.key, side);

    if (box) {
      box.classList.toggle("off", off);
    }

    paint(tile, off);
  }

  function renderDrive(gd20) {
    const running = gd20 ? number(gd20.running) : null;

    if (running === null) {
      driveEl.textContent = "GD20 ?";
      driveEl.className = "tp-pill idle";
    } else if (running) {
      driveEl.textContent = "GD20 RUN";
      driveEl.className = "tp-pill ok";
    } else {
      driveEl.textContent = "GD20 STOP";
      driveEl.className = "tp-pill idle";
    }
  }

  function renderLive(data) {
    const power = data && data.power ? data.power : null;
    const cooling = (power && power.cooling) || {};
    const condenser = (power && power.condenser) || {};
    const generator = (power && power.generator) || {};
    const eer = (power && power.eer) || {};
    const balance = (power && power.energy_balance) || {};

    renderDrive(data ? data.gd20 : null);

    const fgen = power ? fixed(power.generator_flow_ls, 1) : null;

    noteEl.textContent = "estimate \u00b7 Fgen = " + (fgen === null ? "-" : fgen + " l/s manual");

    const items = {
      Q0: {value: fixed(cooling.kw, 1), item: cooling, side: sub(cooling)},
      Qk: {value: fixed(condenser.kw, 1), item: condenser, side: sub(condenser)},
      Qg: {value: fixed(generator.kw, 1), item: generator, side: sub(generator)},
      Eer: {value: fixed(eer.value, 3), item: eer, side: "Cooling / Generator"},
    };

    TILES.forEach((tile) => {
      const entry = items[tile.key];
      const off = entry.value === null;

      if (off) {
        // Dôvod + informácia, že graf ukazuje poslednú platnú históriu (šedo).
        setTile(tile, null, reason(entry.item.reason), hasHistory(tile) ? "last valid values greyed" : "", true);
      } else {
        setTile(tile, entry.value, tile.caption, entry.side, false);
      }
    });

    const bal = fixed(balance.kw, 1);
    const pct = fixed(balance.pct, 1);
    const row = el("tpBalRow");

    if (bal === null) {
      setText("tpBal", "-");
      setText("tpBalWhy", reason(balance.reason));
    } else {
      setText("tpBal", bal + " kW" + (pct === null ? "" : " / " + pct + " %"));
      setText("tpBalWhy", "");
    }

    if (row) {
      row.classList.toggle("off", bal === null);
    }
  }

  function renderHistory() {
    TILES.forEach((tile) => drawGraph(tile));
    renderAxis();
  }

  // ---- načítanie ----

  async function pollLive() {
    liveTimer = 0;

    if (document.hidden || liveBusy) {
      return;
    }

    liveBusy = true;

    try {
      const response = await fetch("/api/latest", {cache: "no-store"});

      if (!response.ok) {
        throw new Error("status");
      }

      live = await response.json();
      dbEl.textContent = live.db_status === "OK" ? "OK" : "ERROR";
      dbEl.className = live.db_status === "OK" ? "pill ok" : "pill bad";
      lastEl.textContent = live.server_time || "-";
      renderLive(live);
    } catch (error) {
      dbEl.textContent = "ERROR";
      dbEl.className = "pill bad";
      renderLive(null);
    } finally {
      liveBusy = false;
    }

    scheduleLive();
  }

  function scheduleLive() {
    window.clearTimeout(liveTimer);
    liveTimer = 0;

    if (!document.hidden) {
      liveTimer = window.setTimeout(pollLive, REFRESH_MS);
    }
  }

  async function pollHistory() {
    histTimer = 0;

    if (document.hidden || histBusy) {
      return;
    }

    histBusy = true;

    const asked = windowMin;

    try {
      const response = await fetch("/api/thermal/history?minutes=" + asked, {cache: "no-store"});

      if (response.status === 401) {
        window.location.href = "/";
        return;
      }

      if (!response.ok) {
        throw new Error("status");
      }

      const payload = await response.json();

      // Odpoveď pre iné okno (používateľ medzitým prepol) sa zahodí.
      if (asked === windowMin) {
        history = payload;
        renderHistory();
        // Dôvod "last valid greyed" závisí od histórie.
        if (live) {
          renderLive(live);
        }
      }
    } catch (error) {
      // Graf ostáva s poslednými hodnotami do ďalšieho pokusu.
    } finally {
      histBusy = false;
    }

    scheduleHistory();
  }

  function scheduleHistory() {
    window.clearTimeout(histTimer);
    histTimer = 0;

    if (!document.hidden) {
      histTimer = window.setTimeout(pollHistory, windowMin > 60 ? HISTORY_LONG_MS : HISTORY_MS);
    }
  }

  // ---- okno histórie ----

  function applyWindow(minutes, persist) {
    windowMin = WINDOWS.indexOf(minutes) >= 0 ? minutes : 10;

    document.querySelectorAll(".tp-win button").forEach((button) => {
      const on = Number(button.dataset.min) === windowMin;

      button.classList.toggle("on", on);
      button.setAttribute("aria-pressed", on ? "true" : "false");
    });

    if (persist) {
      writeStore(WIN_KEY, String(windowMin));
    }
  }

  document.querySelectorAll(".tp-win button").forEach((button) => {
    button.addEventListener("click", () => {
      const minutes = Number(button.dataset.min);

      if (minutes === windowMin) {
        return;
      }

      applyWindow(minutes, true);
      history = null;
      renderHistory();
      window.clearTimeout(histTimer);
      histBusy = false;
      pollHistory();
    });
  });

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      window.clearTimeout(liveTimer);
      window.clearTimeout(histTimer);
      liveTimer = 0;
      histTimer = 0;
    } else {
      pollLive();
      pollHistory();
    }
  });

  if (refreshEl) {
    refreshEl.textContent = String(REFRESH_MS);
  }

  TILES.forEach(buildGraph);
  TILES.forEach((tile) => paint(tile, true));
  applyWindow(Number(readStore(WIN_KEY)), false);
  pollLive();
  pollHistory();

})();
