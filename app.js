document.addEventListener("DOMContentLoaded", async () => {
    try {
        const response = await fetch("data.json");
        if (!response.ok) throw new Error("Failed to fetch data");
        const data = await response.json();

        // Key updates
        document.getElementById("time-val").innerText = data.updated;
        document.getElementById("emi-val").innerText = data.emissions;
        document.getElementById("price-val").innerText = data.price;
        
        let totalGenMW = data.metrics.total_generation_mw;
        let totalDemMW = data.metrics.total_demand_mw || totalGenMW; 
        
        document.getElementById("gen-val").innerText = (totalGenMW / 1000).toFixed(1);
        document.getElementById("demand-val").innerText = (totalDemMW / 1000).toFixed(1);

        // Chart rendering
        const gen = data.generation;
        let sortedGen = [];
        for (const [key, value] of Object.entries(gen)) {
            sortedGen.push({ source: key, mw: value });
        }
        sortedGen.sort((a, b) => b.mw - a.mw);

        const container = document.getElementById("bars-container");
        container.innerHTML = "";

        const colors = {
            "wind": "#0b5c19",
            "gas": "#b01212",
            "imports": "#2b60a3",
            "nuclear": "#eb7113",
            "biomass": "#609623",
            "solar": "#ffd500",
            "other": "#555555",
            "hydro": "#2a9d8f",
            "pumped": "#023e8a",
            "coal": "#000000"
        };
        
        const maxScale = Math.max(...sortedGen.map(item => item.mw)) || 10000;

        sortedGen.forEach(item => {
            const pc = ((item.mw / totalGenMW) * 100).toFixed(1);
            const gw = (item.mw / 1000).toFixed(2);
            const barWidth = (item.mw / maxScale) * 100;
            const color = colors[item.source] || "#777";

            const row = document.createElement("div");
            row.className = "bar-row";

            let label = item.source.charAt(0).toUpperCase() + item.source.slice(1);

            row.innerHTML = `
                <div class="bar-label" style="color: ${color}">${label}</div>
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

    } catch (e) {
        console.error(e);
        document.getElementById("time-val").innerText = "Error loading data.";
    }
});