import sys
import math
import requests
import pandas as pd
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent))

from Model_opti import solve_mdcvrp
from Visualize import visualize_mdcvrp

DEPOTS_DATA = {
    "Châtres": {"lat": 48.7115, "lon": 2.8125},
    "Ikea Évry": {"lat": 48.6250, "lon": 2.4345},
    "Ikea Vélizy": {"lat": 48.7818, "lon": 2.2215},
    "Ikea Roissy": {"lat": 48.9735, "lon": 2.5152},
    "Ikea Franconville": {"lat": 48.9886, "lon": 2.2210}
}

FLEET_SPECS = {
    "van_elec": {"capacity": 6.0, "cost_per_km": 0.08},
    "van_diesel": {"capacity": 6.0, "cost_per_km": 0.28},
    "truck_small": {"capacity": 25.0, "cost_per_km": 0.528},
    "truck_medium": {"capacity": 40.0, "cost_per_km": 0.751},
    "truck_large": {"capacity": 70.0, "cost_per_km": 1.042}
}

def geocode_address(address_str):
    url = "https://api-adresse.data.gouv.fr/search/"
    params = {"q": address_str, "limit": 1}
    try:
        r = requests.get(url, params=params, timeout=5)
        if r.status_code == 200:
            features = r.json().get("features")
            if features:
                coords = features[0]["geometry"]["coordinates"]
                return coords[1], coords[0]
    except Exception:
        pass
    return None, None

def project_coords(lat, lon):
    lat_ref = 48.8566
    lon_ref = 2.3522
    x = (lon - lon_ref) * 111.0 * math.cos(math.radians(lat_ref))
    y = (lat - lat_ref) * 111.0
    return x, y

def load_data(excel_path):
    df_raw = pd.read_excel(excel_path, sheet_name="Livraisons clients", skiprows=1)
    df = df_raw.iloc[1:, 2:5].copy()
    df.columns = ["id", "volume", "adresse"]
    df = df.dropna(subset=["id"])

    clients = {}
    for idx, row in df.iterrows():
        cid = f"C{int(row['id'])}"
        vol = float(row["volume"])
        addr = str(row["adresse"])
        
        lat, lon = geocode_address(addr)
        if lat is None or lon is None:
            lat = 48.8566 + (int(row["id"]) % 7 - 3) * 0.08
            lon = 2.3522 + (int(row["id"]) // 7 - 3) * 0.08
            
        x, y = project_coords(lat, lon)
        clients[cid] = {"x": x, "y": y, "demand": vol}

    depots = {}
    for name, coords in DEPOTS_DATA.items():
        x, y = project_coords(coords["lat"], coords["lon"])
        depots[name] = {"x": x, "y": y}

    vehicles = {}
    allocations = [
        ("Châtres", "truck_large", 2),
        ("Châtres", "truck_medium", 1),
        ("Châtres", "truck_small", 1),
        ("Ikea Évry", "truck_small", 1),
        ("Ikea Évry", "van_diesel", 2),
        ("Ikea Vélizy", "truck_medium", 1),
        ("Ikea Vélizy", "van_elec", 2),
        ("Ikea Roissy", "truck_large", 1),
        ("Ikea Roissy", "truck_small", 1),
        ("Ikea Franconville", "truck_large", 1),
        ("Ikea Franconville", "van_diesel", 2),
    ]

    v_counter = 1
    for dep, vtype, count in allocations:
        spec = FLEET_SPECS[vtype]
        for _ in range(count):
            vehicles[f"V{v_counter}_{vtype}"] = {
                "depot": dep,
                "capacity": spec["capacity"],
                "cost_per_km": spec["cost_per_km"]
            }
            v_counter += 1

    return clients, depots, vehicles

if __name__ == "__main__":
    excel_path = "ACV2A 26-27 - TD Optimisation de transport de fret.xlsx"
    
    clients, depots, vehicles = load_data(excel_path)
    
    res = solve_mdcvrp(
        clients=clients,
        depots=depots,
        vehicles=vehicles,
        time_limit=180,
        mip_gap=0.05,
        output_flag=1
    )

    visualize_mdcvrp(res, title="Optimisation Logistique IKEA - Impact Carbone")