import sys
import math
import requests
import pandas as pd
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent))

from Model_opti import solve_mdcvrp
from Visualize import visualize_mdcvrp

CATEGORY = "Changement climatique"

DEPOTS_DATA = {
    "Châtres": {"lat": 48.7115, "lon": 2.8125},
    "Ikea Évry": {"lat": 48.6250, "lon": 2.4345},
    "Ikea Vélizy": {"lat": 48.7818, "lon": 2.2215},
    "Ikea Roissy": {"lat": 48.9735, "lon": 2.5152},
    "Ikea Franconville": {"lat": 48.9886, "lon": 2.2210}
}

CAPACITIES = {
    "van_elec": 6.0,
    "van_diesel": 6.0,
    "truck_small": 25.0,
    "truck_medium": 40.0,
    "truck_large": 70.0
}

POSTAL_COORDS = {
    "75": (48.8566, 2.3522),
    "92": (48.8924, 2.2153),
    "93": (48.9106, 2.4390),
    "94": (48.7886, 2.4641),
    "78": (48.8049, 2.1204),
    "91": (48.5321, 2.2612),
    "77": (48.6000, 2.8000),
    "95": (49.0500, 2.1000)
}

def extract_emission_factors(excel_path, category="Changement climatique", van_loads=None):
    if van_loads is None:
        van_loads = {"van_diesel": 0.15, "van_elec": 0.40}

    df_em = pd.read_excel(excel_path, sheet_name="Facteurs d'émission extractions", skiprows=1).iloc[:, 2:].dropna(how="all")
    df_car = pd.read_excel(excel_path, sheet_name="Facteurs de caractérisation", skiprows=1).iloc[:, 2:].dropna(how="all")

    em_data = df_em.iloc[1:].copy()
    em_data.columns = df_em.iloc[0].values

    car_data = df_car.iloc[1:].copy()
    car_data.columns = df_car.iloc[0].values

    em_num = em_data.iloc[:, 1:].astype(float)
    car_num = car_data.iloc[:, 1:].astype(float)

    impacts = car_num.T @ em_num

    veh_col_map = {
        "van_diesel": em_num.columns[0],
        "truck_large": em_num.columns[1],
        "truck_small": em_num.columns[2],
        "truck_medium": em_num.columns[3],
        "van_elec": em_num.columns[4],
    }

    avg_loads = {
        "truck_small": 0.98,
        "truck_medium": 3.29,
        "truck_large": 5.79,
        "van_diesel": van_loads.get("van_diesel", 0.15),
        "van_elec": van_loads.get("van_elec", 0.40)
    }

    units_map = {
        "Changement climatique": "kg CO2-eq",
        "Acidification": "mol H+-eq",
        "Formation de particules fines": "incid. maladie",
        "Formation d'ozone photochimique : santé humaine": "kg NMVOC-eq"
    }
    unit = units_map.get(category, "impact-eq")

    cost_per_km = {}
    for vtype, col in veh_col_map.items():
        val_tkm = impacts.loc[category, col]
        cost_per_km[vtype] = val_tkm * avg_loads[vtype]

    return cost_per_km, unit

def geocode_address(address_str):
    url = "https://api-adresse.data.gouv.fr/search/"
    params = {"q": address_str, "limit": 1}
    try:
        r = requests.get(url, params=params, timeout=3)
        if r.status_code == 200:
            features = r.json().get("features")
            if features:
                coords = features[0]["geometry"]["coordinates"]
                return coords[1], coords[0]
    except Exception:
        pass

    for d, c in POSTAL_COORDS.items():
        if d in address_str:
            return c
    return 48.8566, 2.3522

def project_coords(lat, lon):
    lat_ref = 48.8566
    lon_ref = 2.3522
    x = (lon - lon_ref) * 111.0 * math.cos(math.radians(lat_ref))
    y = (lat - lat_ref) * 111.0
    return x, y

def load_data(excel_path, category=CATEGORY):
    costs_per_km, unit = extract_emission_factors(excel_path, category=category)

    df_raw = pd.read_excel(excel_path, sheet_name="Livraisons clients", skiprows=1)
    df = df_raw.iloc[1:, 2:5].copy()
    df.columns = ["id", "volume", "adresse"]
    df = df.dropna(subset=["id"])

    clients = {}
    for _, row in df.iterrows():
        cid = f"C{int(row['id'])}"
        vol = float(row["volume"])
        addr = str(row["adresse"])
        lat, lon = geocode_address(addr)
        x, y = project_coords(lat, lon)
        clients[cid] = {"x": x, "y": y, "demand": vol}

    depots = {}
    for name, coords in DEPOTS_DATA.items():
        x, y = project_coords(coords["lat"], coords["lon"])
        depots[name] = {"x": x, "y": y}

    vehicles = {}
    fleet_allocation = [
        ("Châtres", "truck_large", 2),
        ("Châtres", "truck_medium", 1),
        ("Châtres", "truck_small", 1),
        ("Châtres", "van_diesel", 2),
        ("Châtres", "van_elec", 1),
        ("Ikea Évry", "truck_medium", 1),
        ("Ikea Évry", "truck_small", 1),
        ("Ikea Évry", "van_diesel", 2),
        ("Ikea Évry", "van_elec", 1),
        ("Ikea Vélizy", "truck_large", 1),
        ("Ikea Vélizy", "truck_small", 1),
        ("Ikea Vélizy", "van_diesel", 2),
        ("Ikea Vélizy", "van_elec", 1),
        ("Ikea Roissy", "truck_large", 1),
        ("Ikea Roissy", "truck_medium", 1),
        ("Ikea Roissy", "truck_small", 1),
        ("Ikea Roissy", "van_diesel", 2),
        ("Ikea Roissy", "van_elec", 1),
        ("Ikea Franconville", "truck_small", 1),
        ("Ikea Franconville", "van_diesel", 2),
        ("Ikea Franconville", "van_elec", 1),
    ]

    v_counter = 1
    for dep, vtype, count in fleet_allocation:
        for _ in range(count):
            vehicles[f"V{v_counter}_{vtype}"] = {
                "depot": dep,
                "capacity": CAPACITIES[vtype],
                "cost_per_km": costs_per_km[vtype]
            }
            v_counter += 1

    return clients, depots, vehicles, unit

def evaluate_full_lca(res, excel_path, van_loads=None):
    if van_loads is None:
        van_loads = {"van_diesel": 0.15, "van_elec": 0.40}
    avg_loads = {
        "truck_small": 0.98,
        "truck_medium": 3.29,
        "truck_large": 5.79,
        "van_diesel": van_loads.get("van_diesel", 0.15),
        "van_elec": van_loads.get("van_elec", 0.40)
    }

    dist_by_type = {vt: 0.0 for vt in avg_loads}
    for k, r_info in res["routes"].items():
        vtype = k.split("_", 1)[1]
        dist_by_type[vtype] += r_info["distance"]

    tkm_by_type = {vt: dist_by_type[vt] * avg_loads[vt] for vt in avg_loads}

    print("\n=== BILAN DES FLUX DE RÉFÉRENCE (SCÉNARIO OPTIMISÉ) ===")
    for vt in avg_loads:
        if dist_by_type[vt] > 0:
            print(f"  - {vt:14s} : {dist_by_type[vt]:6.1f} km  |  {tkm_by_type[vt]:6.1f} t.km")
    print(f"  TOTAL            : {sum(dist_by_type.values()):6.1f} km  |  {sum(tkm_by_type.values()):6.1f} t.km")

    categories = [
        "Changement climatique",
        "Acidification",
        "Formation de particules fines",
        "Formation d'ozone photochimique : santé humaine"
    ]
    print("\n=== BILAN MULTICRITÈRE ACV (4 CATÉGORIES D'IMPACT) ===")
    for cat in categories:
        costs_km, unit = extract_emission_factors(excel_path, category=cat, van_loads=van_loads)
        score = sum(dist_by_type[vt] * costs_km[vt] for vt in avg_loads)
        print(f"  - {cat:48s} : {score:.4e} {unit}")

if __name__ == "__main__":
    excel_path = "ACV2A 26-27 - TD Optimisation de transport de fret.xlsx"
    if not Path(excel_path).exists():
        excel_path = "ACV2A 26-27 - TD Optimisation de transport de fret (1).xlsx"

    clients, depots, vehicles, unit = load_data(excel_path, category=CATEGORY)

    res = solve_mdcvrp(
        clients=clients,
        depots=depots,
        vehicles=vehicles,
        time_limit=180,
        mip_gap=0.05,
        output_flag=1
    )

    res["emission_category"] = CATEGORY
    res["emission_unit"] = unit

    evaluate_full_lca(res, excel_path)
    visualize_mdcvrp(res, title=f"Optimisation MDCVRP - {CATEGORY}")