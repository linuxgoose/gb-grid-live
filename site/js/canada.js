// Canada page. Reads canada.json (written by `fetch_data.py --only canada` every 15 minutes).

(() => {
    const { esc, num, gw, setText, timeFmt, ago, plotLayout, plotConfig, fuelColours } = GridLive;
    const provinceColours = { ON: "#2563eb", QC: "#0b8a3e", AB: "#b45309" };
    const fuelOrder = ["nuclear", "hydro", "wind", "solar", "biomass", "gas", "coal", "oil", "other", "storage"];
    const label = (f) => f.charAt(0).toUpperCase() + f.slice(1);
    let data = null;
    let selected = "ON";

    function provinceCard(p) {
        const mix = Object.entries(p.mix || {}).filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1]);
        const total = p.generation_mw || 1;
        const bars = mix.map(([f, v]) => {
            const colour = fuelColours[f] || "#777";
            return `<div class="bar-row bar-row-compact">
                <div class="bar-label" style="color:${colour}">${esc(label(f))}</div>
                <div class="bar-track"><div class="bar-fill" style="width:${Math.max((v / total) * 100, 0.5)}%;background:${colour}"></div></div>
                <div class="bar-value">${gw(v, 2)} GW<br><span style="color:${colour}">${((v / total) * 100).toFixed(1)}%</span></div>
            </div>`;
        }).join("");
        const interchange = p.interchange && Object.keys(p.interchange).length
            ? `<p class="muted">Interchange: ${Object.entries(p.interchange).map(([k, v]) => `${esc(k)} ${v > 0 ? "+" : ""}${esc(v)} MW`).join(" · ")} (positive is exporting from Alberta)</p>`
            : "";
        const stale = p.stale ? `<span class="pill" style="background:#ef4444">Data delayed</span>` : "";
        return `<article class="province-card" style="border-top-color:${provinceColours[p.code] || "#64748b"}">
            <h2>${esc(p.name)} ${stale}</h2>
            <p class="muted">${esc(p.operator)} · ${esc(p.interval)} · as of ${timeFmt(p.as_of, { day: "numeric", month: "short" })} (${esc(ago(p.as_of))})</p>
            <div class="mini-metrics">
                <div><span>Generation</span><strong>${gw(p.generation_mw)} GW</strong></div>
                <div><span>Demand</span><strong>${gw(p.demand_mw)} GW</strong></div>
                <div><span>Zero carbon</span><strong>${num(p.zero_carbon_pc, 1)}%</strong></div>
                <div><span>Est. intensity</span><strong>${num(p.intensity)} g/kWh</strong></div>
            </div>
            <div class="bars-container">${bars}</div>
            ${interchange}
            <p class="muted"><a href="${esc(p.source)}" rel="noopener" target="_blank">Source: ${esc(p.operator)}</a>${p.licence ? ` · ${esc(p.licence)}` : ""}</p>
        </article>`;
    }

    function renderHistory() {
        const hist = data.history || {};
        const traces = Object.entries(hist).filter(([, pts]) => pts.length).map(([code, pts]) => ({
            x: pts.map((p) => p.time),
            y: pts.map((p) => p.intensity),
            name: (data.provinces.find((p) => p.code === code) || {}).name || code,
            type: "scatter",
            mode: pts.length > 1 ? "lines+markers" : "markers",
            line: { color: provinceColours[code], width: 2, shape: "hv" },
            marker: { size: 5 },
            hovertemplate: "%{y} g/kWh",
        }));
        if (traces.length) {
            Plotly.react("history-container", traces, plotLayout({ yaxis: { title: "gCO2e/kWh (est.)", rangemode: "tozero" }, legend: { orientation: "h", y: -0.2 } }), plotConfig);
        }
    }

    function renderMixHistory() {
        const pts = (data.history || {})[selected] || [];
        const el = document.getElementById("mix-history-container");
        if (!pts.length) {
            el.innerHTML = "<p class=\"muted\">No history yet for this province.</p>";
            return;
        }
        el.innerHTML = "";
        const fuels = fuelOrder.filter((f) => pts.some((p) => (p.mix || {})[f] > 0));
        const traces = fuels.map((f) => ({
            x: pts.map((p) => p.time),
            y: pts.map((p) => Math.max((p.mix || {})[f] || 0, 0) / 1000),
            name: label(f),
            type: "scatter",
            mode: "lines",
            stackgroup: "mix",
            line: { width: 0.5, color: fuelColours[f], shape: "hv" },
            hovertemplate: "%{y:.2f} GW",
        }));
        Plotly.react(el, traces, plotLayout({ yaxis: { title: "GW" }, legend: { orientation: "h", y: -0.2 } }), plotConfig);
    }

    function renderTabs() {
        const tabs = document.getElementById("history-tabs");
        if (tabs.childElementCount) return;
        data.provinces.forEach((p) => {
            const b = document.createElement("button");
            b.className = "tab-button" + (p.code === selected ? " active" : "");
            b.setAttribute("role", "tab");
            b.textContent = p.name;
            b.addEventListener("click", () => {
                selected = p.code;
                tabs.querySelectorAll("button").forEach((x) => x.classList.toggle("active", x === b));
                renderMixHistory();
            });
            tabs.appendChild(b);
        });
    }

    async function load() {
        try {
            data = await GridLive.loadJSON("canada.json");
        } catch (e) {
            console.error(e);
            setText("time-val", "Couldn't load data. Retrying shortly.");
            return;
        }
        const t = data.totals || {};
        setText("time-val", timeFmt(data.generated_at, { day: "numeric", month: "short" }));
        setText("ca-zero", num(t.zero_carbon_pc, 1));
        setText("ca-gen", gw(t.generation_mw));
        setText("ca-demand", gw(t.demand_mw));
        setText("ca-emi", num(t.intensity));
        document.getElementById("province-cards").innerHTML = (data.provinces || []).map(provinceCard).join("");
        setText("not-published", (data.not_published || []).join(", "));
        const f = (data.emission_factors || {}).values || {};
        setText("factors", Object.entries(f).filter(([k]) => k !== "storage").map(([k, v]) => `${k} ${v}`).join(", ") + " gCO2e/kWh");
        if (window.Plotly) {
            renderTabs();
            renderHistory();
            renderMixHistory();
        }
    }

    document.addEventListener("DOMContentLoaded", () => GridLive.autoRefresh(15 * 60, load));
})();
