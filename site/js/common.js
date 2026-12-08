// Shared helpers for every page. Values from data.json and canada.json originate in third-party feeds,
// so anything that isn't a number we computed goes through esc() before it reaches innerHTML.

const GridLive = (() => {
    const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

    const num = (v, digits = 0) => (typeof v === "number" && isFinite(v) ? v.toFixed(digits) : "--");
    const gw = (mw, digits = 1) => (typeof mw === "number" ? (mw / 1000).toFixed(digits) : "--");

    const setText = (id, text) => {
        const el = document.getElementById(id);
        if (el) el.textContent = text;
    };

    const timeFmt = (iso, opts) => {
        if (!iso) return "--";
        const d = new Date(iso);
        if (isNaN(d)) return "--";
        return d.toLocaleString("en-GB", { hour: "2-digit", minute: "2-digit", ...opts });
    };

    const ago = (iso) => {
        const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
        if (!isFinite(mins)) return "";
        if (mins < 1) return "just now";
        if (mins < 90) return `${mins} min ago`;
        return `${Math.round(mins / 60)} h ago`;
    };

    const plotLayout = (extra = {}) => ({
        margin: { l: 50, r: 20, t: 20, b: 40 },
        paper_bgcolor: "rgba(0,0,0,0)",
        plot_bgcolor: "rgba(0,0,0,0)",
        font: { family: "system-ui, -apple-system, Segoe UI, Roboto, sans-serif", size: 12 },
        hovermode: "x unified",
        ...extra,
    });
    const plotConfig = { responsive: true, displaylogo: false, modeBarButtonsToRemove: ["lasso2d", "select2d"] };

    const fuelColours = {
        wind: "#0b5c19", gas: "#b01212", coal: "#000000", nuclear: "#eb7113", biomass: "#609623",
        solar: "#e6b800", hydro: "#2a9d8f", pumped: "#023e8a", storage: "#023e8a", oil: "#6b2d2d", other: "#555555",
        int_france: "#2b60a3", int_ireland: "#3b82f6", int_netherlands: "#60a5fa", int_belgium: "#1d4ed8",
        int_norway: "#1e3a8a", int_denmark: "#1e40af",
    };

    const indexColour = (index) => ({
        "very low": "#0b8a3e", low: "#10b981", moderate: "#f59e0b", high: "#ef4444", "very high": "#991b1b",
    }[String(index || "").toLowerCase()] || "#64748b");

    // Tabs: <button class="tab-button" data-tab-group="g" data-tab="id"> switches <div data-tab-panel="id" data-tab-group="g">.
    const initTabs = (onSwitch) => {
        document.querySelectorAll(".tab-button[data-tab]").forEach((btn) => {
            btn.addEventListener("click", () => {
                const group = btn.dataset.tabGroup;
                document.querySelectorAll(`.tab-button[data-tab-group="${group}"]`).forEach((b) => {
                    b.classList.toggle("active", b === btn);
                    b.setAttribute("aria-selected", b === btn ? "true" : "false");
                });
                document.querySelectorAll(`[data-tab-panel][data-tab-group="${group}"]`).forEach((p) => {
                    p.hidden = p.dataset.tabPanel !== btn.dataset.tab;
                });
                if (onSwitch) onSwitch(group, btn.dataset.tab);
            });
        });
    };

    // Plotly can't size a chart inside a hidden panel, so redraw charts when their tab is shown.
    const resizePlots = (panel) => {
        if (!window.Plotly || !panel) return;
        panel.querySelectorAll(".js-plotly-plot").forEach((el) => Plotly.Plots.resize(el));
    };

    const loadJSON = async (path) => {
        const res = await fetch(`${path}?t=${Date.now()}`, { cache: "no-store" });
        if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
        return res.json();
    };

    // Re-fetch every `seconds`, with a visible countdown in #countdown-val.
    const autoRefresh = (seconds, load) => {
        let left = seconds;
        const show = () => {
            const m = Math.floor(left / 60);
            const s = left % 60;
            setText("countdown-val", `${m}:${s < 10 ? "0" : ""}${s}`);
        };
        load();
        show();
        setInterval(() => {
            left -= 1;
            if (left <= 0) {
                load();
                left = seconds;
            }
            show();
        }, 1000);
    };

    return { esc, num, gw, setText, timeFmt, ago, plotLayout, plotConfig, fuelColours, indexColour, initTabs, resizePlots, loadJSON, autoRefresh };
})();
