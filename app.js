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
            "Renewables": "Clean energy generated from replenishable resources such as wind, solar, and hydro. Regulated by Ofgem, the UK aims to achieve a decarbonized power sector by 2030.",
            "Other sources": "Includes nuclear power and biomass. Nuclear provides stable baseload capacity, while biomass (like Drax) is considered dispatchable renewable generation, although debated.",
            "Interconnectors": "High-voltage submarine cables linking the UK to European grids (France, Norway, Belgium, etc.), allowing for the import and export of electricity to balance supply and demand (Source: National Grid ESO).",
            "Storage": "Pumped hydro storage, acting as a giant battery. Water is pumped uphill during low demand and released to generate power during peak times.",
            "wind": "Onshore and offshore wind farms. The UK is a global leader in offshore wind, with a target of 50GW capacity by 2030 (Source: UK Government Energy Security Strategy).",
            "gas": "Combined Cycle Gas Turbines (CCGT) and Open Cycle (OCGT). Provide flexible dispatchable power. Expected to transition to abated gas (with Carbon Capture) or hydrogen over time.",
            "int_france": "IFA and IFA2 interconnectors connecting the UK and French grids, primarily exchanging nuclear-heavy French power.",
            "int_ireland": "Moyle and EWIC cables connecting to Northern Ireland and the Republic of Ireland.",
            "int_netherlands": "BritNed interconnector to the Netherlands.",
            "int_belgium": "Nemo Link connecting the UK to the Belgian grid.",
            "int_norway": "North Sea Link (NSL), the world's longest subsea interconnector, allowing the UK to tap into Norway's vast hydropower reserves.",
            "int_denmark": "Viking Link to Denmark, primarily exchanging wind power between the two nations.",
            "nuclear": "Baseload power providing constant, zero-carbon electricity. New plants like Hinkley Point C are under construction to replace aging fleets.",
            "biomass": "Burning organic matter, primarily wood pellets. Drax Power Station is a major contributor, though its carbon neutrality is debated by some environmental groups.",
            "solar": "Solar photovoltaics. Rapidly expanding, especially at the grid scale, with targets of 70GW by 2035 (Source: DESNZ).",
            "other": "Miscellaneous generation, often smaller decentralized sources or those not specifically categorized in the BMRS stream.",
            "hydro": "Conventional hydropower generation, primarily located in the Scottish Highlands.",
            "pumped": "Pumped storage hydroelectricity (like Dinorwig). Absorbs excess grid power to pump water up, releasing it to generate power during spikes in demand.",
            "coal": "Unabated coal generation. The UK has successfully phased out coal power, with the last plant (Ratcliffe-on-Soar) closing in 2024 to meet climate commitments."
        };

        const renderBars = (containerId, dataArray, scaleMax, colorMap, defaultColor) => {
            const container = document.getElementById(containerId);
            container.innerHTML = "";
            dataArray.forEach(item => {
                const pc = ((item.mw / totalGenMW) * 100).toFixed(1);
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

        // Render Source Breakdown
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
        renderBars("bars-container", sortedGen, maxSourceScale, sourceColors, "#777");

        window.currentData = data;
        window.sourceColors = sourceColors;
        window.sourceTooltips = sourceTooltips;
        window.maxSourceScale = maxSourceScale;

        // Init the historic breakdown
        if (data.past_day_average) {
            const activeTab = document.querySelector('.tab-button.active');
            const activePeriod = activeTab ? activeTab.getAttribute('onclick').match(/'([^']+)'/)[1] : 'past_day_average';
            window.switchHistoric(activePeriod);
        }

    } catch (e) {
        console.error(e);
        document.getElementById("time-val").innerText = "Error loading data.";
    }
}

document.addEventListener("DOMContentLoaded", () => {
    loadGridData();
    setInterval(loadGridData, 5 * 60 * 1000); // Auto-refresh every 5 minutes
});

// Render Historic ranges Breakdown
window.switchHistoric = function(period) {
    if (!window.currentData || !window.currentData[period]) return;
    
    // Updates UI tabs
    document.querySelectorAll('.tab-button').forEach(btn => {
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