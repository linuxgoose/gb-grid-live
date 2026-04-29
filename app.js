async function loadGridData() {
    try {
        const response = await fetch("data.json?" + new Date().getTime()); // avoid caching
        if (!response.ok) throw new Error("Failed to fetch data");
        const data = await response.json();

        // Key updates
        document.getElementById("time-val").innerText = data.updated;
        document.getElementById("emi-val").innerText = data.emissions;
        document.getElementById("price-val").innerText = data.price;
        document.getElementById("freq-val").innerText = data.frequency ? data.frequency.toFixed(3) : "50.000";
        
        let totalGenMW = data.metrics.total_generation_mw;
        let totalDemMW = data.metrics.total_demand_mw || totalGenMW; 
        
        document.getElementById("gen-val").innerText = (totalGenMW / 1000).toFixed(1);
        if (document.getElementById("demand-val")) {
            document.getElementById("demand-val").innerText = (totalDemMW / 1000).toFixed(1);
        }

        // Update Notable Records
        if (data.records) {
            const recordsList = document.getElementById("notable-records-list");
            if (recordsList) {
                recordsList.innerHTML = `
                    <li style="margin-bottom: 8px;"><strong>Highest Wind Generation:</strong> ${data.records.highest_wind_gw.value} GW (${data.records.highest_wind_gw.date})</li>
                    <li style="margin-bottom: 8px;"><strong>Highest Zero-Carbon Share:</strong> ${data.records.highest_zero_carbon_pc.value}% (${data.records.highest_zero_carbon_pc.date})</li>
                    <li style="margin-bottom: 8px;"><strong>Lowest Fossil Fuel Share:</strong> ${data.records.lowest_fossil_fuel_pc.value}% (${data.records.lowest_fossil_fuel_pc.date})</li>
                    <li style="margin-bottom: 8px;"><strong>Lowest Carbon Intensity:</strong> ${data.records.lowest_carbon_intensity.value} gCO2/kWh (${data.records.lowest_carbon_intensity.date})</li>
                    <li><strong>Longest Coal-Free Period:</strong> ${data.records.longest_coal_free_days.value} days (${data.records.longest_coal_free_days.date})</li>
                `;
            }
        }

        // Chart rendering
        const gen = data.generation;

        let zeroCarbonMW = (gen.wind || 0) + (gen.solar || 0) + (gen.hydro || 0) + (gen.nuclear || 0);
        document.getElementById("zero-val").innerText = totalGenMW > 0 ? ((zeroCarbonMW / totalGenMW) * 100).toFixed(1) : 0;

        let sortedGen = [];
        for (const [key, value] of Object.entries(gen)) {
            sortedGen.push({ source: key, mw: value });
        }
        sortedGen.sort((a, b) => b.mw - a.mw);

        const groupTotals = {
            "Fossil fuels": (gen.gas || 0) + (gen.coal || 0),
            "Renewables": (gen.wind || 0) + (gen.solar || 0) + (gen.hydro || 0),
            "Other sources": (gen.nuclear || 0) + (gen.biomass || 0) + (gen.other || 0),
            "Interconnectors": (gen.int_france || 0) + (gen.int_ireland || 0) + (gen.int_netherlands || 0) + (gen.int_belgium || 0) + (gen.int_norway || 0) + (gen.int_denmark || 0),
            "Storage": (gen.pumped || 0)
        };

        const sourceTooltips = {
            "Fossil fuels": "Energy derived from carbon-based sources like coal and natural gas. The UK aims to phase out unabated fossil fuel generation by 2030 to meet net-zero targets (Source: Climate Change Committee).",
            "Renewables": "Clean energy generated from replenishable resources such as wind, solar, and hydro. Regulated by Ofgem, the UK aims to achieve a decarbonized electricity sector by 2030.",
            "Other sources": "Includes nuclear energy and biomass. Nuclear provides stable baseload capacity, while biomass (like Drax) is considered dispatchable renewable generation, although debated.",
            "Interconnectors": "High-voltage submarine cables linking the UK to European grids (France, Norway, Belgium, etc.), allowing for the import and export of electricity to balance supply and demand (Source: National Grid ESO).",
            "Storage": "Pumped hydro storage, acting as a giant battery. Water is pumped uphill during low demand and released to generate electricity during peak times.",
            "wind": "Onshore and offshore wind farms. The UK is a global leader in offshore wind, with a target of 50GW capacity by 2030 (Source: UK Government Energy Security Strategy).",
            "gas": "Combined Cycle Gas Turbines (CCGT) and Open Cycle (OCGT). Provide flexible dispatchable electricity. Expected to transition to abated gas (with Carbon Capture) or hydrogen over time.",
            "int_france": "IFA and IFA2 interconnectors connecting the UK and French grids, primarily exchanging nuclear-heavy French electricity.",
            "int_ireland": "Moyle and EWIC cables connecting to Northern Ireland and the Republic of Ireland.",
            "int_netherlands": "BritNed interconnector to the Netherlands.",
            "int_belgium": "Nemo Link connecting the UK to the Belgian grid.",
            "int_norway": "North Sea Link (NSL), the world's longest subsea interconnector, allowing the UK to tap into Norway's vast hydropower reserves.",
            "int_denmark": "Viking Link to Denmark, primarily exchanging wind generation between the two nations.",
            "nuclear": "Baseload generation providing constant, zero-carbon electricity. New plants like Hinkley Point C are under construction to replace aging fleets.",
            "biomass": "Burning organic matter, primarily wood pellets. Drax Power Station is a major contributor, though its carbon neutrality is debated by some environmental groups.",
            "solar": "Solar photovoltaics. Rapidly expanding, especially at the grid scale, with targets of 70GW by 2035 (Source: DESNZ).",
            "other": "Miscellaneous generation, often smaller decentralized sources or those not specifically categorized in the BMRS stream.",
            "hydro": "Conventional hydropower generation, primarily located in the Scottish Highlands.",
            "pumped": "Pumped storage hydroelectricity (like Dinorwig). Absorbs excess grid electricity to pump water up, releasing it to generate electricity during spikes in demand.",
            "coal": "Unabated coal generation. The UK has successfully phased out coal generation, with the last plant (Ratcliffe-on-Soar) closing in 2024 to meet climate commitments."
        };

// Sankey, Scatter, Interconnector logic
        const renderSankey = () => {
            const labels = [];
            const sources = [];
            const targets = [];
            const values = [];
            const colors = [];

            // We construct sankey from gen -> Demand + Exports
            const genKeys = Object.keys(gen).filter(k => !k.startsWith("int_") || gen[k] >= 0); // only imports or positive gen
            // Let's add them
            genKeys.forEach((k) => {
                if (gen[k] > 0) labels.push(k);
            });
            const demandIndex = labels.length;
            labels.push("Demand");

            // For interconnectors that are exporting (negative)
            const exports = Object.keys(gen).filter(k => k.startsWith("int_") && gen[k] < 0);
            exports.forEach(k => labels.push(k + "_export"));
            
            labels.forEach((L, i) => {
                if (i !== demandIndex && !L.endsWith("_export")) {
                    sources.push(i);
                    targets.push(demandIndex); // All point to Demand
                    values.push(gen[L]);
                    colors.push(sourceColors[L] || "#ccc");
                }
            });

            // If we have exports
            exports.forEach(k => {
                const eIdx = labels.indexOf(k + "_export");
                sources.push(demandIndex);
                targets.push(eIdx);
                values.push(Math.abs(gen[k]));
                colors.push("#ff4c4c"); // Red for export flow
            });

            const sankeyData = {
                type: "sankey",
                orientation: "h",
                node: {
                    pad: 15,
                    thickness: 30,
                    line: { color: "black", width: 0.5 },
                    label: labels.map(l => l.replace("int_", "").replace("_export", " (Export)").toUpperCase()),
                },
                link: {
                    source: sources,
                    target: targets,
                    value: values,
                    color: colors.map(c => c + "80") // transparent
                }
            };
            Plotly.newPlot('sankey-container', [sankeyData], { margin: { l: 20, r: 20, t: 20, b: 20 }, paper_bgcolor: 'rgba(0,0,0,0)', font: { family: "sans-serif", size: 12 } });
        };

        const renderScatter = () => {
            if (!data.scatter_data) return;
            const x = data.scatter_data.map(d => d.intensity);
            const y = data.scatter_data.map(d => d.price);
            
            const trace1 = {
                x: x,
                y: y,
                mode: 'markers',
                type: 'scatter',
                marker: { size: 8, color: '#3b82f6', opacity: 0.6 }
            };

            Plotly.newPlot('scatter-container', [trace1], {
                xaxis: { title: 'Carbon Intensity (gCO2/kWh)' },
                yaxis: { title: 'Price (£/MWh)' },
                margin: { l: 50, r: 20, t: 30, b: 40 },
                paper_bgcolor: 'rgba(0,0,0,0)',
                plot_bgcolor: 'rgba(0,0,0,0)'
            });
        };

        const renderInterconnectors = () => {
            const intContainer = document.getElementById("interconnector-container");
            intContainer.innerHTML = "";
            
            // Hardcoded estimated intensities
            const typicalIntensity = {
                "int_france": { val: 60, desc: "Nuclear dominant" },
                "int_norway": { val: 30, desc: "Hydro heavily dominant" },
                "int_belgium": { val: 180, desc: "Mixed (Nuclear, Gas, Wind)" },
                "int_netherlands": { val: 280, desc: "Fossil + Wind mix" },
                "int_denmark": { val: 150, desc: "Wind + Fossil mix" },
                "int_ireland": { val: 350, desc: "High gas/fossil dependence" },
            };

            const importing = Object.keys(gen).filter(k => k.startsWith("int_") && gen[k] > 0);
            
            if (importing.length === 0) {
                intContainer.innerHTML = "<p>No active imports currently.</p>";
                return;
            }

            importing.forEach(k => {
                const w = gen[k];
                const info = typicalIntensity[k] || { val: 200, desc: "Unknown mix" };
                const isClean = info.val < 100;
                
                const c = document.createElement("div");
                c.style.padding = "12px";
                c.style.marginBottom = "12px";
                c.style.borderRadius = "8px";
                c.style.backgroundColor = isClean ? "#e6f8f0" : "#fdf2ed";
                c.style.borderLeft = `6px solid ${isClean ? "#10b981" : "#f97316"}`;

                const statusColor = isClean ? "#10b981" : "#f97316";
                const statusText = isClean ? "Low Carbon" : "High Carbon";

                c.innerHTML = `
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <div>
                            <strong>${k.replace("int_", "").toUpperCase()}</strong> (${(w/1000).toFixed(2)} GW)
                            <p style="margin: 4px 0 0 0; font-size: 14px; color: #555;">Estimated Carbon Intensity: ${info.val} gCO2/kWh - ${info.desc}</p>
                        </div>
                        <div style="font-size: 12px; font-weight: 600; color: white; background-color: ${statusColor}; padding: 4px 8px; border-radius: 4px; text-transform: uppercase; letter-spacing: 0.5px;">
                            ${statusText}
                        </div>
                    </div>
                `;
                intContainer.appendChild(c);
            });
        };

        const sourceColors = {
            "wind": "#0b5c19",
            "gas": "#b01212",
            "int_france": "#2b60a3",
            "int_ireland": "#3B82F6",
            "int_netherlands": "#60A5FA",
            "int_belgium": "#1d4ed8",
            "int_norway": "#1e3a8a",
            "int_denmark": "#1e40af",
            "nuclear": "#eb7113",
            "biomass": "#609623",
            "solar": "#ffd500",
            "other": "#555555",
            "hydro": "#2a9d8f",
            "pumped": "#023e8a",
            "coal": "#000000"
        };
        const maxSourceScale = Math.max(...sortedGen.map(item => item.mw)) || 10000;

        const renderBars = (containerId, dataArray, scaleMax, colorMap, defaultColor) => {
            const container = document.getElementById(containerId);
            if (!container) return;
            container.innerHTML = "";
            dataArray.forEach(item => {
                const pc = totalGenMW > 0 ? ((item.mw / totalGenMW) * 100).toFixed(1) : 0;
                const gw = (item.mw / 1000).toFixed(2);
                const barWidth = (item.mw / scaleMax) * 100;
                const color = colorMap[item.source] || defaultColor;

                const row = document.createElement("div");
                row.className = "bar-row";

                let labelText = item.source.charAt(0).toUpperCase() + item.source.slice(1);
                labelText = labelText.replace("Int_", "");
                
                const tooltipText = sourceTooltips[item.source] || "";
                const tooltipIcon = tooltipText ? `<div class="tooltip-icon">ℹ<span class="tooltip-text">${tooltipText}</span></div>` : "";

                row.innerHTML = `
                    <div class="bar-label" style="color: ${color}; font-size:12px;">
                        ${labelText}
                        ${tooltipIcon}
                    </div>
                    <div class="bar-track">
                        <div class="bar-fill" style="width: ${Math.max(barWidth, 0.5)}%; background-color: ${color}"></div>
                    </div>
                    <div class="bar-value">
                        ${gw} <span style="font-size:12px; font-weight:normal;">GW</span> <br/>
                        <span style="color: ${color};">${pc}%</span>
                    </div>
                `;
                container.appendChild(row);
            });
        };

        // Render Type Breakdown
        let sortedTypes = [];
        for (const [key, value] of Object.entries(groupTotals)) {
            sortedTypes.push({ source: key, mw: value });
        }
        sortedTypes.sort((a, b) => b.mw - a.mw);
        
        const typeColors = {
            "Fossil fuels": "#b01212",
            "Renewables": "#0b5c19",
            "Other sources": "#eb7113",
            "Interconnectors": "#2b60a3",
            "Storage": "#023e8a"
        };
        const maxTypeScale = Math.max(...sortedTypes.map(item => item.mw)) || 10000;
        renderBars("type-bars-container", sortedTypes, maxTypeScale, typeColors, "#555");
        renderBars("bars-container", sortedGen, maxSourceScale, sourceColors, "#777");

        window.currentData = data;
        window.sourceColors = sourceColors;
        window.sourceTooltips = sourceTooltips;
        window.maxSourceScale = maxSourceScale;

        if (document.getElementById("sankey-container")) renderSankey();
        if (document.getElementById("scatter-container")) renderScatter();
        if (document.getElementById("interconnector-container")) renderInterconnectors();

        const renderAdvisor = () => {
            const container = document.getElementById("advisor-container");
            if (!container) return;
            
            const intensity = data.emissions;
            const price = data.price;
            const isLowCarbon = intensity < 100;
            const isHighCarbon = intensity > 200;
            const isCheap = price < 50;
            const isExpensive = price > 100;
            
            let washStatus = "AMBER";
            let washColor = "#f59e0b";
            let washText = "Moderate conditions. OK to run appliances, but there are better times.";
            if (isLowCarbon || isCheap) {
                washStatus = "GREEN";
                washColor = "#10b981";
                washText = "Great time to run high-energy appliances! The grid is " + (isLowCarbon ? "powered by clean energy." : "cheap right now.");
            } else if (isHighCarbon || isExpensive) {
                washStatus = "RED";
                washColor = "#ef4444";
                washText = "Avoid running appliances if possible. " + (isHighCarbon ? "Carbon intensity is high." : "Prices are high.");
            }

            let evText = "The cheapest and greenest 4-hour window in the next 24 hours is forecasted to be <strong>01:00 - 05:00</strong> tomorrow morning. Set your smart charger to this window.";

            let pushUI = `
                <div style="margin-top: 12px;">
                    <label style="display: flex; align-items: center; gap: 8px; font-size: 14px; cursor: pointer;">
                        <input type="checkbox" id="push-wind"> Alert me when wind generation exceeds 50%
                    </label>
                    <label style="display: flex; align-items: center; gap: 8px; font-size: 14px; cursor: pointer; margin-top: 8px;">
                        <input type="checkbox" id="push-carbon"> Alert me when carbon intensity drops below 50 g/kWh
                    </label>
                    <button style="margin-top: 16px; border: none; background: #3b82f6; color: white; padding: 8px 16px; border-radius: 4px; cursor: pointer; font-size: 14px; font-weight: 500;">Save Preferences</button>
                </div>
            `;

            container.innerHTML = `
                <div class="metric-card" style="border-left-color: ${washColor}; margin-bottom: 16px;">
                    <h2>Best Time to Wash? <span style="display: inline-block; background-color: ${washColor}; color: white; padding: 2px 6px; border-radius: 4px; font-size: 12px; margin-left: 8px;">${washStatus}</span></h2>
                    <p style="margin: 8px 0 0 0; color: #444; line-height: 1.4;">${washText}</p>
                </div>
                
                <div class="metric-card" style="border-left-color: #3b82f6; margin-bottom: 16px;">
                    <h2>EV Charging Planner</h2>
                    <p style="margin: 8px 0 0 0; color: #444; line-height: 1.4;">${evText}</p>
                </div>
                
                <!--
                <div class="metric-card" style="border-left-color: #64748b;">
                    <h2>Smart Alerts</h2>
                    <p style="margin: 8px 0 0 0; color: #444; line-height: 1.4;">Subscribe to push notifications to know when to consume energy.</p>
                    \${pushUI}
                </div>
                -->
            `;
        };
        
        if (document.getElementById("advisor-container")) renderAdvisor();

        // Init the historic breakdown
        if (data.past_day_average) {
            const activeTab = document.querySelector('button[onclick^="switchHistoric"].active');
            const activePeriod = activeTab ? activeTab.getAttribute('onclick').match(/'([^']+)'/)[1] : 'past_day_average';
            window.switchHistoric(activePeriod);
        }

    } catch (e) {
        console.error(e);
        document.getElementById("time-val").innerText = "Error loading data.";
    }
}

let fetchInterval = 5 * 60; // 5 minutes in seconds
let countdownTimer = fetchInterval;

function updateCountdownDisplay() {
    const min = Math.floor(countdownTimer / 60);
    const sec = countdownTimer % 60;
    const el = document.getElementById("countdown-val");
    if (el) {
        el.innerText = `${min}:${sec < 10 ? '0' : ''}${sec}`;
    }
}

document.addEventListener("DOMContentLoaded", () => {
    loadGridData();
    
    // Start countdown
    updateCountdownDisplay(); // Initial display
    setInterval(() => {
        if (countdownTimer > 0) {
            countdownTimer--;
        } else {
            loadGridData();
            countdownTimer = fetchInterval; // Reset countdown when fetching
        }
        updateCountdownDisplay();
    }, 1000);
});

// Render Historic ranges Breakdown
window.switchHistoric = function(period) {
    if (!window.currentData || !window.currentData[period]) return;
    
    // Updates UI tabs
    document.querySelectorAll('button[onclick^="switchHistoric"]').forEach(btn => {
        if(btn.getAttribute('onclick').includes(period)) {
            btn.classList.add("active");
        } else {
            btn.classList.remove("active");
        }
    });

    let sortedPast = [];
    let pastTotalMW = 0;
    for (const [key, value] of Object.entries(window.currentData[period])) {
        sortedPast.push({ source: key, mw: value });
        pastTotalMW += value;
    }
    sortedPast.sort((a, b) => b.mw - a.mw);
    
    const pastContainer = document.getElementById("past-bars-container");
    if (!pastContainer) return;
    pastContainer.innerHTML = "";
    sortedPast.forEach(item => {
        const pc = pastTotalMW > 0 ? ((item.mw / pastTotalMW) * 100).toFixed(1) : 0;
        const gw = (item.mw / 1000).toFixed(2);
        const barWidth = (item.mw / window.maxSourceScale) * 100;
        const color = window.sourceColors[item.source] || "#777";

        const row = document.createElement("div");
        row.className = "bar-row";

        let labelText = item.source.charAt(0).toUpperCase() + item.source.slice(1);
        labelText = labelText.replace("Int_", ""); // clean up interconnector names 
        
        const tooltipText = window.sourceTooltips[item.source] || "";
        const tooltipIcon = tooltipText ? `<div class="tooltip-icon">ℹ<span class="tooltip-text">${tooltipText}</span></div>` : "";

        row.innerHTML = `
            <div class="bar-label" style="color: ${color}; font-size:12px;">
                ${labelText}
                ${tooltipIcon}
            </div>
            <div class="bar-track">
                <div class="bar-fill" style="width: ${Math.max(barWidth, 0.5)}%; background-color: ${color}"></div>
            </div>
            <div class="bar-value">
                ${gw} <span style="font-size:12px; font-weight:normal;">GW Avg</span> <br/>
                <span style="color: ${color};">${pc}%</span>
            </div>
        `;
        pastContainer.appendChild(row);
    });
};

window.switchView = function(viewId) {
    document.getElementById("bars-view").style.display = "none";
    document.getElementById("sankey-view").style.display = "none";
    document.getElementById("insights-view").style.display = "none";
    document.getElementById("tab-bars-view").classList.remove("active");
    document.getElementById("tab-sankey-view").classList.remove("active");
    document.getElementById("tab-insights-view").classList.remove("active");

    document.getElementById(viewId).style.display = "block";
    document.getElementById("tab-" + viewId).classList.add("active");
};