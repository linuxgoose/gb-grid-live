import os
import json
import csv
import io
import urllib.request
from datetime import datetime, timedelta, timezone

def fetch_json(url):
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=15) as response:
            return json.loads(response.read().decode())
    except Exception as e:
        print(f"Error fetching {url}: {e}")
        return None

def fetch_csv(url):
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=15) as response:
            return response.read().decode('utf-8')
    except Exception as e:
        print(f"Error fetching {url}: {e}")
        return None

def update_data():
    now = datetime.now(timezone.utc)
    one_day_ago = now - timedelta(days=1)
    
    # 1. Generation Data (Elexon BMRS)
    gen_url = f"https://data.elexon.co.uk/bmrs/api/v1/datasets/FUELINST/stream?publishDateTimeFrom={one_day_ago.strftime('%Y-%m-%dT%H:%M:%SZ')}&publishDateTimeTo={now.strftime('%Y-%m-%dT%H:%M:%SZ')}"
    gen_data = fetch_json(gen_url)
    
    latest_gen = {}
    if gen_data and len(gen_data) > 0:
        # Get the latest entry only
        latest = gen_data[-1]
        for item in reversed(gen_data):
            time = item.get('publishTime') or item.get('startTime') or item.get('settlementDate')
            # Group by fuel type and sum generation
            if time:
                pass # Just simplistic for now, take the very latest unique items by fuelType
        
        # BMRS returns items in a stream, we can just find the latest timestamp
        latest_time = gen_data[-1].get('startTime')
        latest_items = [i for i in gen_data if i.get('startTime') == latest_time]
        
        # Map fuel types
        mapped_gen = {
            "coal": 0, "gas": 0, "nuclear": 0, "wind": 0, "hydro": 0, 
            "pumped": 0, "biomass": 0, "solar": 0, "imports": 0, "other": 0
        }
        
        import_types = ["INTFR", "INTIRL", "INTNED", "INTEW", "INTNEM", "INTIFA2", "INTNSL", "INTELEC", "INTVKL", "INTGRNL"]
        
        for item in latest_items:
            ft = item.get("fuelType")
            gen = int(item.get("generation", 0))
            if ft == "CCGT" or ft == "OCGT":
                mapped_gen["gas"] += gen
            elif ft == "COAL":
                mapped_gen["coal"] += gen
            elif ft == "NUCLEAR":
                mapped_gen["nuclear"] += gen
            elif ft == "WIND":
                mapped_gen["wind"] += gen
            elif ft == "NPSHYD":
                mapped_gen["hydro"] += gen
            elif ft == "PS":
                mapped_gen["pumped"] += gen
            elif ft == "BIOMASS":
                mapped_gen["biomass"] += gen
            elif ft in import_types:
                mapped_gen["imports"] += gen
            else:
                mapped_gen["other"] += gen
                
        latest_gen = mapped_gen

    # 2. Emissions (Carbon Intensity)
    emi_url = "https://api.carbonintensity.org.uk/intensity"
    emi_data = fetch_json(emi_url)
    latest_emi = 0
    if emi_data and "data" in emi_data and len(emi_data["data"]) > 0:
        latest_emi = emi_data["data"][0]["intensity"]["actual"] or emi_data["data"][0]["intensity"]["forecast"]

    # 3. Price (Elexon Pricing)
    price_url = f"https://data.elexon.co.uk/bmrs/api/v1/balancing/pricing/market-index?from={one_day_ago.strftime('%Y-%m-%dT%H:%M:%SZ')}&to={now.strftime('%Y-%m-%dT%H:%M:%SZ')}&dataProviders=APXMIDP"
    price_data = fetch_json(price_url)
    latest_price = 0
    if price_data and "data" in price_data and len(price_data["data"]) > 0:
        latest_price = price_data["data"][-1].get("price", 0)

    # 4. Embedded Wind/Solar (NESO CSV)
    demand_url = "https://api.neso.energy/dataset/7a12172a-939c-404c-b581-a6128b74f588/resource/177f6fa4-ae49-4182-81ea-0c6b35f26ca6/download/demanddataupdate.csv"
    demand_csv = fetch_csv(demand_url)
    latest_demand = {"embedded_wind": 0, "embedded_solar": 0, "demand": 0}
    if demand_csv:
        reader = csv.DictReader(io.StringIO(demand_csv))
        rows = list(reader)
        if len(rows) > 0:
            last_row = rows[-1]
            try:
                latest_demand["embedded_wind"] = int(last_row.get("EMBEDDED_WIND_GENERATION", 0))
                latest_demand["embedded_solar"] = int(last_row.get("EMBEDDED_SOLAR_GENERATION", 0))
                latest_demand["demand"] = int(last_row.get("ND", 0)) # National Demand
            except ValueError:
                pass
                
    # Add embedded to generation metrics
    latest_gen["wind"] += latest_demand["embedded_wind"]
    latest_gen["solar"] += latest_demand["embedded_solar"]
    
    total_generation = sum(latest_gen.values())
    total_demand = latest_demand["demand"]

    data = {
        "updated": now.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "generation": latest_gen,
        "emissions": latest_emi,
        "price": latest_price,
        "metrics": {
            "total_generation_mw": total_generation,
            "total_demand_mw": total_demand
        }
    }
    
    with open("data.json", "w") as f:
        json.dump(data, f, indent=2)

if __name__ == "__main__":
    update_data()
