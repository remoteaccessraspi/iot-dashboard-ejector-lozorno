// =====================================================
// FETCH
// =====================================================

let tickInFlight = false;

async function fetchJSON(url){

  const r = await fetch(url,{cache:"no-store"});

  if(!r.ok) throw new Error("HTTP "+r.status);

  return await r.json();
}

function escapeHtml(s){
  return String(s)
    .replace(/&/g,"&amp;")
    .replace(/</g,"&lt;")
    .replace(/>/g,"&gt;")
    .replace(/"/g,"&quot;");
}


// =====================================================
// FORMAT
// =====================================================

function unitKind(unit){

  const u=String(unit||"").trim().toLowerCase();

  if(u.startsWith("kpa")) return "kPa";
  if(u.startsWith("pa")) return "Pa";
  if(u.startsWith("bar")) return "bar";
  if(u.startsWith("ma")) return "mA";

  return "";
}


function fmt(v,unit=null){

  if(v===null || v===undefined) return null;
  if(typeof v!=="number") return String(v);
  if(!Number.isFinite(v)) return String(v);

  const kind=unitKind(unit);

  if(kind==="Pa") return v.toFixed(0);
  if(kind==="kPa") return v.toFixed(1);
  if(kind==="bar") return v.toFixed(3);
  if(kind==="mA") return v.toFixed(2);

  return v.toFixed(1);
}


// Channel name. NA or "" means the input is not connected.
function safeName(name){

  if(name===undefined || name===null) return null;

  if(typeof name==="string"){
    const n=name.trim().toLowerCase();
    if(n==="" || n==="na") return null;
  }

  return name;
}


// =====================================================
// TIME UTIL
// =====================================================

function parseTime(str){

  if(!str) return null;

  return new Date(str.replace(" ","T"));
}

function isStale(dbTimeStr,serverTimeStr,thresholdSec=10){

  const dbTime=parseTime(dbTimeStr);
  const srvTime=parseTime(serverTimeStr);

  if(!dbTime || !srvTime) return false;

  const diff=(srvTime-dbTime)/1000;

  return diff>thresholdSec;
}


const TEMP_GROUPS = [
  ["Evaporator", ["t_evap_in", "t_evap_out", "t_control"]],
  ["Generator", ["t_gen_in", "t_gen_out"]],
  ["Condenser", ["t_cond_in", "t_cond_out"]],
];


function renderTemp(root, names, values, units, ids) {

  if (!root) return;

  const byId = new Map();

  if (values && Array.isArray(values)) {
    for (let i = 0; i < values.length; i++) {
      const id = ids && ids[i] ? ids[i] : (names ? names[i] : null);
      const label = names ? safeName(names[i]) : null;
      if (!id || label === null) continue;
      const unit = units && units[i] ? units[i] : null;
      const value = fmt(values[i], unit);
      byId.set(id, {
        label,
        text: (value === null ? "-" : value) + (unit ? " " + unit : ""),
      });
    }
  }

  const used = new Set();
  const sections = TEMP_GROUPS.map(([title, channels]) => {
    const rows = channels.filter((id) => byId.has(id));
    rows.forEach((id) => used.add(id));
    return [title, rows];
  });
  const rest = [...byId.keys()].filter((id) => !used.has(id));
  if (rest.length) sections.push(["", rest]);

  root.innerHTML = sections
    .filter(([, rows]) => rows.length)
    .map(([title, rows]) => {
      const body = rows.map((id) => {
        const item = byId.get(id);
        return `<div class="temp-row" data-channel="${escapeHtml(id)}" data-label="${escapeHtml(item.label)}"><span>${escapeHtml(item.label)}</span><b>${escapeHtml(item.text)}</b></div>`;
      }).join("");
      const heading = title ? `<h2>${escapeHtml(title)}</h2>` : "";
      return `<section class="hmi-panel temp-group">${heading}${body}</section>`;
    })
    .join("");

  paintTempWarning();
}


function renderChannelRows(root, names, values, units) {

  if (!root) return;

  const rows = [];

  if (values && Array.isArray(values)) {
    for (let i = 0; i < values.length; i++) {
      const label = names ? safeName(names[i]) : null;
      if (label === null) continue;
      const unit = units && units[i] ? units[i] : null;
      const value = fmt(values[i], unit);
      const text = (value === null ? "-" : value) + (unit ? " " + unit : "");
      rows.push(`<div class="loop-row"><span>${escapeHtml(label)}</span><b>${escapeHtml(text)}</b></div>`);
    }
  }

  root.innerHTML = rows.length ? rows.join("") : `<div class="loop-row"><span>No sensors</span><b>-</b></div>`;
}


function paintTempWarning() {

  const row = document.querySelector('.temp-row[data-channel="t_cond_in"]');
  const bar = document.getElementById("warnBar");

  if (!row) return;

  const label = row.dataset.label || "";
  const text = bar && !bar.hidden ? bar.textContent : "";
  row.classList.toggle("warn", Boolean(text) && (text.includes(label) || text.includes("t_cond_in")));
}


// =====================================================
// DB STATUS
// =====================================================

function setDb(status){

  const el=document.getElementById("dbStatus");

  if(!el) return;

  if(status==="OK"){

    el.textContent="OK";
    el.className="pill ok";

  }else{

    el.textContent=status || "ERR";
    el.className="pill bad";
  }
}


// =====================================================
// MAIN TICK
// =====================================================

async function tick(){

  if(tickInFlight) return;
  tickInFlight = true;

  try{

    const data=await fetchJSON("/api/latest");
    window.gd20StartReady = data.ready === true;

    // meta
    const lastUpdate=document.getElementById("lastUpdate");
    const refreshMs=document.getElementById("refreshMs");

    if(lastUpdate) lastUpdate.textContent=data.server_time || "-";
    if(refreshMs) refreshMs.textContent=data.refresh_ms || "-";

    setDb(data.db_status);

    const connection = document.getElementById("connState");
    if (connection) {
      const up = data.ssh_connected === true;
      connection.textContent = up ? "Connected" : "No connection";
      connection.classList.toggle("ok", up);
    }


    // --------------------------------------------------
    // LAST DB WRITE TIMES
    // --------------------------------------------------

    const tLast=document.getElementById("tLastDb");
    const iLast=document.getElementById("iLastDb");

    if(tLast){

      tLast.textContent=data.t_last_db || "-";

      if(isStale(data.t_last_db,data.server_time)){
        tLast.style.color="#b00020";
        tLast.style.fontWeight="700";
      }else{
        tLast.style.color="";
        tLast.style.fontWeight="";
      }
    }

    if(iLast){

      iLast.textContent=data.i_last_db || "-";

      if(isStale(data.i_last_db,data.server_time)){
        iLast.style.color="#b00020";
        iLast.style.fontWeight="700";
      }else{
        iLast.style.color="";
        iLast.style.fontWeight="";
      }
    }


    // --------------------------------------------------
    // SENSOR TABLES
    // --------------------------------------------------

    const tempGroups = document.getElementById("tempGroups");
    if (tempGroups) {
      renderTemp(tempGroups, data.t_names, data.t, data.t_units, data.t_ids);
    }

    const loopCurrents = document.getElementById("loopCurrents");
    const loopConverted = document.getElementById("loopConverted");
    if (loopCurrents && loopConverted) {
      renderChannelRows(loopCurrents, data.i_names, data.i, data.i_units);
      renderChannelRows(loopConverted, data.p_names, data.p, data.p_units);
    }

    renderGd20(data.gd20, data.server_time);
    renderEm2rs(data.em2rs, data.server_time, {
      name: data.p_names ? data.p_names[6] : null,
      kpa: data.p ? data.p[6] : null,
    });

  }
  catch(e){

    console.error("Tick error:",e);

    const lastUpdate=document.getElementById("lastUpdate");

    if(lastUpdate){
      lastUpdate.textContent="ERROR: "+e.message;
    }

    setDb("ERR");

  }finally{

    tickInFlight = false;
  }

}


// =====================================================
// GD20 CARD
// =====================================================

function gd20Num(value, digits){

  if(value===null || value===undefined || !Number.isFinite(value)) return "-";

  return Number(value).toFixed(digits);
}


function renderGd20(gd20, serverTime){

  const last=document.getElementById("gd20LastDb");
  const status=document.getElementById("gd20Status");
  const live=document.getElementById("gd20Live");

  if(!live || !status) return;

  function showEmpty(text){
    live.textContent=text;
  }

  if(!gd20){
    if(last) last.textContent="-";
    status.innerHTML='<span class="pill bad">OFFLINE</span>';
    showEmpty("No data");
    return;
  }

  if(last){
    last.textContent=gd20.updated_ts || "-";
    if(gd20.online!==1 || isStale(gd20.updated_ts, serverTime, 15)){
      last.style.color="#b00020";
      last.style.fontWeight="700";
    }else{
      last.style.color="";
      last.style.fontWeight="";
    }
  }

  const online = gd20.online===1
    ? '<span class="pill ok">ONLINE</span>'
    : '<span class="pill bad">OFFLINE</span>';
  const run = gd20.running===1
    ? '<span class="pill ok">RUN</span>'
    : (gd20.running===0
      ? '<span class="pill idle">STOP</span>'
      : '<span class="pill idle">UNKNOWN</span>');
  const fault = gd20.running===null
    ? '<span class="pill idle">UNKNOWN</span>'
    : ((gd20.fault_code===null || gd20.fault_code===0)
      ? '<span class="pill ok">NO FAULT</span>'
      : `<span class="pill bad">FAULT ${escapeHtml(gd20.fault_code)}</span>`);
  const externalStop = gd20.external_stop===1;
  const ext = externalStop
    ? '<span class="pill bad">EXT STOP</span>'
    : '';

  window.gd20ExternalStop = externalStop;
  status.innerHTML = online + run + fault + ext;

  const runBtn=document.getElementById("gd20Run");
  if(runBtn) runBtn.disabled = externalStop;

  const note=document.getElementById("gd20Cmd");
  if(note){
    if(externalStop){
      note.textContent = "External switch is open. Close it, then press RUN in service mode.";
      note.dataset.kind = "ext";
    }else if(note.dataset.kind !== "command" && note.dataset.kind !== "error"){
      note.textContent = "Service run ignores automatic stops. Use STOP to end it.";
      note.dataset.kind = "service";
    }
  }

  const visible = gd20.visible || {};
  const rows = [
    ["setpoint", "Setpoint", gd20Num(gd20.pid_setpoint_kpa, 1), "kPa"],
    ["setpoint_command", "Setpoint command", gd20Num(gd20.setpoint_command_kpa, 1), "kPa"],
    ["pid_feedback", "PID feedback", gd20Num(gd20.pid_feedback_kpa, 1), "kPa"],
    ["ai2", gd20.ai2_alias || "p_gen_prim_from_frq", gd20Num(gd20.ai2_kpa, 1), "kPa"],
    ["frequency", "Frequency", gd20Num(gd20.frequency_actual_hz, 2), "Hz"],
    ["frequency_set", "Set frequency", gd20Num(gd20.frequency_set_hz, 2), "Hz"],
    ["current", "Current", gd20Num(gd20.output_current_a, 1), "A"],
    ["voltage", "Output voltage", gd20Num(gd20.output_voltage_v, 0), "V"],
    ["dc_bus", "DC bus", gd20Num(gd20.dc_bus_voltage_v, 1), "V"],
    ["speed", "Speed", gd20.motor_speed_rpm===null || gd20.motor_speed_rpm===undefined ? "-" : String(gd20.motor_speed_rpm), "rpm"],
  ];

  const shown = [];

  for(const [key, label, value, unit] of rows){
    if(visible[key]===false || safeName(label)===null) continue;
    shown.push([label, value, unit]);
  }

  if(shown.length===0){
    showEmpty("No sensors");
    return;
  }

  live.innerHTML = shown.map(function(item){
    return `<div class="gd20-value-row"><span>${escapeHtml(item[0])}</span><b>${escapeHtml(item[1])} ${escapeHtml(item[2])}</b></div>`;
  }).join("");
}


async function sendGd20(run){

  const runBtn=document.getElementById("gd20Run");
  const stopBtn=document.getElementById("gd20Stop");
  const note=document.getElementById("gd20Cmd");

  if(runBtn) runBtn.disabled=true;
  if(stopBtn) stopBtn.disabled=true;

  try{
    const r = await fetch("/api/gd20/command",{
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify({run:run, service:run===true}),
      cache:"no-store"
    });

    if(r.status===409){
      let detail="";
      try{
        const payload=await r.json();
        detail = payload && payload.detail ? String(payload.detail) : "";
      }catch(_e){}
      if(note){
        if(detail==="external stop is active"){
          note.textContent = "External switch is open. Close it, then press RUN in service mode.";
          note.dataset.kind = "ext";
        }else{
          note.textContent = "Command was refused.";
          note.dataset.kind = "error";
        }
      }
      return;
    }

    if(!r.ok) throw new Error("HTTP "+r.status);

    if(note){
      note.textContent = run ? "RUN queued" : "STOP queued";
      note.dataset.kind = "command";
    }
  }
  catch(e){
    if(note){
      note.textContent = "Command error";
      note.dataset.kind = "error";
    }
    console.error(e);
  }
  finally{
    if(runBtn) runBtn.disabled = Boolean(window.gd20ExternalStop);
    if(stopBtn) stopBtn.disabled=false;
  }
}


async function sendGd20Setpoint(){

  const input=document.getElementById("gd20Setpoint");
  const button=document.getElementById("gd20Set");
  const note=document.getElementById("gd20Cmd");
  const setpoint=input ? Number(input.value) : NaN;
  const low=typeof GD20_SETPOINT_MIN==="number" ? GD20_SETPOINT_MIN : 0;
  const high=typeof GD20_SETPOINT_MAX==="number" ? GD20_SETPOINT_MAX : 1500;

  if(!Number.isFinite(setpoint) || setpoint<low || setpoint>high){
    if(note) note.textContent=`Setpoint must be ${low}..${high} kPa`;
    return;
  }

  if(button) button.disabled=true;

  try{
    const r = await fetch("/api/gd20/setpoint",{
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify({setpoint_kpa:setpoint}),
      cache:"no-store"
    });

    if(!r.ok) throw new Error("HTTP "+r.status);

    if(note) note.textContent=`Setpoint ${setpoint} kPa queued`;
  }
  catch(e){
    if(note) note.textContent="Setpoint error";
    console.error(e);
  }
  finally{
    if(button) button.disabled=false;
  }
}


function bindGd20Buttons(){

  const runBtn=document.getElementById("gd20Run");
  const stopBtn=document.getElementById("gd20Stop");
  const setBtn=document.getElementById("gd20Set");
  const input=document.getElementById("gd20Setpoint");

  if(runBtn) runBtn.addEventListener("click", () => sendGd20(true));
  if(stopBtn) stopBtn.addEventListener("click", () => sendGd20(false));
  if(setBtn) setBtn.addEventListener("click", () => sendGd20Setpoint());
  if(input){
    input.addEventListener("keydown", (event) => {
      if(event.key==="Enter"){
        event.preventDefault();
        sendGd20Setpoint();
      }
    });
  }
}


// =====================================================
// START
// =====================================================

function em2rsNum(value, digits){

  if(value===null || value===undefined || !Number.isFinite(Number(value))) return "-";

  return Number(value).toFixed(digits);
}


function renderEm2rs(em2rs, serverTime, pressure){

  const last=document.getElementById("em2rsLastDb");
  const status=document.getElementById("em2rsStatus");
  const live=document.getElementById("em2rsLive");
  const note=document.getElementById("em2rsNote");

  if(!live || !status) return;

  function showEmpty(text){
    live.textContent=text;
  }

  window.em2rsView = em2rs || null;

  if(!em2rs){
    if(last) last.textContent="-";
    status.innerHTML='<span class="pill bad">OFFLINE</span>';
    showEmpty("No data");
    applyEm2rsButtons();
    return;
  }

  const sample = em2rs.sample_ts || em2rs.updated_ts;
  const pollStale = em2rs.online!==1 || isStale(sample, serverTime, 15);
  const unchanged = Boolean(
    em2rs.sample_ts
    && em2rs.updated_ts
    && em2rs.updated_ts !== em2rs.sample_ts
    && isStale(em2rs.updated_ts, serverTime, 15)
  );
  const steady = document.getElementById("em2rsSteady");

  if(last){
    last.textContent=sample || "-";
    if(pollStale){
      last.style.color="#b00020";
      last.style.fontWeight="700";
    }else{
      last.style.color="";
      last.style.fontWeight="";
    }
  }

  if(steady){
    steady.textContent = (!pollStale && unchanged)
      ? "Values unchanged since " + em2rs.updated_ts + "."
      : "";
  }

  const online = em2rs.online===1
    ? '<span class="pill ok">ONLINE</span>'
    : '<span class="pill bad">OFFLINE</span>';
  const mode = em2rs.mode==="AUTO"
    ? '<span class="pill idle">AUTO</span>'
    : '<span class="pill ok">MANUAL</span>';
  const run = em2rs.running===1
    ? '<span class="pill ok">RUNNING</span>'
    : '<span class="pill idle">STOP</span>';
  const alarm = em2rs.alarm===1
    ? `<span class="pill bad">ALARM</span>`
    : '<span class="pill ok">OK</span>';

  status.innerHTML = online + mode + run + alarm;

  const requested = em2rs.requested_position_pct===null || em2rs.requested_position_pct===undefined
    ? "-"
    : `${em2rsNum(em2rs.requested_position_pct, 0)} % / ${em2rs.requested_position_steps ?? "-"}`;
  const actual = em2rs.actual_position_steps===null || em2rs.actual_position_steps===undefined
    ? "-"
    : `${em2rsNum(em2rs.actual_position_pct, 1)} % / ${em2rs.actual_position_steps}`;
  const check = em2rs.position_check
    ? `${em2rs.position_check} (${em2rs.actual_delta_steps ?? "-"} / ${em2rs.expected_delta_steps ?? "-"})`
    : "-";

  const setpoint = em2rs.setpoint_command_kpa===null || em2rs.setpoint_command_kpa===undefined
    ? "-"
    : `${em2rsNum(em2rs.setpoint_command_kpa, 1)} kPa`;

  const pressureName = (pressure && safeName(pressure.name)) || "p_evap_prim";
  const pressureText = !pressure || pressure.kpa===null || pressure.kpa===undefined
    ? "-"
    : `${em2rsNum(pressure.kpa, 1)} kPa`;

  const homing=["Homing", em2rs.position_valid===1 ? "valid" : "required"];
  const gd20Error = em2rs.gd20_error_kpa===null || em2rs.gd20_error_kpa===undefined
    ? null
    : `${em2rsNum(em2rs.gd20_error_kpa, 1)} kPa`;
  const gd20Stable = em2rs.gd20_stable===1;
  const gd20Text = gd20Stable
    ? (gd20Error ? `stable (${gd20Error})` : "stable")
    : (gd20Error ? `no (${gd20Error})` : "no");
  const gd20Class = gd20Stable ? "ok" : "bad";
  armEm2rsSettle(em2rs);
  const rows = [
    ["Mode", em2rs.mode || "-"],
    ["Setpoint p7", setpoint],
    ["Requested", requested],
    ["Actual", actual],
    ["Pulse check", check],
    ["Phase", em2rsPhaseLabel(em2rs)],
  ];

  const items = rows.concat([
    homing,
    [pressureName, pressureText],
    ["INVT", gd20Text, gd20Class],
  ]);
  live.innerHTML = items.map(function(item){
    const id = item[0]==="Phase" ? " id=\"em2rsPhase\"" : "";
    const cls = item[2] ? " "+item[2] : "";
    return `<div class="em2rs-value-row${cls}"><span>${escapeHtml(item[0])}</span><b${id}>${escapeHtml(item[1])}</b></div>`;
  }).join("");

  if(note){
    if(em2rs.alarm_text){
      note.textContent = em2rs.alarm_text;
      note.dataset.kind = "alarm";
    }else if(note.dataset.kind === "alarm"){
      note.textContent = "";
      note.dataset.kind = "";
    }
  }

  const setpointInput=document.getElementById("em2rsSetpoint");
  if(setpointInput && document.activeElement!==setpointInput && setpointInput.dataset.dirty!=="1"){
    if(em2rs.setpoint_command_kpa!==null && em2rs.setpoint_command_kpa!==undefined){
      setpointInput.value=String(em2rs.setpoint_command_kpa);
    }
  }

  applyEm2rsButtons();
}


function formatSettleRemain(seconds){

  const total = Math.max(0, Math.ceil(Number(seconds)));
  const minutes = Math.floor(total / 60);
  const rest = total % 60;

  return `${minutes}:${String(rest).padStart(2, "0")}`;
}


function armEm2rsSettle(em2rs){

  const remain = em2rs && em2rs.motion_phase==="TRIM_SETTLE"
    ? em2rs.trim_settle_remaining_s
    : null;

  if(remain===null || remain===undefined || !Number.isFinite(Number(remain))){
    window.em2rsSettleClock = null;
    return;
  }

  window.em2rsSettleClock = {
    remaining: Number(remain),
    at: performance.now(),
  };
}


function em2rsPhaseLabel(em2rs){

  const phase = (em2rs && em2rs.motion_phase) || "-";
  const clock = window.em2rsSettleClock;

  if(phase!=="TRIM_SETTLE" || !clock) return phase;

  const left = Math.max(0, clock.remaining - (performance.now() - clock.at) / 1000);

  return `${phase} ${formatSettleRemain(left)}`;
}


function applyEm2rsButtons(){

  const view=window.em2rsView;
  // Offline ventil alebo neznámy/stojaci menič: HMI nesmie zaradiť pohyb, ktorý master zahodí.
  const stopped = !view || view.online!==1 || view.mode==="AUTO" || view.running===1 || view.alarm===1;
  const driveNotRunning = !!(view && view.gd20_running!==1);
  const blocked = stopped || driveNotRunning;
  // Prvý Homing ide aj pri stojacom alebo stratenom meniči. Ďalší pohyb až s platnou polohou.
  const homingBlocked = stopped || (driveNotRunning && view.position_valid===1);
  const homing=document.getElementById("em2rsHoming");
  const setBtn=document.getElementById("em2rsSet");
  const down=document.getElementById("em2rsDown");
  const up=document.getElementById("em2rsUp");
  const input=document.getElementById("em2rsPosition");

  if(homing) homing.disabled=homingBlocked;
  if(setBtn) setBtn.disabled=blocked;
  if(down) down.disabled=blocked;
  if(up) up.disabled=blocked;
  if(input) input.disabled=blocked;
}


async function sendEm2rs(url, body, okText){

  const note=document.getElementById("em2rsNote");

  try{
    const r = await fetch(url,{
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify(body || {}),
      cache:"no-store"
    });

    if(!r.ok){
      let detail="Command error";
      try{
        const payload=await r.json();
        if(payload && payload.detail) detail=String(payload.detail);
      }catch(_e){}
      if(note) note.textContent=detail;
      return;
    }

    if(note){
      note.dataset.kind="local";
      note.textContent=okText;
    }
  }
  catch(e){
    if(note) note.textContent="Command error";
    console.error(e);
    return false;
  }

  return true;
}


function bindEm2rsButtons(){

  const manual=document.getElementById("em2rsManual");
  const auto=document.getElementById("em2rsAuto");
  const homing=document.getElementById("em2rsHoming");
  const setBtn=document.getElementById("em2rsSet");
  const down=document.getElementById("em2rsDown");
  const up=document.getElementById("em2rsUp");
  const reset=document.getElementById("em2rsReset");
  const input=document.getElementById("em2rsPosition");
  const setpointBtn=document.getElementById("em2rsSetpointSet");
  const setpointInput=document.getElementById("em2rsSetpoint");

  if(manual) manual.addEventListener("click", () => sendEm2rs("/api/em2rs/mode", {mode:"MANUAL"}, "Manual queued"));
  if(auto) auto.addEventListener("click", () => sendEm2rs("/api/em2rs/mode", {mode:"AUTO"}, "Auto queued"));
  if(homing) homing.addEventListener("click", () => sendEm2rs("/api/em2rs/homing", {}, "Homing queued"));
  if(reset) reset.addEventListener("click", () => sendEm2rs("/api/em2rs/alarm-reset", {}, "Alarm reset queued"));
  if(setpointBtn) setpointBtn.addEventListener("click", () => sendEm2rsSetpoint());
  if(setpointInput){
    setpointInput.addEventListener("input", () => {
      setpointInput.dataset.dirty="1";
    });
    setpointInput.addEventListener("keydown", (event) => {
      if(event.key==="Enter"){
        event.preventDefault();
        sendEm2rsSetpoint();
      }
    });
  }
  if(setBtn) setBtn.addEventListener("click", () => sendEm2rsPosition());
  if(down) down.addEventListener("click", () => stepEm2rsPosition(-1));
  if(up) up.addEventListener("click", () => stepEm2rsPosition(1));
  if(input){
    input.addEventListener("keydown", (event) => {
      if(event.key==="Enter"){
        event.preventDefault();
        sendEm2rsPosition();
      }
    });
  }
}


function stepEm2rsPosition(delta){

  const input=document.getElementById("em2rsPosition");
  if(!input || input.disabled) return;

  const current=Number(input.value);
  const base=Number.isFinite(current) ? current : 0;
  const next=Math.min(100, Math.max(0, base + delta));
  input.value=String(next);
}


function sendEm2rsSetpoint(){

  const input=document.getElementById("em2rsSetpoint");
  const setpoint=input ? Number(input.value) : NaN;
  const low=typeof EM2RS_SETPOINT_MIN==="number" ? EM2RS_SETPOINT_MIN : 0;
  const high=typeof EM2RS_SETPOINT_MAX==="number" ? EM2RS_SETPOINT_MAX : 220;

  if(!Number.isFinite(setpoint) || setpoint<low || setpoint>high){
    const note=document.getElementById("em2rsNote");
    if(note) note.textContent=`Setpoint must be ${low}..${high} kPa`;
    return;
  }

  sendEm2rs("/api/em2rs/setpoint", {setpoint_kpa:setpoint}, `Setpoint ${setpoint} kPa queued`).then((ok) => {
    if(ok && input) input.dataset.dirty="";
  });
}


function sendEm2rsPosition(){

  const input=document.getElementById("em2rsPosition");
  const percent=input ? Number(input.value) : NaN;

  if(!Number.isFinite(percent) || percent<0 || percent>100){
    const note=document.getElementById("em2rsNote");
    if(note) note.textContent="Position must be 0..100 %";
    return;
  }

  sendEm2rs("/api/em2rs/position", {position_pct:percent}, `Position ${percent} % queued`);
}


bindGd20Buttons();
bindEm2rsButtons();

tick();

setInterval(tick,REFRESH_MS);
setInterval(() => {
  const cell=document.getElementById("em2rsPhase");
  if(!cell || !window.em2rsSettleClock) return;
  cell.textContent=em2rsPhaseLabel(window.em2rsView);
}, 1000);