import math
import gurobipy as gp
from gurobipy import GRB

def _extract_coords(node_id, clients, depots):
    if node_id in clients:
        c = clients[node_id]
        return (c["x"], c["y"]) if "x" in c else c["coords"]
    d = depots[node_id]
    return (d["x"], d["y"]) if "x" in d else d["coords"]

def solve_mdcvrp(clients, depots, vehicles, **kwargs):
    time_limit = kwargs.get("time_limit", 300)
    mip_gap = kwargs.get("mip_gap", 0.05)
    output_flag = kwargs.get("output_flag", 1)
    threads = kwargs.get("threads", 0)

    all_nodes = list(clients.keys()) + list(depots.keys())
    coords = {n: _extract_coords(n, clients, depots) for n in all_nodes}

    dist = {}
    for i in all_nodes:
        for j in all_nodes:
            if i != j:
                dist[i, j] = math.hypot(coords[i][0] - coords[j][0], coords[i][1] - coords[j][1])

    max_capacity = max(v["capacity"] for v in vehicles.values())

    m = gp.Model("MDCVRP_Generic")
    m.setParam("OutputFlag", output_flag)
    m.setParam("TimeLimit", time_limit)
    m.setParam("MIPGap", mip_gap)
    m.setParam("MIPFocus", 1)
    if threads > 0:
        m.setParam("Threads", threads)

    feasible_clients = {}
    valid_nodes_per_vehicle = {}
    x = {}

    for k, v_info in vehicles.items():
        depot_k = v_info["depot"]
        cap_k = v_info["capacity"]
        c_k = [i for i in clients if clients[i]["demand"] <= cap_k]
        feasible_clients[k] = c_k
        nodes_k = c_k + [depot_k]
        valid_nodes_per_vehicle[k] = nodes_k

        for i in nodes_k:
            for j in nodes_k:
                if i != j:
                    x[i, j, k] = m.addVar(vtype=GRB.BINARY, name=f"x[{i},{j},{k}]")

    u = {}
    for i in clients:
        u[i] = m.addVar(
            lb=clients[i]["demand"],
            ub=max_capacity,
            vtype=GRB.CONTINUOUS,
            name=f"u[{i}]"
        )

    obj_expr = gp.quicksum(
        vehicles[k]["cost_per_km"] * dist[i, j] * x[i, j, k]
        for (i, j, k) in x
    )
    m.setObjective(obj_expr, GRB.MINIMIZE)

    for i in clients:
        eligible_incoming = [
            x[j, i, k]
            for k in vehicles
            if i in feasible_clients[k]
            for j in valid_nodes_per_vehicle[k]
            if (j, i, k) in x
        ]
        m.addConstr(gp.quicksum(eligible_incoming) == 1, name=f"visit_{i}")

    for k, v_info in vehicles.items():
        depot_k = v_info["depot"]
        nodes_k = valid_nodes_per_vehicle[k]
        c_k = feasible_clients[k]

        for i in c_k:
            in_f = gp.quicksum(x[j, i, k] for j in nodes_k if (j, i, k) in x)
            out_f = gp.quicksum(x[i, j, k] for j in nodes_k if (i, j, k) in x)
            m.addConstr(in_f == out_f, name=f"flow_{i}_{k}")

        out_depot = gp.quicksum(x[depot_k, j, k] for j in c_k if (depot_k, j, k) in x)
        in_depot = gp.quicksum(x[i, depot_k, k] for i in c_k if (i, depot_k, k) in x)
        m.addConstr(out_depot <= 1, name=f"depot_out_{k}")
        m.addConstr(out_depot == in_depot, name=f"depot_in_{k}")

        m.addConstr(
            gp.quicksum(
                clients[i]["demand"] * gp.quicksum(x[i, j, k] for j in nodes_k if (i, j, k) in x)
                for i in c_k
            ) <= v_info["capacity"] * out_depot,
            name=f"agg_cap_{k}"
        )

    for i in clients:
        active_veh_expr = gp.quicksum(
            vehicles[k]["capacity"] * gp.quicksum(x[j, i, k] for j in valid_nodes_per_vehicle[k] if (j, i, k) in x)
            for k in vehicles
            if i in feasible_clients[k]
        )
        m.addConstr(u[i] <= active_veh_expr, name=f"cap_bound_{i}")

    for i in clients:
        for j in clients:
            if i != j:
                common_arcs = [x[i, j, k] for k in vehicles if (i, j, k) in x]
                if common_arcs:
                    m.addConstr(
                        u[i] - u[j] + clients[j]["demand"] <= max_capacity * (1 - gp.quicksum(common_arcs)),
                        name=f"mtz_{i}_{j}"
                    )

    m.optimize()

    routes = {}
    if m.SolCount > 0:
        for k, v_info in vehicles.items():
            depot_k = v_info["depot"]
            succ = {i: j for (i, j, veh) in x if veh == k and x[i, j, k].X > 0.5}
            if depot_k in succ:
                path = [depot_k]
                curr = depot_k
                while True:
                    nxt = succ[curr]
                    path.append(nxt)
                    if nxt == depot_k:
                        break
                    curr = nxt
                r_dist = sum(dist[path[idx], path[idx + 1]] for idx in range(len(path) - 1))
                r_cost = r_dist * v_info["cost_per_km"]
                r_load = sum(clients[node]["demand"] for node in path if node in clients)
                routes[k] = {
                    "path": path,
                    "distance": r_dist,
                    "cost": r_cost,
                    "load": r_load,
                    "capacity": v_info["capacity"],
                    "fill_rate": (r_load / v_info["capacity"]) * 100 if v_info["capacity"] > 0 else 0,
                    "depot": depot_k,
                    "cost_per_km": v_info["cost_per_km"]
                }

    total_cost = sum(r["cost"] for r in routes.values())
    total_dist = sum(r["distance"] for r in routes.values())
    total_demand = sum(clients[c]["demand"] for c in clients)
    total_cap = sum(vehicles[k]["capacity"] for k in vehicles)
    mobilized_cap = sum(routes[k]["capacity"] for k in routes)
    avg_fill = (total_demand / mobilized_cap * 100) if mobilized_cap > 0 else 0

    stats = {
        "total_cost": total_cost,
        "total_dist": total_dist,
        "total_demand": total_demand,
        "total_capacity": total_cap,
        "used_vehicles": len(routes),
        "total_vehicles": len(vehicles),
        "avg_fill_rate": avg_fill
    }

    return {
        "model": m,
        "status": m.Status,
        "sol_count": m.SolCount,
        "runtime": m.Runtime,
        "mip_gap": m.MIPGap if m.SolCount > 0 else None,
        "obj_val": m.ObjVal if m.SolCount > 0 else None,
        "routes": routes,
        "coords": coords,
        "clients": clients,
        "depots": depots,
        "vehicles": vehicles,
        "stats": stats
    }