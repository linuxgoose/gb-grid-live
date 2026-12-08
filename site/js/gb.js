// Great Britain dashboard. Reads data.json (written by fetch_data.py every 5 minutes).

const { esc, num, gw, setText, timeFmt, plotLayout, plotConfig, fuelColours, indexColour } = GridLive;

const sourceTooltips = {
    "Fossil fuels": "Energy from coal and natural gas. The UK aims to phase out unabated fossil fuel generation as part of its Clean Power 2030 plan.",
    "Renewables": "Wind, solar and hydro, including wind and solar connected to local distribution networks.",
    "Other sources": "Nuclear and biomass. Nuclear provides steady zero-carbon output; biomass (like Drax) is dispatchable, though how green it is is debated.",
    "Interconnectors": "Subsea cables to France, Norway, Belgium, the Netherlands, Denmark and Ireland. Positive is importing, negative is exporting.",
    "Storage": "Pumped hydro storage, acting as a giant battery. Negative means it's pumping (charging).",
    wind: "Onshore and offshore wind, including smaller wind farms on local networks (estimated by NESO).",
    gas: "Combined and open cycle gas turbines. Flexible, but the largest source of grid emissions.",
    int_france: "IFA, IFA2 and ElecLink to France, mostly exchanging nuclear-heavy French electricity.",
    int_ireland: "Moyle, East West and Greenlink to Northern Ireland and Ireland.",
    int_netherlands: "BritNed to the Netherlands.",
    int_belgium: "Nemo Link to Belgium.",
    int_norway: "North Sea Link to Norway's hydropower.",
    int_denmark: "Viking Link to Denmark, mostly exchanging wind.",
    nuclear: "Steady zero-carbon baseload. Hinkley Point C and Sizewell C are being built to replace the ageing fleet.",
    biomass: "Mostly wood pellets burned at Drax.",
    solar: "Solar PV across GB, estimated by Sheffield Solar's PV_Live.",
    other: "Oil and other sources not categorised separately by Elexon.",
    hydro: "Conventional hydropower, mainly in the Scottish Highlands.",
    pumped: "Pumped storage hydro (like Dinorwig). Negative means it's pumping water uphill.",
    coal: "Unabated coal. Britain's last coal plant, Ratcliffe-on-Soar, closed in September 2024.",
};

const groups = {
    "Fossil fuels": ["gas", "coal"],
    Renewables: ["wind", "solar", "hydro"],
    "Other sources": ["nuclear", "biomass", "other"],
    Interconnectors: ["int_france", "int_ireland", "int_netherlands", "int_belgium", "int_norway", "int_denmark"],
    Storage: ["pumped"],
};
const groupColours = { "Fossil fuels": "#b01212", Renewables: "#0b5c19", "Other sources": "#eb7113", Interconnectors: "#2b60a3", Storage: "#023e8a" };

const labelFor = (key) => {
    const k = key.replace(/^int_/, "");
    return k.charAt(0).toUpperCase() + k.slice(1);
};

let current = null;
let maxSourceScale = 10000;

function renderBars(containerId, items, scaleMax, total, colourMap, unit = "GW") {
    const container = document.getElementById(containerId);
    if (!container) return;
    container.innerHTML = "";
    items.forEach((item) => {
        const pc = total > 0 ? ((item.mw / total) * 100).toFixed(1) : "0.0";
        const width = Math.max((Math.max(item.mw, 0) / scaleMax) * 100, 0.5);
        const colour = colourMap[item.source] || "#777";
        const tip = sourceTooltips[item.source];
        const row = document.createElement("div");
        row.className = "bar-row";
        row.innerHTML = `
            <div class="bar-label" style="color:${colour};font-size:12px;">
                ${esc(labelFor(item.source))}
                ${tip ? `<span class="tooltip-icon" tabindex="0">ℹ<span class="tooltip-text">${esc(tip)}</span></span>` : ""}
            </div>
            <div class="bar-track"><div class="bar-fill" style="width:${width}%;background-color:${colour}"></div></div>
            <div class="bar-value">${gw(item.mw, 2)} <span style="font-size:12px;font-weight:normal;">${unit}</span><br>
                <span style="color:${colour};">${pc}%</span></div>`;
        container.appendChild(row);
    });
}

function renderRecords(records) {
    const list = document.getElementById("notable-records-list");
    if (!list || !records) return;
    const rows = [
        ["Highest wind generation", records.highest_wind_gw, "GW"],
        ["Highest zero-carbon share", records.highest_zero_carbon_pc, "%"],
        ["Lowest fossil fuel share", records.lowest_fossil_fuel_pc, "%"],
        ["Lowest carbon intensity", records.lowest_carbon_intensity, " gCO2/kWh"],
        ["Longest coal-free period", records.longest_coal_free_days, " days"],
    ];
    list.innerHTML = rows
        .filter(([, r]) => r)
        .map(([label, r, unit]) => `<li><strong>${esc(label)}:</strong> ${esc(r.value)}${esc(unit)} (${esc(r.date)})</li>`)
        .join("");
}

function renderSankey(gen) {
    const labels = [];
    const sources = [];
    const targets = [];
    const values = [];
    const colours = [];
    const producing = Object.keys(gen).filter((k) => gen[k] > 0);
    producing.forEach((k) => labels.push(k));
    const demandIndex = labels.length;
    labels.push("Demand");
    producing.forEach((k, i) => {
        sources.push(i);
        targets.push(demandIndex);
        values.push(gen[k]);
        colours.push((fuelColours[k] || "#cccccc") + "80");
    });
    Object.keys(gen)
        .filter((k) => k.startsWith("int_") && gen[k] < 0)
        .forEach((k) => {
            labels.push(`${k}_export`);
            sources.push(demandIndex);
            targets.push(labels.length - 1);
            values.push(Math.abs(gen[k]));
            colours.push("#ff4c4c80");
        });
    Plotly.react("sankey-container", [{
        type: "sankey",
        orientation: "h",
        node: { pad: 15, thickness: 30, line: { color: "black", width: 0.5 }, label: labels.map((l) => l.replace("int_", "").replace("_export", " (export)").toUpperCase()) },
        link: { source: sources, target: targets, value: values, color: colours },
    }], plotLayout({ hovermode: "closest" }), plotConfig);
}

function renderScatter(points) {
    if (!points || !points.length) return;
    Plotly.react("scatter-container", [{
        x: points.map((d) => d.intensity),
        y: points.map((d) => d.price),
        text: points.map((d) => timeFmt(d.time, { weekday: "short", day: "numeric", month: "short" })),
        mode: "markers",
        type: "scatter",
        marker: { size: 7, color: "#3b82f6", opacity: 0.55 },
        hovertemplate: "%{text}<br>%{x} gCO2/kWh, £%{y}/MWh<extra></extra>",
    }], plotLayout({ hovermode: "closest", xaxis: { title: "Carbon intensity (gCO2/kWh)" }, yaxis: { title: "Price (£/MWh)" } }), plotConfig);
}

function renderInterconnectors(gen) {
    const container = document.getElementById("interconnector-container");
    if (!container) return;
    // Typical intensity of each neighbour's grid: indicative only, not live.
    const typical = {
        int_france: [60, "Nuclear dominant"], int_norway: [30, "Hydro dominant"], int_belgium: [180, "Nuclear, gas and wind"],
        int_netherlands: [280, "Gas and wind"], int_denmark: [150, "Wind and fossil"], int_ireland: [350, "Gas heavy"],
    };
    const flows = Object.keys(gen).filter((k) => k.startsWith("int_")).sort((a, b) => gen[b] - gen[a]);
    container.innerHTML = flows.map((k) => {
        const mw = gen[k];
        const [val, desc] = typical[k] || [200, "Unknown mix"];
        const importing = mw > 0;
        const clean = val < 100;
        const colour = !importing ? "#64748b" : clean ? "#10b981" : "#f97316";
        const status = mw === 0 ? "Idle" : importing ? (clean ? "Importing · low carbon" : "Importing · higher carbon") : "Exporting";
        return `<div class="flow-row" style="border-left-color:${colour}">
            <div><strong>${esc(labelFor(k).toUpperCase())}</strong> ${importing ? "+" : ""}${gw(mw, 2)} GW
            <p>Typical carbon intensity of their grid: ~${val} gCO2/kWh, ${esc(desc)}</p></div>
            <span class="pill" style="background:${colour}">${esc(status)}</span></div>`;
    }).join("");
}

function renderTimeline(series) {
    const el = document.getElementById("timeline-container");
    if (!el || !series || !series.length) return;
    const x = series.map((r) => r.time);
    const order = ["nuclear", "biomass", "hydro", "wind", "solar", "gas", "coal", "other", "pumped", "int_france", "int_norway", "int_belgium", "int_netherlands", "int_denmark", "int_ireland"];
    const traces = order
        .filter((k) => series.some((r) => (r[k] || 0) > 0))
        .map((k) => ({
            x,
            y: series.map((r) => Math.max(r[k] || 0, 0) / 1000),
            name: labelFor(k),
            type: "scatter",
            mode: "lines",
            stackgroup: "gen",
            line: { width: 0.5, color: fuelColours[k] },
            hovertemplate: "%{y:.2f} GW",
        }));
    Plotly.react(el, traces, plotLayout({ yaxis: { title: "GW" }, legend: { orientation: "h", y: -0.15 } }), plotConfig);
}

function renderForecast(slots, windows) {
    const el = document.getElementById("forecast-container");
    if (!el) return;
    if (!slots || !slots.length) {
        el.innerHTML = "<p>No forecast available right now.</p>";
        return;
    }
    const best = (windows || []).find((w) => w.hours === 4);
    const shapes = best ? [{ type: "rect", xref: "x", yref: "paper", x0: best.from, x1: best.to, y0: 0, y1: 1, fillcolor: "#10b981", opacity: 0.15, line: { width: 0 } }] : [];
    Plotly.react(el, [{
        x: slots.map((s) => s.from),
        y: slots.map((s) => s.intensity),
        type: "bar",
        marker: { color: slots.map((s) => indexColour(s.index)) },
        hovertemplate: "%{y} gCO2/kWh<extra></extra>",
    }], plotLayout({ yaxis: { title: "gCO2/kWh" }, shapes, bargap: 0.1 }), plotConfig);

    const list = document.getElementById("best-windows");
    if (list) {
        list.innerHTML = (windows || []).map((w) => `
            <div class="metric-card theme-generation">
                <h2>Best ${esc(w.hours)}-hour window</h2>
                <div class="value" style="font-size:22px">${timeFmt(w.from)}–${timeFmt(w.to)}</div>
                <p class="muted">${timeFmt(w.from, { weekday: "short", hour: undefined, minute: undefined })} · about ${esc(w.avg_intensity)} gCO2/kWh</p>
            </div>`).join("");
    }
}

function renderRegional(regions) {
    const el = document.getElementById("regional-container");
    if (!el || !regions || !regions.length) return;
    const rows = regions.filter((r) => r.kind === "region").sort((a, b) => (a.intensity ?? 999) - (b.intensity ?? 999));
    const max = Math.max(...rows.map((r) => r.intensity || 0), 100);
    el.innerHTML = rows.map((r) => {
        const colour = indexColour(r.index);
        const mix = Object.entries(r.mix || {}).filter(([, p]) => p >= 5).sort((a, b) => b[1] - a[1]).map(([f, p]) => `${esc(f)} ${esc(p)}%`).join(", ");
        return `<div class="bar-row">
            <div class="bar-label" style="width:150px">${esc(r.name)}</div>
            <div class="bar-track" title="${esc(mix)}"><div class="bar-fill" style="width:${Math.max(((r.intensity || 0) / max) * 100, 0.5)}%;background:${colour}"></div></div>
            <div class="bar-value" style="width:120px">${esc(r.intensity ?? "--")} <span style="font-size:12px;font-weight:normal">g/kWh</span><br><span style="color:${colour}">${esc(r.index || "")}</span></div>
        </div>`;
    }).join("");
    const nations = regions.filter((r) => r.kind === "nation");
    setText("regional-nations", nations.map((n) => `${n.name}: ${n.intensity ?? "--"} g/kWh`).join(" · "));
}

function renderAdvisor(data, insights) {
    const container = document.getElementById("advisor-container");
    if (!container) return;
    const status = insights?.appliance_usage?.status || "AMBER";
    const colour = { GREEN: "#10b981", RED: "#ef4444" }[status] || "#f59e0b";
    const ev = insights?.ev_charging;
    const evText = ev?.window
        ? `The lowest-carbon 4-hour window in the next 24 hours is forecast to be <strong>${timeFmt(ev.window.from)}–${timeFmt(ev.window.to)}</strong> (${timeFmt(ev.window.from, { weekday: "long", hour: undefined, minute: undefined })}), averaging about ${esc(ev.window.avg_intensity)} gCO2/kWh. Set your smart charger to this window.`
        : "No carbon forecast available right now.";
    container.innerHTML = `
        <div class="metric-card" style="border-left-color:${colour}">
            <h2>Good time to run appliances? <span class="pill" style="background:${colour}">${esc(status)}</span></h2>
            <p>${esc(insights?.appliance_usage?.recommendation || "")}</p>
        </div>
        <div class="metric-card theme-brand">
            <h2>EV charging planner</h2>
            <p>${evText}</p>
            <p class="muted">Based on NESO's carbon intensity forecast. Times are in your local time zone.</p>
        </div>`;
}

function insightsFrom(data) {
    // Mirrors api/actionable-insights.json so the page needs one request.
    const i = data.emissions;
    const p = data.price;
    const low = i != null && i < 100;
    const cheap = p != null && p < 50;
    let status = "AMBER";
    let text = "Moderate conditions. Fine to run appliances, but there are better times.";
    if (low || cheap) {
        status = "GREEN";
        text = "Great time to run high-energy appliances. The grid is " + (low ? "running on clean energy." : "cheap right now.");
    } else if ((i != null && i > 200) || (p != null && p > 100)) {
        status = "RED";
        text = "Put off high-energy appliances if you can. " + (i != null && i > 200 ? "Carbon intensity is high." : "Prices are high.");
    }
    return { appliance_usage: { status, recommendation: text }, ev_charging: { window: (data.best_windows || []).find((w) => w.hours === 4) } };
}

function renderHistoric(period) {
    if (!current || !current[period]) return;
    const items = Object.entries(current[period]).map(([source, mw]) => ({ source, mw })).sort((a, b) => b.mw - a.mw);
    const total = items.reduce((s, i) => s + i.mw, 0);
    renderBars("past-bars-container", items, maxSourceScale, total, fuelColours, "GW avg");
}

async function loadGridData() {
    let data;
    try {
        data = await GridLive.loadJSON("data.json");
    } catch (e) {
        console.error(e);
        setText("time-val", "Couldn't load data. Retrying shortly.");
        return;
    }
    current = data;
    const m = data.metrics || {};
    const gen = data.generation || {};
    const total = m.total_generation_mw || 0;

    setText("time-val", data.generated_at ? timeFmt(data.generated_at, { day: "numeric", month: "short" }) : data.updated);
    setText("emi-val", num(data.emissions));
    setText("price-val", num(data.price, 2));
    setText("freq-val", num(data.frequency, 3));
    setText("gen-val", gw(total));
    setText("demand-val", gw(m.total_demand_mw));
    setText("zero-val", num(m.zero_carbon_pc, 1));
    const solarNote = m.solar_mw != null ? `Includes ${gw(m.embedded_wind_mw)} GW of wind and ${gw(m.solar_mw)} GW of solar on local networks.` : "";
    setText("demand-note", solarNote);

    renderRecords(data.records);

    const sorted = Object.entries(gen).map(([source, mw]) => ({ source, mw })).sort((a, b) => b.mw - a.mw);
    maxSourceScale = Math.max(...sorted.map((i) => i.mw), 1);
    const types = Object.entries(groups).map(([source, keys]) => ({ source, mw: keys.reduce((s, k) => s + (gen[k] || 0), 0) })).sort((a, b) => b.mw - a.mw);
    renderBars("type-bars-container", types, Math.max(...types.map((i) => i.mw), 1), total, groupColours);
    renderBars("bars-container", sorted, maxSourceScale, total, fuelColours);

    if (window.Plotly) {
        renderTimeline(data.timeline_24h);
        renderForecast(data.forecast, data.best_windows);
        renderSankey(gen);
        renderScatter(data.scatter_data);
    }
    renderInterconnectors(gen);
    renderRegional(data.regional);
    renderAdvisor(data, insightsFrom(data));

    const active = document.querySelector('.tab-button[data-tab-group="historic"].active');
    renderHistoric(active ? active.dataset.tab : "past_day_average");
}

document.addEventListener("DOMContentLoaded", () => {
    GridLive.initTabs((group, tab) => {
        if (group === "historic") renderHistoric(tab);
        else GridLive.resizePlots(document.querySelector(`[data-tab-panel="${tab}"]`));
    });
    GridLive.autoRefresh(5 * 60, loadGridData);
});
