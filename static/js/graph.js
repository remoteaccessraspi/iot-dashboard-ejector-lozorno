console.log("graph.js v3 loaded")

let chart = null
let liveTimer = null
let liveMode = false
let liveInFlight = false
let chartGeneration = 0

const MAX_POINTS = 500
const LIVE_POLL_MS = 5000

//--------------------------------------------------
// LIGHT FILTER — preserve null gaps
//--------------------------------------------------

function avgFilter(data, window = 5) {

    const result = []
    const buf = []

    for (let i = 0; i < data.length; i++) {

        const v = data[i]

        if (v == null || !Number.isFinite(Number(v))) {
            result.push(null)
            buf.length = 0
            continue
        }

        const num = Number(v)
        buf.push(num)

        if (buf.length > window)
            buf.shift()

        const sum = buf.reduce((a, b) => a + b, 0)
        result.push(sum / buf.length)
    }

    return result
}

//--------------------------------------------------
// LIMIT DATA
//--------------------------------------------------

function limitData(arr) {

    if (!arr) return []

    if (arr.length <= MAX_POINTS)
        return arr

    // Rovnomerne cez celé okno. Prvý aj posledný bod ostanú, inak 24 h
    // neskončí v tom istom čase, v akom začalo.
    const step = arr.length / MAX_POINTS
    const picked = []

    for (let i = 0; i < MAX_POINTS; i++)
        picked.push(arr[Math.floor(i * step)])

    picked[picked.length - 1] = arr[arr.length - 1]

    return picked
}

//--------------------------------------------------
// AUTOSCALE
//--------------------------------------------------

function autoScale(minVal, maxVal) {

    if (!Number.isFinite(minVal) || !Number.isFinite(maxVal))
        return { min: 0, max: 1 }

    const span = Math.abs(maxVal - minVal)
    const magnitude = Math.max(Math.abs(minVal), Math.abs(maxVal))
    const pad = Math.max(span * 0.15, magnitude * 0.01, 0.5)

    return {
        min: minVal - pad,
        max: maxVal + pad
    }
}

//--------------------------------------------------
// SELECTED CHANNELS
//--------------------------------------------------

function channelLabel(ch) {

    const boxes = document.querySelectorAll("input[type=checkbox]")

    for (const cb of boxes) {

        if (cb.value.toLowerCase() !== ch) continue

        const label = (cb.dataset.label || "").trim()
        if (label) return label
    }

    return ch.toUpperCase()
}

function getSelected(prefix) {

    let result = []

    document.querySelectorAll("input[type=checkbox]").forEach(cb => {

        if (!cb.checked) return

        const v = cb.value.toLowerCase()

        if (v.startsWith(prefix))
            result.push(v)
    })

    return result
}

function ensureSelection() {

    const any = document.querySelector("input[type=checkbox]:checked")
    if (any) return true

    const first = document.querySelector("input[type=checkbox]")
    if (!first) return false

    first.checked = true
    return true
}

//--------------------------------------------------
// RANGE
//--------------------------------------------------

function getRange() {

    const val = document.getElementById("range").value

    if (val.endsWith("m"))
        return { minutes: parseInt(val, 10), hours: null }

    if (val.endsWith("h"))
        return { minutes: null, hours: parseInt(val, 10) }

    return { minutes: null, hours: 24 }
}

/** LIVE drží 5 min, 10 min, 30 min a 1 h. Dlhší rozsah ukazuje posledných 10 min. */
function getLiveMinutes() {

    const range = getRange()

    if (range.minutes)
        return Math.max(1, range.minutes)

    if (range.hours === 1)
        return 60

    return 10
}

//--------------------------------------------------
// LIVE BUTTON
//--------------------------------------------------

function setLiveButton(state) {

    const btn = document.getElementById("btnLive")
    if (!btn) return

    if (state) {
        btn.classList.add("btn-live-active")
        btn.classList.remove("btn-live")
        btn.textContent = "LIVE ON"
    } else {
        btn.classList.remove("btn-live-active")
        btn.classList.add("btn-live")
        btn.textContent = "LIVE"
    }
}

//--------------------------------------------------
// BUILD DATASETS FROM API PAYLOAD
//--------------------------------------------------

function buildSeries(data) {

    let labels = limitData(data.time || [])
    let tChannels = getSelected("t")
    let pChannels = getSelected("p")

    let datasets = []

    let tempMin = Infinity
    let tempMax = -Infinity
    let pressMin = Infinity
    let pressMax = -Infinity
    let flowMin = Infinity
    let flowMax = -Infinity

    for (const ch of tChannels) {

        if (!data.t || !data.t[ch]) continue

        let raw = limitData(data.t[ch])

        // zarovnanie dĺžky s labels po limitData
        if (raw.length > labels.length)
            raw = raw.slice(-labels.length)
        else if (raw.length < labels.length)
            raw = Array(labels.length - raw.length).fill(null).concat(raw)

        let values = avgFilter(raw, 5)

        values.forEach(v => {
            if (v != null && Number.isFinite(v)) {
                if (v < tempMin) tempMin = v
                if (v > tempMax) tempMax = v
            }
        })

        datasets.push({
            label: channelLabel(ch),
            data: values,
            yAxisID: "yTemp",
            pointRadius: 0,
            spanGaps: false,
            tension: 0.2
        })
    }

    for (const ch of pChannels) {

        if (!data.p || !data.p[ch]) continue

        let raw = limitData(data.p[ch])

        if (raw.length > labels.length)
            raw = raw.slice(-labels.length)
        else if (raw.length < labels.length)
            raw = Array(labels.length - raw.length).fill(null).concat(raw)

        let values = avgFilter(raw, 5)
        const axisId = axisOfChannel(ch)

        values.forEach(v => {
            if (v != null && Number.isFinite(v)) {
                if (axisId === "yFlow") {
                    if (v < flowMin) flowMin = v
                    if (v > flowMax) flowMax = v
                } else {
                    if (v < pressMin) pressMin = v
                    if (v > pressMax) pressMax = v
                }
            }
        })

        datasets.push({
            label: channelLabel(ch),
            data: values,
            yAxisID: axisId,
            pointRadius: 0,
            spanGaps: false,
            tension: 0.2
        })
    }

    const gd20Keys = {
        gd20_ai2: "ai2_kpa",
        gd20_pid_feedback: "pid_feedback_kpa"
    }

    for (const ch of getSelected("gd20_")) {

        const key = gd20Keys[ch]

        if (!key || !data.gd20 || !data.gd20[key]) continue

        let raw = limitData(data.gd20[key])

        if (raw.length > labels.length)
            raw = raw.slice(-labels.length)
        else if (raw.length < labels.length)
            raw = Array(labels.length - raw.length).fill(null).concat(raw)

        let values = avgFilter(raw, 5)

        values.forEach(v => {
            if (v != null && Number.isFinite(v)) {
                if (v < pressMin) pressMin = v
                if (v > pressMax) pressMax = v
            }
        })

        datasets.push({
            label: channelLabel(ch),
            data: values,
            yAxisID: "yPress",
            pointRadius: 0,
            spanGaps: true,
            tension: 0.2
        })
    }

    return {
        labels,
        datasets,
        tempScale: autoScale(tempMin, tempMax),
        pressScale: autoScale(pressMin, pressMax),
        flowScale: autoScale(flowMin, flowMax)
    }
}

//--------------------------------------------------
// RENDER / UPDATE CHART
//--------------------------------------------------

function unitName(unit) {

    return String(unit || "").split("(")[0].trim()
}

function pressAxisTitle() {

    const units = []

    document.querySelectorAll("input[type=checkbox]:checked").forEach(cb => {

        if (axisOfChannel(cb.value) !== "yPress") return

        const name = unitName(cb.dataset.unit)
        if (name && !units.includes(name)) units.push(name)
    })

    return units.length ? units.join(" / ") : "kPa"
}

const axisUnits = {
    id: "axisUnits",
    afterDraw(chart) {
        const area = chart.chartArea
        if (!area) return

        const ctx = chart.ctx
        ctx.save()
        ctx.fillStyle = "#ffffff"
        ctx.font = "700 13px system-ui, sans-serif"
        ctx.textBaseline = "bottom"

        const y = area.top - 22

        const drawTitle = (scale, text) => {
            if (!scale || scale.options.display === false) return
            const onRight = scale.position === "right"
            ctx.textAlign = onRight ? "right" : "left"
            ctx.fillText(text, onRight ? scale.right : scale.left, y)
        }

        drawTitle(chart.scales.yPress, pressAxisTitle())
        drawTitle(chart.scales.yFlow, "l/s")
        drawTitle(chart.scales.yTemp, "°C")

        ctx.restore()
        placeAxisButtons(chart)
    }
}

/** Osem značiek vrátane prvého a posledného času. autoSkip koniec okna odreže. */
function pinTimeTicks(scale) {

    const ticks = scale.ticks || []
    const count = ticks.length
    const limit = 8

    if (count <= limit) return

    const last = count - 1
    const picked = []

    for (let i = 0; i < limit; i++)
        picked.push(ticks[Math.round(i * last / (limit - 1))])

    scale.ticks = picked
}

function quietGrid(draw) {

    return {
        drawOnChartArea: draw,
        color: "#3d4852",
        lineWidth: 0.7,
        tickColor: "#ffffff",
        tickWidth: 1
    }
}


const fineGrid = {
    id: "fineGrid",
    beforeDraw(chart) {
        const area = chart.chartArea
        if (!area) return

        const ctx = chart.ctx
        ctx.save()
        ctx.strokeStyle = "#2c3640"
        ctx.lineWidth = 0.4

        const minors = (scale, horizontal) => {
            if (!scale || scale.options.display === false) return
            const ticks = scale.ticks || []

            for (let i = 0; i < ticks.length - 1; i++) {
                const a = scale.getPixelForTick(i)
                const b = scale.getPixelForTick(i + 1)

                for (let step = 1; step <= 3; step++) {
                    const pos = a + (b - a) * step / 4
                    ctx.beginPath()
                    if (horizontal) {
                        ctx.moveTo(area.left, pos)
                        ctx.lineTo(area.right, pos)
                    } else {
                        ctx.moveTo(pos, area.top)
                        ctx.lineTo(pos, area.bottom)
                    }
                    ctx.stroke()
                }
            }
        }

        minors(chart.scales.x, false)

        for (const id of ["yPress", "yFlow", "yTemp"]) {
            const scale = chart.scales[id]
            if (!scale || !scale.options.grid || scale.options.grid.drawOnChartArea === false) continue
            minors(scale, true)
        }

        ctx.restore()
    }
}


function renderChart(series) {

    if (chart)
        chart.destroy()

    const place = placeAxes(series)

    chart = new Chart(document.getElementById("chart"), {

        type: "line",

        plugins: [fineGrid, axisUnits],

        data: {
            labels: series.labels,
            datasets: series.datasets
        },

        options: {

            responsive: true,
            maintainAspectRatio: false,
            animation: false,
            color: "#ffffff",

            elements: {
                line: { borderWidth: 2 },
                point: { radius: 0 }
            },

            layout: {
                padding: { top: 42 }
            },

            interaction: {
                mode: "index",
                intersect: false
            },

            plugins: {

                decimation: {
                    enabled: true,
                    algorithm: "lttb",
                    samples: 100
                },

                legend: {
                    labels: {
                        font: { size: 13, weight: "bold" },
                        color: "#ffffff"
                    }
                },

                tooltip: {
                    titleFont: { size: 18, weight: "bold" },
                    bodyFont: { size: 18, weight: "bold" }
                }
            },

            scales: {

                x: {
                    afterBuildTicks: pinTimeTicks,
                    ticks: {
                        autoSkip: false,
                        font: { size: 13 },
                        color: "#ffffff",
                        maxRotation: 0,
                        minRotation: 0
                    },
                    border: {
                        color: "#ffffff",
                        width: 2
                    },
                    grid: quietGrid(true)
                },

                yPress: {
                    display: place.yPress.display,
                    position: place.yPress.position,
                    weight: place.yPress.weight,
                    min: limitsFor("yPress", series.pressScale).min,
                    max: limitsFor("yPress", series.pressScale).max,
                    ticks: {
                        font: { size: 13 },
                        color: "#ffffff"
                    },
                    border: {
                        color: "#ffffff",
                        width: 2
                    },
                    grid: quietGrid(place.yPress.grid)
                },

                yFlow: {
                    display: place.yFlow.display,
                    position: place.yFlow.position,
                    weight: place.yFlow.weight,
                    min: limitsFor("yFlow", series.flowScale).min,
                    max: limitsFor("yFlow", series.flowScale).max,
                    ticks: {
                        font: { size: 13 },
                        color: "#ffffff"
                    },
                    border: {
                        color: "#ffffff",
                        width: 2
                    },
                    grid: quietGrid(place.yFlow.grid)
                },

                yTemp: {
                    display: place.yTemp.display,
                    position: place.yTemp.position,
                    weight: place.yTemp.weight,
                    min: limitsFor("yTemp", series.tempScale).min,
                    max: limitsFor("yTemp", series.tempScale).max,
                    ticks: {
                        font: { size: 13 },
                        color: "#ffffff"
                    },
                    border: {
                        color: "#ffffff",
                        width: 2
                    },
                    grid: quietGrid(place.yTemp.grid)
                }
            }
        }
    })

    syncAxes(series)
    placeAxisButtons(chart)
}

function axisExtent(datasets, axisId) {

    let min = Infinity
    let max = -Infinity

    for (const ds of datasets) {

        if (ds.yAxisID !== axisId) continue

        for (const value of ds.data || []) {

            if (value == null || !Number.isFinite(Number(value))) continue

            const num = Number(value)
            if (num < min) min = num
            if (num > max) max = num
        }
    }

    if (!Number.isFinite(min) || !Number.isFinite(max))
        return null

    return autoScale(min, max)
}

const AXIS_IDS = ["yPress", "yFlow", "yTemp"]
const axisMode = { yPress: "auto", yFlow: "auto", yTemp: "auto" }
const axisVisible = { yPress: false, yFlow: false, yTemp: false }

function placeAxes(series) {

    const visible = AXIS_IDS.filter(id => seriesUses(series, id))
    const place = {}

    visible.forEach((id, index) => {
        const onRight = visible.length > 1 && index > 0
        place[id] = {
            display: true,
            position: onRight ? "right" : "left",
            weight: onRight ? index : 0,
            grid: index === 0
        }
    })

    for (const id of AXIS_IDS) {
        if (place[id]) continue
        place[id] = { display: false, position: "left", weight: 0, grid: false }
    }

    return place
}

function seriesUses(series, axisId) {

    return (series.datasets || []).some(ds => ds.yAxisID === axisId)
}

function syncAxes(series) {

    const place = placeAxes(series)

    for (const id of AXIS_IDS)
        axisVisible[id] = place[id].display

    paintAxisButtons()

    if (!chart) return

    for (const id of AXIS_IDS) {
        const scale = chart.options.scales[id]
        if (!scale) continue
        scale.display = place[id].display
        scale.position = place[id].position
        scale.weight = place[id].weight
        if (scale.grid)
            scale.grid.drawOnChartArea = place[id].grid
    }
}

function channelFullRange(cb) {

    const declaredMin = Number(cb.dataset.fullMin)
    const declaredMax = Number(cb.dataset.fullMax)

    if (Number.isFinite(declaredMin) && Number.isFinite(declaredMax) && declaredMax > declaredMin)
        return { min: declaredMin, max: declaredMax }

    const text = cb.closest("label") ? cb.closest("label").textContent : ""
    const match = text.match(/\((-?\d+(?:\.\d+)?)\s*-\s*(-?\d+(?:\.\d+)?)\)/)

    if (!match) return null

    return { min: Number(match[1]), max: Number(match[2]) }
}

function axisOfChannel(value) {

    const key = String(value || "").toLowerCase()
    if (key.startsWith("t")) return "yTemp"

    const boxes = document.querySelectorAll("input[type=checkbox]")
    for (const cb of boxes) {
        if (cb.value.toLowerCase() !== key) continue
        if (unitName(cb.dataset.unit).toLowerCase().includes("l/s")) return "yFlow"
    }

    return "yPress"
}

function fullSpan(axisId) {

    let min = null
    let max = null

    document.querySelectorAll("input[type=checkbox]:checked").forEach(cb => {

        if (axisOfChannel(cb.value) !== axisId) return

        const span = channelFullRange(cb)
        if (!span) return

        min = min === null ? span.min : Math.min(min, span.min)
        max = max === null ? span.max : Math.max(max, span.max)
    })

    if (min === null || max === null || max <= min) return null

    return { min, max }
}

function limitsFor(axisId, fitted) {

    if (axisMode[axisId] === "full") {
        const full = fullSpan(axisId)
        if (full) return full
    }

    return fitted || { min: 0, max: 1 }
}

function axisScaleTitle(axisId) {

    if (axisId === "yFlow") return "l/s"
    if (axisId === "yTemp") return "°C"
    return pressAxisTitle()
}


function paintAxisButtons() {

    const buttons = [
        ["yPress", "btnScalePress"],
        ["yFlow", "btnScaleFlow"],
        ["yTemp", "btnScaleTemp"],
    ]

    for (const [axisId, id] of buttons) {

        const btn = document.getElementById(id)
        if (!btn) continue

        btn.hidden = !axisVisible[axisId]

        const full = axisMode[axisId] === "full"
        btn.classList.toggle("axis-full", full)
        btn.classList.toggle("axis-auto", !full)
        btn.textContent = ""
        btn.setAttribute("aria-label", (full ? "Full" : "Autoscale") + " " + axisScaleTitle(axisId))
    }
}


function placeAxisButtons(view) {

    view = view || chart
    if (!view || !view.canvas) return

    const canvas = view.canvas
    const buttons = [
        ["yPress", "btnScalePress"],
        ["yFlow", "btnScaleFlow"],
        ["yTemp", "btnScaleTemp"],
    ]
    const size = 28
    const boxes = []

    for (const [axisId, id] of buttons) {

        const btn = document.getElementById(id)
        const scale = view.scales[axisId]
        if (!btn || btn.hidden || !scale || scale.options.display === false) continue

        const onRight = scale.position === "right"
        boxes.push({
            btn,
            top: scale.top - 22 - 16 - 4 - size,
            left: onRight ? scale.right - size : scale.left,
            size
        })
    }

    boxes.sort((a, b) => a.left - b.left)

    for (let i = 1; i < boxes.length; i++) {
        const need = boxes[i - 1].left + boxes[i - 1].size + 4
        if (boxes[i].left < need) {
            const shift = need - boxes[i].left
            for (let j = 0; j < i; j++) boxes[j].left -= shift
        }
    }

    const limit = canvas.offsetLeft + canvas.clientWidth - size

    for (const box of boxes) {
        box.btn.style.top = (canvas.offsetTop + Math.max(0, box.top)) + "px"
        box.btn.style.left = (Math.min(canvas.offsetLeft + box.left, limit)) + "px"
    }
}

function toggleAxisScale(axisId) {

    if (!chart || !chart.options.scales[axisId]) return

    axisMode[axisId] = axisMode[axisId] === "full" ? "auto" : "full"

    const fitted = axisExtent(chart.data.datasets, axisId) || autoScale(Infinity, -Infinity)
    const limits = limitsFor(axisId, fitted)

    chart.options.scales[axisId].min = limits.min
    chart.options.scales[axisId].max = limits.max
    paintAxisButtons()
    chart.update("none")
    placeAxisButtons(chart)
}

function applySeriesToChart(series) {

    const scales = chart && chart.options.scales
    const missingAxis = AXIS_IDS.some(id => seriesUses(series, id) && !(scales && scales[id]))

    if (!chart || missingAxis) {
        renderChart(series)
        return
    }

    chart.data.labels = series.labels
    chart.data.datasets = series.datasets
    syncAxes(series)

    const fitted = {
        yTemp: series.tempScale,
        yPress: series.pressScale,
        yFlow: series.flowScale
    }

    for (const id of AXIS_IDS) {
        const scale = chart.options.scales[id]
        if (!scale) continue
        const limits = limitsFor(id, fitted[id])
        scale.min = limits.min
        scale.max = limits.max
    }

    chart.update("none")
    placeAxisButtons(chart)
}

//--------------------------------------------------
// LOAD GRAPH (history / selected range)
//--------------------------------------------------

async function loadGraph() {

    stopLive()

    const gen = ++chartGeneration

    if (!ensureSelection()) {
        console.warn("No channels available")
        return
    }

    const range = getRange()

    let url = range.minutes
        ? `/api/live?minutes=${range.minutes}`
        : `/api/history?hours=${range.hours}`

    const r = await fetch(url, { cache: "no-store" })
    if (!r.ok) return console.error("API error")

    const data = await r.json()
    if (!data.time) return console.error("Invalid API")

    if (gen !== chartGeneration) return

    const series = buildSeries(data)

    if (series.datasets.length === 0) {
        console.warn("No data for selected channels")
        return
    }

    renderChart(series)
}

//--------------------------------------------------
// LIVE — full refresh of live window (dev-friendly)
//--------------------------------------------------

async function refreshLive() {

    if (liveInFlight) return
    liveInFlight = true

    const gen = chartGeneration

    try {

        if (!ensureSelection()) return

        const minutes = getLiveMinutes()
        const r = await fetch(`/api/live?minutes=${minutes}`, { cache: "no-store" })
        if (!r.ok) return

        const data = await r.json()
        if (!data.time) return

        // Load/stopLive medzitým zrušili túto generáciu
        if (gen !== chartGeneration || !liveMode) return

        const series = buildSeries(data)

        if (series.datasets.length === 0) return

        applySeriesToChart(series)

    } catch (e) {

        console.error("LIVE refresh error:", e)

    } finally {

        liveInFlight = false
    }
}

function startLive() {

    if (liveTimer) return

    liveMode = true
    chartGeneration++
    setLiveButton(true)

    refreshLive()
    liveTimer = setInterval(refreshLive, LIVE_POLL_MS)
}

function stopLive() {

    clearInterval(liveTimer)
    liveTimer = null

    liveMode = false
    chartGeneration++
    setLiveButton(false)
}

function toggleLive() {

    liveMode ? stopLive() : startLive()
}

//--------------------------------------------------
// INIT
//--------------------------------------------------

document.addEventListener("DOMContentLoaded", () => {

    console.log("Graph v3 ready")

    // predvolene prvý dostupný kanál + načítaj graf
    ensureSelection()

    const pressBtn = document.getElementById("btnScalePress")
    const flowBtn = document.getElementById("btnScaleFlow")
    const tempBtn = document.getElementById("btnScaleTemp")

    if (pressBtn) pressBtn.addEventListener("click", () => toggleAxisScale("yPress"))
    if (flowBtn) flowBtn.addEventListener("click", () => toggleAxisScale("yFlow"))
    if (tempBtn) tempBtn.addEventListener("click", () => toggleAxisScale("yTemp"))
    paintAxisButtons()

    loadGraph()
})
