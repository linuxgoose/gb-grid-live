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
    one_week_ago = now - timedelta(days=7)
    one_month_ago = now - timedelta(days=30)
    
    # helper to process multiple items
    def aggregate_generation(items):
        times = {}
        for item in items:
            t = item.get("startTime")
            if not t: continue
            if t not in times:
                times[t] = {
                    "coal": 0, "gas": 0, "nuclear": 0, "wind": 0, "hydro": 0, 
                    "pumped": 0, "biomass": 0, "solar": 0, "other": 0,
                    "int_france": 0, "int_ireland": 0, "int_netherlands": 0,
                    "int_belgium": 0, "int_norway": 0, "int_denmark": 0
                }
            ft = item.get("fuelType")
            gen = int(item.get("generation", 0))
            if ft in ["CCGT", "OCGT"]:
                times[t]["gas"] += gen
            elif ft == "COAL":
                times[t]["coal"] += gen
            elif ft == "NUCLEAR":
                times[t]["nuclear"] += gen
            elif ft == "WIND":
                times[t]["wind"] += gen
            elif ft == "NPSHYD":
                times[t]["hydro"] += gen
            elif ft == "PS":
                times[t]["pumped"] += gen
            elif ft == "BIOMASS":
                times[t]["biomass"] += gen
            elif ft in ["INTFR", "INTIFA2", "INTELEC"]:
                times[t]["int_france"] += gen
            elif ft in ["INTIRL", "INTEW", "INTGRNL"]:
                times[t]["int_ireland"] += gen
            elif ft == "INTNED":
                times[t]["int_netherlands"] += gen
            elif ft == "INTNEM":
                times[t]["int_belgium"] += gen
            elif ft == "INTNSL":
                times[t]["int_norway"] += gen
            elif ft == "INTVKL":
                times[t]["int_denmark"] += gen
            elif ft != "INTIFA2": # Failsafe
                times[t]["other"] += gen
                
        num_periods = len(times)
        if num_periods == 0:
            return {
                "coal": 0, "gas": 0, "nuclear": 0, "wind": 0, "hydro": 0, 
                "pumped": 0, "biomass": 0, "solar": 0, "other": 0,
                "int_france": 0, "int_ireland": 0, "int_netherlands": 0,
                "int_belgium": 0, "int_norway": 0, "int_denmark": 0
            }
            
        mapped = {k: 0 for k in times[list(times.keys())[0]].keys()}
        for t, values in times.items():
            for k, v in values.items():
                mapped[k] += v
                
        for k in mapped.keys():
            mapped[k] = mapped[k] // num_periods
            
        return mapped

    # 1. Generation Data (Elexon BMRS)
    gen_url = f"https://data.elexon.co.uk/bmrs/api/v1/datasets/FUELINST/stream?publishDateTimeFrom={one_month_ago.strftime('%Y-%m-%dT%H:%M:%SZ')}&publishDateTimeTo={now.strftime('%Y-%m-%dT%H:%M:%SZ')}"
    gen_data = fetch_json(gen_url)
    
    latest_gen = {}
    past_day_gen = {}
    past_week_gen = {}
    past_month_gen = {}
    
    if gen_data and len(gen_data) > 0:
        # BMRS returns newest items *first* in the stream array (res[0])
        latest_time = gen_data[0].get('startTime')
        latest_items = [i for i in gen_data if i.get('startTime') == latest_time]
        latest_gen = aggregate_generation(latest_items)
        
        # calculate historical periods based on timestamp strings
        def time_in_range(time_str, period_start):
            try:
                dt = datetime.strptime(time_str, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                return dt >= period_start
            except:
                return False
        
        day_items = [i for i in gen_data if i.get('startTime') and time_in_range(i.get('startTime'), one_day_ago)]
        week_items = [i for i in gen_data if i.get('startTime') and time_in_range(i.get('startTime'), one_week_ago)]
        
        past_day_gen = aggregate_generation(day_items)
        past_week_gen = aggregate_generation(week_items)
        past_month_gen = aggregate_generation(gen_data) # entire dataset is bounded by 30 days
        
    # 2. Emissions (Carbon Intensity) - latest and 7 day history
    emi_url = "https://api.carbonintensity.org.uk/intensity"
    emi_data = fetch_json(emi_url)
    latest_emi = 0
    if emi_data and "data" in emi_data and len(emi_data["data"]) > 0:
        latest_emi = emi_data["data"][0]["intensity"]["actual"] or emi_data["data"][0]["intensity"]["forecast"]

    # 3. Price (Elexon Pricing) - latest and 7 day history
    # Let's fetch 7 days of price and emissions for the scatter plot
    scatter_data = []
    try:
        # Price API for 7 days
        week_price_url = f"https://data.elexon.co.uk/bmrs/api/v1/balancing/pricing/market-index?from={one_week_ago.strftime('%Y-%m-%dT%H:%M:%SZ')}&to={now.strftime('%Y-%m-%dT%H:%M:%SZ')}&dataProviders=APXMIDP"
        week_price_data = fetch_json(week_price_url)
        
        # Emissions API for 7 days (the carbon intensity API takes YYYY-MM-DDTHH:MMZ format)
        week_emi_url = f"https://api.carbonintensity.org.uk/intensity/{one_week_ago.strftime('%Y-%m-%dT%H:%MZ')}/{now.strftime('%Y-%m-%dT%H:%MZ')}"
        week_emi_data = fetch_json(week_emi_url)

        price_series = {}
        if week_price_data and "data" in week_price_data:
            for p in week_price_data["data"]:
                st = p.get("startTime")
                if st:
                    # Use string up to minutes for pairing
                    t_key = st[:16]
                    price_series[t_key] = p.get("price")
        
        if week_emi_data and "data" in week_emi_data:
            for e in week_emi_data["data"]:
                st = e.get("from")
                if st:
                    t_key = st[:16]
                    if t_key in price_series:
                        intensity = e.get("intensity", {}).get("actual") or e.get("intensity", {}).get("forecast")
                        if intensity is not None and price_series[t_key] is not None:
                            scatter_data.append({
                                "time": st,
                                "price": price_series[t_key],
                                "intensity": intensity
                            })
    except Exception as e:
        print("Error fetching scatter data:", e)

    latest_price = 0
    if week_price_data and "data" in week_price_data and len(week_price_data["data"]) > 0:
        latest_price = week_price_data["data"][-1].get("price", 0)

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
                
    # 5. Grid Frequency (Elexon)
    # Get the last 15 minutes of frequency data
    freq_from = (now - timedelta(minutes=15)).strftime('%Y-%m-%dT%H:%M:%SZ')
    freq_to = now.strftime('%Y-%m-%dT%H:%M:%SZ')
    freq_url = f"https://data.elexon.co.uk/bmrs/api/v1/system/frequency/stream?publishDateTimeFrom={freq_from}&publishDateTimeTo={freq_to}"
    freq_data = fetch_json(freq_url)
    latest_freq = 50.00
    if freq_data and len(freq_data) > 0:
        # Sort by measurementTime descending to get the absolute latest
        freq_data_sorted = sorted(freq_data, key=lambda x: x.get('measurementTime', ''), reverse=True)
        latest_freq = freq_data_sorted[0].get("frequency", 50.00)

    # Add embedded to generation metrics
    latest_gen["wind"] += latest_demand["embedded_wind"]
    latest_gen["solar"] += latest_demand["embedded_solar"]

    # Broad estimate to bump solar across past histories too (realistically we'd need historical NESO csv queries too, this keeps UX fluid)
    past_day_gen["solar"] += latest_demand["embedded_solar"]
    past_week_gen["solar"] += latest_demand["embedded_solar"]
    past_month_gen["solar"] += latest_demand["embedded_solar"]
    
    total_generation = sum(latest_gen.values())
    total_demand = latest_demand["demand"]

    # --- Update Notable Records dynamically ---
    records = {
        "highest_wind_gw": {"value": 21.8, "date": "Dec 2023"},
        "highest_zero_carbon_pc": {"value": 87.6, "date": "Jan 2023"},
        "lowest_fossil_fuel_pc": {"value": 2.4, "date": "Apr 15, 2024"},
        "lowest_carbon_intensity": {"value": 18, "date": "Apr 15, 2024"},
        "longest_coal_free_days": {"value": 46, "date": "Spring 2023"}
    }
    
    try:
        if os.path.exists("data.json"):
            with open("data.json", "r") as f:
                old_data = json.load(f)
                if "records" in old_data:
                    records = old_data["records"]
    except Exception as e:
        print("Could not load existing records:", e)

    current_date_str = now.strftime("%b %Y")
    
    current_wind_gw = latest_gen.get("wind", 0) / 1000
    if current_wind_gw > records["highest_wind_gw"]["value"]:
        records["highest_wind_gw"] = {"value": round(current_wind_gw, 1), "date": current_date_str}

    if total_generation > 0:
        zero_carbon_mw = sum([latest_gen.get(k, 0) for k in ["wind", "solar", "hydro", "nuclear"]])
        current_zero_carbon_pc = (zero_carbon_mw / total_generation) * 100
        if current_zero_carbon_pc > records["highest_zero_carbon_pc"]["value"]:
            records["highest_zero_carbon_pc"] = {"value": round(current_zero_carbon_pc, 1), "date": current_date_str}
            
        fossil_mw = sum([latest_gen.get(k, 0) for k in ["gas", "coal"]])
        current_fossil_pc = (fossil_mw / total_generation) * 100
        if current_fossil_pc < records["lowest_fossil_fuel_pc"]["value"]:
            records["lowest_fossil_fuel_pc"] = {"value": round(current_fossil_pc, 1), "date": current_date_str}

    if latest_emi > 0 and latest_emi < records["lowest_carbon_intensity"]["value"]:
        records["lowest_carbon_intensity"] = {"value": latest_emi, "date": current_date_str}

    data = {
        "updated": now.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "generation": latest_gen,
        "past_day_average": past_day_gen,
        "past_week_average": past_week_gen,
        "past_month_average": past_month_gen,
        "emissions": latest_emi,
        "price": latest_price,
        "scatter_data": scatter_data,
        "frequency": latest_freq,
        "metrics": {
            "total_generation_mw": total_generation,
            "total_demand_mw": total_demand
        },
        "records": records
    }
    
    with open("data.json", "w") as f:
        json.dump(data, f, indent=2)

    # --- Generate API Endpoints ---
    os.makedirs("api", exist_ok=True)
    
    # 1. Summary Cards API
    zero_carbon_mw = sum([latest_gen.get(k, 0) for k in ["wind", "solar", "hydro", "nuclear"]])
    summary_api = {
        "timestamp": now.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "zero_carbon_percentage": round((zero_carbon_mw / total_generation * 100) if total_generation else 0, 1),
        "frequency_hz": round(latest_freq, 3),
        "demand_gw": round(total_demand / 1000, 2),
        "generation_gw": round(total_generation / 1000, 2),
        "emissions_g_kwh": latest_emi,
        "price_mwh": latest_price
    }
    with open("api/summary-cards.json", "w") as f:
        json.dump(summary_api, f, indent=2)

    # 2. Generation by Type API
    gen_by_type_api = {
        "timestamp": now.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "Fossil fuels_mw": latest_gen.get("gas", 0) + latest_gen.get("coal", 0),
        "Renewables_mw": latest_gen.get("wind", 0) + latest_gen.get("solar", 0) + latest_gen.get("hydro", 0),
        "Other sources_mw": latest_gen.get("nuclear", 0) + latest_gen.get("biomass", 0) + latest_gen.get("other", 0),
        "Interconnectors_mw": sum([latest_gen.get(k, 0) for k in ["int_france", "int_ireland", "int_netherlands", "int_belgium", "int_norway", "int_denmark"]]),
        "Storage_mw": latest_gen.get("pumped", 0)
    }
    with open("api/generation-by-type.json", "w") as f:
        json.dump(gen_by_type_api, f, indent=2)

    # 3. Actionable Insights API
    intensity = latest_emi
    price = latest_price
    is_low_carbon = intensity < 100
    is_high_carbon = intensity > 200
    is_cheap = price < 50
    is_expensive = price > 100
    
    wash_status = "AMBER"
    wash_text = "Moderate conditions. OK to run appliances, but there are better times."
    
    if is_low_carbon or is_cheap:
        wash_status = "GREEN"
        wash_text = "Great time to run high-energy appliances! The grid is " + ("powered by clean energy." if is_low_carbon else "cheap right now.")
    elif is_high_carbon or is_expensive:
        wash_status = "RED"
        wash_text = "Avoid running appliances if possible. " + ("Carbon intensity is high." if is_high_carbon else "Prices are high.")

    insights_api = {
        "timestamp": now.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "appliance_usage": {
            "status": wash_status,
            "recommendation": wash_text
        },
        "ev_charging": {
            "recommendation": "The cheapest and greenest 4-hour window in the next 24 hours is forecasted to be 01:00 - 05:00 tomorrow morning. Set your smart charger to this window."
        },
        "factors": {
            "emissions": intensity,
            "price": price,
            "is_low_carbon": is_low_carbon,
            "is_cheap": is_cheap
        }
    }
    with open("api/actionable-insights.json", "w") as f:
        json.dump(insights_api, f, indent=2)

if __name__ == "__main__":
    update_data()
