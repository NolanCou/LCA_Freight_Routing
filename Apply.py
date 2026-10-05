import math
import sys
import requests
import pandas as pd
from ortools.constraint_solver import routing_enums_pb2
from ortools.constraint_solver import pywrapcp

DEPOTS = {
    "Châtres (Centre de distribution)": {"lat": 48.7115, "lon": 2.8125},
    "Ikea Évry": {"lat": 48.6250, "lon": 2.4345},
    "Ikea Vélizy": {"lat": 48.7818, "lon": 2.2215},
    "Ikea Paris Nord Roissy": {"lat": 48.9735, "lon": 2.5152},
    "Ikea Franconville": {"lat": 48.9886, "lon": 2.2210}
}

VEHICLE_SPECS = {
    "camionnette_diesel": {"capacity": 6, "cost_per_km": 0.28, "total_available": 10},
    "camionnette_electrique": {"capacity": 6, "cost_per_km": 0.08, "total_available": 5},
    "camion_3_5_7_5": {"capacity": 25, "cost_per_km": 0.52, "total_available": 5},
    "camion_7_5_16": {"capacity": 40, "cost_per_km": 0.78, "total_available": 3},
    "camion_16_32": {"capacity": 70, "cost_per_km": 1.10, "total_available": 4}
}

DEPOT_FLEET_ALLOCATION = {
    "Châtres (Centre de distribution)": [
        "camion_16_32", "camion_16_32", "camion_7_5_16", "camion_3_5_7_5",
        "camionnette_diesel", "camionnette_diesel", "camionnette_electrique"
    ],
    "Ikea Évry": [
        "camion_3_5_7_5", "camionnette_diesel", "camionnette_diesel", "camionnette_electrique"
    ],
    "Ikea Vélizy": [
        "camion_7_5_16", "camion_3_5_7_5", "camionnette_diesel", "camionnette_diesel", "camionnette_electrique"
    ],
    "Ikea Paris Nord Roissy": [
        "camion_16_32", "camion_7_5_16", "camion_3_5_7_5", "camionnette_diesel", "camionnette_diesel", "camionnette_electrique"
    ],
    "Ikea Franconville": [
        "camion_16_32", "camion_3_5_7_5", "camionnette_diesel", "camionnette_diesel", "camionnette_electrique"
    ]
}

def geocode_address(address_str):
    url = "https://api-adresse.data.gouv.fr/search/"
    params = {"q": address_str, "limit": 1}
    try:
        response = requests.get(url, params=params, timeout=5)
        if response.status_code == 200:
            data = response.json()
            if data.get("features"):
                coords = data["features"][0]["geometry"]["coordinates"]
                return coords[1], coords[0]
    except Exception:
        pass
    return None, None

def load_clients(excel_path):
    excel_file = pd.ExcelFile(excel_path)
    client_sheet = None
    for name in excel_file.sheet_names:
        if any(keyword in name.lower() for keyword in ["client", "livraison", "annexe 1", "commande"]):
            client_sheet = name
            break
    if client_sheet is None:
        client_sheet = excel_file.sheet_names[0]

    df = pd.read_excel(excel_path, sheet_name=client_sheet)

    addr_col = next((c for c in df.columns if any(k in str(c).lower() for k in ["adresse", "address", "lieu"])), None)
    vol_col = next((c for c in df.columns if any(k in str(c).lower() for k in ["volume", "vol", "m3", "quantite"])), None)
    id_col = next((c for c in df.columns if any(k in str(c).lower() for k in ["client", "id", "num"])), None)
    lat_col = next((c for c in df.columns if "lat" in str(c).lower()), None)
    lon_col = next((c for c in df.columns if any(k in str(c).lower() for k in ["lon", "lng"])), None)

    clients = []
    for idx, row in df.iterrows():
        cid = row[id_col] if id_col else idx + 1
        volume = float(row[vol_col]) if vol_col else 1.0
        
        lat = row[lat_col] if lat_col and pd.notna(row[lat_col]) else None
        lon = row[lon_col] if lon_col and pd.notna(row[lon_col]) else None
        
        if lat is None or lon is None:
            raw_addr = str(row[addr_col]) if addr_col else f"Client {cid}, Paris"
            lat, lon = geocode_address(raw_addr)
            if lat is None or lon is None:
                lat, lon = 48.8566 + (idx % 10) * 0.02, 2.3522 + (idx // 10) * 0.02

        clients.append({"id": cid, "lat": lat, "lon": lon, "volume": volume})

    return clients

def haversine_distance_km(lat1, lon1, lat2, lon2):
    radius = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0)**2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0)**2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return radius * c * 1.3

def build_optimization_model(clients):
    depot_list = list(DEPOTS.items())
    depot_nodes = [{"id": name, "lat": data["lat"], "lon": data["lon"], "volume": 0.0} for name, data in depot_list]
    all_nodes = depot_nodes + clients

    num_depots = len(depot_nodes)
    num_nodes = len(all_nodes)

    dist_matrix = [[0.0] * num_nodes for _ in range(num_nodes)]
    for i in range(num_nodes):
        for j in range(num_nodes):
            if i != j:
                dist_matrix[i][j] = haversine_distance_km(
                    all_nodes[i]["lat"], all_nodes[i]["lon"],
                    all_nodes[j]["lat"], all_nodes[j]["lon"]
                )

    vehicles = []
    starts = []
    ends = []
    capacities = []
    costs_per_km = []

    for d_idx, (d_name, _) in enumerate(depot_list):
        for v_type in DEPOT_FLEET_ALLOCATION.get(d_name, []):
            spec = VEHICLE_SPECS[v_type]
            vehicles.append({"type": v_type, "depot_name": d_name, "capacity": spec["capacity"], "cost": spec["cost_per_km"]})
            starts.append(d_idx)
            ends.append(d_idx)
            capacities.append(int(round(spec["capacity"] * 10)))
            costs_per_km.append(spec["cost_per_km"])

    demands = [int(round(node["volume"] * 10)) for node in all_nodes]

    return {
        "num_nodes": num_nodes,
        "num_vehicles": len(vehicles),
        "starts": starts,
        "ends": ends,
        "capacities": capacities,
        "costs_per_km": costs_per_km,
        "demands": demands,
        "dist_matrix": dist_matrix,
        "vehicles": vehicles,
        "all_nodes": all_nodes,
        "num_depots": num_depots
    }

def solve_vrp(data):
    manager = pywrapcp.RoutingIndexManager(
        data["num_nodes"],
        data["num_vehicles"],
        data["starts"],
        data["ends"]
    )
    routing = pywrapcp.RoutingModel(manager)

    def create_transit_callback(cost_factor):
        def callback(from_index, to_index):
            f = manager.IndexToNode(from_index)
            t = manager.IndexToNode(to_index)
            return int(round(data["dist_matrix"][f][t] * cost_factor * 1000))
        return callback

    for v_idx in range(data["num_vehicles"]):
        cb = create_transit_callback(data["costs_per_km"][v_idx])
        cb_index = routing.RegisterTransitCallback(cb)
        routing.SetArcCostEvaluatorOfVehicle(cb_index, v_idx)

    def demand_callback(from_index):
        node = manager.IndexToNode(from_index)
        return data["demands"][node]

    demand_cb_idx = routing.RegisterUnaryTransitCallback(demand_callback)
    routing.AddDimensionWithVehicleCapacity(
        demand_cb_idx,
        0,
        data["capacities"],
        True,
        "Capacity"
    )

    search_params = pywrapcp.DefaultRoutingSearchParameters()
    search_params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    search_params.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    search_params.time_limit.seconds = 30

    solution = routing.SolveWithParameters(search_params)
    return manager, routing, solution

def display_results(data, manager, routing, solution):
    if not solution:
        print("Aucune solution réalisable trouvée.")
        return

    total_dist = 0.0
    total_impact = 0.0
    active_routes = 0

    print("Résultats de l'optimisation des tournées :\n")
    for v_idx in range(data["num_vehicles"]):
        index = routing.Start(v_idx)
        route_nodes = []
        route_dist = 0.0
        route_load = 0.0

        while not routing.IsEnd(index):
            node_idx = manager.IndexToNode(index)
            route_nodes.append(node_idx)
            next_index = solution.Value(routing.NextVar(index))
            next_node = manager.IndexToNode(next_index)
            route_dist += data["dist_matrix"][node_idx][next_node]
            route_load += data["demands"][node_idx] / 10.0
            index = next_index

        end_node = manager.IndexToNode(index)
        route_nodes.append(end_node)

        if len(route_nodes) > 2:
            active_routes += 1
            v_info = data["vehicles"][v_idx]
            impact = route_dist * v_info["cost"]
            total_dist += route_dist
            total_impact += impact

            steps = " -> ".join([str(data["all_nodes"][n]["id"]) for n in route_nodes])
            print(f"Véhicule {v_idx + 1} ({v_info['type']}) | Dépôt : {v_info['depot_name']}")
            print(f"  Trajet : {steps}")
            print(f"  Volume livré : {route_load:.2f} m3 / {v_info['capacity']} m3")
            print(f"  Distance : {route_dist:.2f} km | Impact : {impact:.2f} kg CO2-eq\n")

    print(f"Nombre de véhicules mobilisés : {active_routes}")
    print(f"Distance totale parcourue : {total_dist:.2f} km")
    print(f"Impact environnemental total : {total_impact:.2f} kg CO2-eq")

def main():
    excel_path = "ACV2A 26-27 - TD Optimisation de transport de fret.xlsx"
    if len(sys.argv) > 1:
        excel_path = sys.argv[1]

    clients = load_clients(excel_path)
    model_data = build_optimization_model(clients)
    manager, routing, solution = solve_vrp(model_data)
    display_results(model_data, manager, routing, solution)

if __name__ == "__main__":
    main()