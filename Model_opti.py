import math
import gurobipy as gp
from gurobipy import GRB
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

_C_HEAD = "#1F3864"

def _panel_section(ax, y, title, color=_C_HEAD, LH=0.048, SEP=0.010):
    ax.text(0.5, y, title.upper(), transform=ax.transAxes, ha="center", va="top", fontsize=10, fontweight="bold", color=color)
    y -= LH
    ax.plot([0.04, 0.96], [y + SEP, y + SEP], transform=ax.transAxes, color=color, lw=1, alpha=0.5)
    return y

def _panel_kv(ax, y, key, val, LH=0.038, key_color="#505050", val_color="#111111", bold_val=False):
    ax.text(0.06, y, key, transform=ax.transAxes, ha="left", va="top", fontsize=9, color=key_color)
    ax.text(0.94, y, str(val), transform=ax.transAxes, ha="right", va="top", fontsize=9, color=val_color, fontweight="bold" if bold_val else "normal")
    return y - LH

def _extract_coords(node_id, clients, depots):
    if node_id in clients:
        c = clients[node_id]
        return (c["x"], c["y"]) if "x" in c else c["coords"]
    d = depots[node_id]
    return (d["x"], d["y"]) if "x" in d else d["coords"]

def solve_mdcvrp(clients, depots, vehicles, **kwargs):
    time_limit = kwargs.get("time_limit", 300)
    mip_gap = kwargs.get("mip_gap", 0.01)
    output_flag = kwargs.get("output_flag", 0)
    threads = kwargs.get("threads", 0)

    all_nodes = list(clients.keys()) + list(depots.keys())
    coords = {n: _extract_coords(n, clients, depots) for n in all_nodes}

    dist = {}
    for i in all_nodes:
        for j in all_nodes:
            if i != j:
                dist[i, j] = math.hypot(coords[i][0] - coords[j][0], coords[i][1] - coords[j][1])

    m = gp.Model("MDCVRP_Generic")
    m.setParam("OutputFlag", output_flag)
    m.setParam("TimeLimit", time_limit)
    m.setParam("MIPGap", mip_gap)
    if threads > 0:
        m.setParam("Threads", threads)

    x = {}
    for k, v_info in vehicles.items():
        depot_k = v_info["depot"]
        valid_nodes = list(clients.keys()) + [depot_k]
        for i in valid_nodes:
            for j in valid_nodes:
                if i != j:
                    x[i, j, k] = m.addVar(vtype=GRB.BINARY, name=f"x[{i},{j},{k}]")

    u = {}
    for k, v_info in vehicles.items():
        cap = v_info["capacity"]
        for i in clients:
            u[i, k] = m.addVar(
                lb=clients[i]["demand"],
                ub=cap,
                vtype=GRB.CONTINUOUS,
                name=f"u[{i},{k}]"
            )

    obj_expr = gp.quicksum(
        vehicles[k]["cost_per_km"] * dist[i, j] * x[i, j, k]
        for (i, j, k) in x
    )
    m.setObjective(obj_expr, GRB.MINIMIZE)

    for i in clients:
        m.addConstr(
            gp.quicksum(x[j, i, k] for (j, target, k) in x if target == i) == 1,
            name=f"visit_{i}"
        )

    for k, v_info in vehicles.items():
        depot_k = v_info["depot"]
        valid_nodes = list(clients.keys()) + [depot_k]
        for i in clients:
            in_f = gp.quicksum(x[j, i, k] for j in valid_nodes if (j, i, k) in x)
            out_f = gp.quicksum(x[i, j, k] for j in valid_nodes if (i, j, k) in x)
            m.addConstr(in_f == out_f, name=f"flow_{i}_{k}")

    for k, v_info in vehicles.items():
        depot_k = v_info["depot"]
        out_depot = gp.quicksum(x[depot_k, j, k] for j in clients if (depot_k, j, k) in x)
        in_depot = gp.quicksum(x[i, depot_k, k] for i in clients if (i, depot_k, k) in x)

        m.addConstr(out_depot <= 1, name=f"depot_out_{k}")
        m.addConstr(out_depot == in_depot, name=f"depot_in_{k}")

        m.addConstr(
            gp.quicksum(clients[i]["demand"] * gp.quicksum(x[i, j, k] for j in list(clients.keys()) + [depot_k] if (i, j, k) in x) for i in clients)
            <= v_info["capacity"] * out_depot,
            name=f"agg_cap_{k}"
        )

        cap = v_info["capacity"]
        for i in clients:
            for j in clients:
                if i != j and (i, j, k) in x:
                    m.addConstr(
                        u[i, k] - u[j, k] + cap * x[i, j, k] <= cap - clients[j]["demand"],
                        name=f"mtz_{i}_{j}_{k}"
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

def visualize_mdcvrp(res, title="Optimisation Multi-Dépôt CVRP"):
    m = res["model"]
    if res["sol_count"] == 0:
        print(f"Aucune solution réalisable trouvée (Statut solveur : {m.Status}).")
        return

    coords = res["coords"]
    clients = res["clients"]
    depots = res["depots"]
    vehicles = res["vehicles"]
    routes = res["routes"]
    stats = res["stats"]

    plt.style.use("ggplot")
    fig = plt.figure(figsize=(17, 9.5))
    gs = fig.add_gridspec(1, 2, width_ratios=[2.5, 1], left=0.03, right=0.98, top=0.94, bottom=0.05, wspace=0.05)

    ax = fig.add_subplot(gs[0])
    ax_p = fig.add_subplot(gs[1])
    ax_p.axis("off")

    ax.set_facecolor("#EBEBEB")
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_visible(False)

    palette = ["#1F77B4", "#2CA02C", "#FF7F0E", "#9467BD", "#8C564B", "#E377C2", "#17BECF", "#BCBD22"]

    for idx, (k, r_info) in enumerate(routes.items()):
        path = r_info["path"]
        col = palette[idx % len(palette)]
        xs = [coords[n][0] for n in path]
        ys = [coords[n][1] for n in path]

        lbl = f"{k} ({r_info['depot']}) : {r_info['load']:.0f}/{r_info['capacity']:.0f} u"
        ax.plot(xs, ys, color=col, linewidth=2.8, alpha=0.85, zorder=6, label=lbl)

        for step in range(len(path) - 1):
            n1, n2 = path[step], path[step + 1]
            p1, p2 = coords[n1], coords[n2]
            dx = p2[0] - p1[0]
            dy = p2[1] - p1[1]
            ax.annotate(
                "",
                xy=(p1[0] + 0.62 * dx, p1[1] + 0.62 * dy),
                xytext=(p1[0] + 0.38 * dx, p1[1] + 0.38 * dy),
                arrowprops=dict(arrowstyle="->", color=col, lw=2.2, mutation_scale=13),
                zorder=7
            )

    for c_id, c_data in clients.items():
        pt = coords[c_id]
        ax.scatter(pt[0], pt[1], c="#3A86FF", s=130, marker="o", edgecolors="black", linewidth=1.1, zorder=10)
        ax.text(
            pt[0], pt[1] - 2.5,
            f"{c_id}\nq={c_data['demand']}",
            fontsize=7.5, ha="center", va="top",
            bbox=dict(facecolor="white", alpha=0.75, edgecolor="none", pad=1.5),
            zorder=11
        )

    for d_id, d_data in depots.items():
        pt = coords[d_id]
        ax.scatter(pt[0], pt[1], c="#D90429", marker="s", s=360, edgecolors="black", linewidth=1.4, zorder=12)
        ax.text(
            pt[0], pt[1] + 2.8,
            f"Dépôt {d_id}",
            fontsize=9, fontweight="bold", ha="center", va="bottom",
            bbox=dict(facecolor="white", alpha=0.85, edgecolor="#D90429", pad=2),
            zorder=13
        )

    ax.set_title(title, fontsize=15, fontweight="bold", pad=12)
    ax.legend(loc="upper left", frameon=True, facecolor="white", edgecolor="#C5CAD4", fontsize=8.5)

    ax_p.add_patch(
        FancyBboxPatch((0.01, 0.01), 1, 1, boxstyle="round,pad=0.015",
                       facecolor="#F4F7FB", edgecolor="#C5CAD4", lw=1.3,
                       transform=ax_p.transAxes, zorder=0, clip_on=False)
    )

    y = 0.98
    y = _panel_section(ax_p, y, "Configuration MDCVRP")
    y = _panel_kv(ax_p, y, "Clients |C|", f"{len(clients)}")
    y = _panel_kv(ax_p, y, "Dépôts |D|", f"{len(depots)}")
    y = _panel_kv(ax_p, y, "Flotte totale", f"{len(vehicles)}")
    y = _panel_kv(ax_p, y, "Demande totale", f"{stats['total_demand']:.0f}")
    y = _panel_kv(ax_p, y, "Capacité globale", f"{stats['total_capacity']:.0f}")
    y -= 0.010

    y = _panel_section(ax_p, y, "Performance Solveur")
    status_str = "Optimal" if res["status"] == GRB.OPTIMAL else ("Time Limit" if res["status"] == GRB.TIME_LIMIT else f"Code {res['status']}")
    y = _panel_kv(ax_p, y, "Statut", status_str, bold_val=True)
    y = _panel_kv(ax_p, y, "Temps de résolution", f"{res['runtime']:.2f} s")
    gap_str = f"{res['mip_gap'] * 100:.2f} %" if res["mip_gap"] is not None else "0.00 %"
    y = _panel_kv(ax_p, y, "MIP Gap", gap_str)
    y -= 0.010

    y = _panel_section(ax_p, y, "Résultats Globaux", color="#C00000")
    y = _panel_kv(ax_p, y, "COÛT DE ROUTING (Z)", f"{stats['total_cost']:.2f} €", key_color="#1F3864", val_color="#C00000", bold_val=True)
    y = _panel_kv(ax_p, y, "Distance totale", f"{stats['total_dist']:.2f} km")
    y = _panel_kv(ax_p, y, "Véhicules actifs", f"{stats['used_vehicles']} / {len(vehicles)}")
    y = _panel_kv(ax_p, y, "Taux charge moyen", f"{stats['avg_fill_rate']:.1f} %", bold_val=True)
    y -= 0.010

    y = _panel_section(ax_p, y, "Détail des Tournées")
    for k, r_info in routes.items():
        desc = f"{r_info['load']:.0f}/{r_info['capacity']:.0f} u | {r_info['cost']:.1f} €"
        y = _panel_kv(ax_p, y, f"{k} ({r_info['depot']})", desc)

    plt.show()

if __name__ == "__main__":
    depots_test = {
        "D1": {"x": 20.0, "y": 30.0},
        "D2": {"x": 75.0, "y": 65.0},
    }

    clients_test = {
        "C1": {"x": 12.0, "y": 42.0, "demand": 4},
        "C2": {"x": 25.0, "y": 58.0, "demand": 7},
        "C3": {"x": 32.0, "y": 18.0, "demand": 5},
        "C4": {"x": 42.0, "y": 68.0, "demand": 8},
        "C5": {"x": 52.0, "y": 32.0, "demand": 6},
        "C6": {"x": 68.0, "y": 82.0, "demand": 3},
        "C7": {"x": 78.0, "y": 28.0, "demand": 9},
        "C8": {"x": 82.0, "y": 52.0, "demand": 4},
        "C9": {"x": 90.0, "y": 18.0, "demand": 6},
        "C10": {"x": 86.0, "y": 74.0, "demand": 5},
    }

    vehicles_test = {
        "V1": {"depot": "D1", "capacity": 18, "cost_per_km": 1.20},
        "V2": {"depot": "D1", "capacity": 18, "cost_per_km": 1.20},
        "V3": {"depot": "D2", "capacity": 22, "cost_per_km": 1.55},
        "V4": {"depot": "D2", "capacity": 22, "cost_per_km": 1.55},
    }

    resultats = solve_mdcvrp(
        clients=clients_test,
        depots=depots_test,
        vehicles=vehicles_test,
        time_limit=120,
        mip_gap=0.01,
        output_flag=1
    )

    visualize_mdcvrp(resultats, title="MDCVRP - Flotte Hétérogène Multi-Dépôt")