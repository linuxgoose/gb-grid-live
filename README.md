# National Grid Dashboard

A fast, static dashboard providing real-time and historical generation data for the UK National Grid. Inspired by [iamkate.com](https://grid.iamkate.com), with accurate historic aggregation and discrete interconnector flows.

## Features
- **Real-Time Data**: Live breakdown of the current GB electricity generation mix.
- **Key Metrics**: Quick stats for Zero Carbon generation, Carbon Intensity, Grid Cost, Frequency, Grid Demand, and Grid Generation.
- **Visualisations**: High-level and detailed generation pie/doughnut charts, a Sankey diagram showing energy flow, and a continuous 7-day Carbon vs Cost line chart.
- **Historic Averages**: Easy switching between 24h, Week, and Month historic generation averages.
- **Interconnectors**: Deep dive into individual interconnector "Health" showing specific current import/export levels.

## Architecture

This project is designed to be extremely lightweight, utilizing a headless static architecture.
- **Frontend**: Vanilla HTML (`index.html`), CSS (`style.css`), JavaScript (`app.js`), driven by [Plotly.js](https://plotly.com/javascript/) for interactive charts and graphs.
- **Data aggregation**: A Python script (`fetch_data.py`) queries the Elexon BMRS, National Energy System Operator (NESO) carbon intensity, and generation pricing APIs. It aggregates and buckets the feeds into accurate snapshot figures and computes historical averages (24h, Week, Month) saving them to `data.json`.

## Local Development

1. Start a local Python server to avoid CORS issues:
   ```bash
   python3 -m http.server 8080
   ```
2. In a separate terminal, fetch the initial data payload:
   ```bash
   python3 fetch_data.py
   ```
3. Open http://localhost:8080 in your browser.

## Deployment Setup (Ubuntu + Caddy)

This dashboard is designed to be hosted via a git-pull deployment methodology rather than regenerating locally.

### 1. Server Configuration (Caddy)

If you are using `xcaddy` / Caddy Server, configure your `Caddyfile` for the static website:

```caddyfile
grid.example.co.uk {
    root * /opt/gb-grid-live
    file_server
}
```
Reload Caddy:
```bash
sudo caddy reload --config /etc/caddy/Caddyfile
```

### 2. Update Automation (Cron)

Set up a cron job on the Ubuntu server so that fresh grid data is downloaded every 5 minutes.

```bash
crontab -e
```
Add the following line (adjusting paths to match your deployment directory):

```cron
*/5 * * * * cd /opt/gb-grid-live && python3 fetch_data.py > /dev/null 2>&1
```

### 3. GitHub Actions Continuous Deployment

The `.github/workflows/deploy.yml` action will securely connect to the server and pull the latest UI code via Git over SSH whenever a change is merged into `main`.

On your **GitHub Repository Settings > Secrets and variables > Actions**, add the following Repository Secrets:
- `SERVER_HOST`: The IP or domain of your Ubuntu server.
- `SERVER_USERNAME`: The user to SSH as (e.g., `ubuntu`).
- `SERVER_SSH_KEY`: The private Ed25519 or RSA SSH key to authenticate.
