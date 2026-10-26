import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from gurobipy import GRB

_C_HEAD = "#1F3864"

def _panel_section(ax, y, title, color=_C_HEAD, LH=0.040, SEP=0.008):
    ax.text(0.5, y, title.upper(), transform=ax.transAxes, ha="center", va="top", fontsize=9.5, fontweight="bold", color=color)
    y -= LH
    ax.plot([0.04, 0.96], [y + SEP, y + SEP], transform=ax.transAxes, color=color, lw=1, alpha=0.4)
    return y

def _panel_kv(ax, y, key, val, LH=0.030, key_color="#505050", val_color="#111111", bold_val=False):
    ax.text(0.06, y, key, transform=ax.transAxes, ha="left", va="top", fontsize=8.5, color=key_color)
    ax.text(0.94, y, str(val), transform=ax.transAxes, ha="right", va="top", fontsize=8.5, color=val_color, fontweight="bold" if bold_val else "normal")
    return y - LH

def _format_vehicle_label(k, r_info, vehicles):
    v_data = vehicles.get(k, {})
    v_type = v_data.get("type", "")
    if not v_type and "_" in k:
        v_type = k.split("_", 1)[1]

    type_labels = {
        "van_elec": "VUL élec.",
        "van_diesel": "VUL diesel",
        "truck_small": "Camion 3.5-7.5t",
        "truck_medium": "Camion 7.5-16t",
        "truck_large": "Camion 16-32t",
    }
    label = type_labels.get(v_type, v_type if v_type else k)
    v_id = k.split("_")[0] if "_" in k else k
    depot_short = r_info.get("depot", "").replace("Ikea ", "")
    return f"{label} ({v_id} - {depot_short})"

def visualize_mdcvrp(res, title="Optimisation Logistique MDCVRP"):
    m = res.get("model")
    if res.get("sol_count", 0) == 0:
        print(f"Aucune solution réalisable trouvée (Statut solveur : {res.get('status')}).")
        return

    coords = res["coords"]
    clients = res["clients"]
    depots = res["depots"]
    vehicles = res["vehicles"]
    routes = res["routes"]
    stats = res["stats"]

    unit = res.get("emission_unit", "kg CO2-eq")
    cat_name = res.get("emission_category", "Changement climatique")

    plt.style.use("ggplot")
    fig = plt.figure(figsize=(16, 9))
    gs = fig.add_gridspec(1, 2, width_ratios=[2.4, 1.1], left=0.03, right=0.98, top=0.94, bottom=0.04, wspace=0.05)

    ax = fig.add_subplot(gs[0])
    ax_p = fig.add_subplot(gs[1])
    ax_p.axis("off")

    ax.set_facecolor("#F2F4F7")
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_visible(False)

    palette = [
        "#1F77B4", "#2CA02C", "#FF7F0E", "#9467BD", "#8C564B",
        "#E377C2", "#17BECF", "#BCBD22", "#D62728", "#3366CC"
    ]

    route_colors = {}
    for idx, (k, r_info) in enumerate(routes.items()):
        path = r_info["path"]
        col = palette[idx % len(palette)]
        route_colors[k] = col
        xs = [coords[n][0] for n in path]
        ys = [coords[n][1] for n in path]

        ax.plot(xs, ys, color=col, linewidth=2.0, alpha=0.75, zorder=5)

        for step in range(len(path) - 1):
            n1, n2 = path[step], path[step + 1]
            p1, p2 = coords[n1], coords[n2]
            dx = p2[0] - p1[0]
            dy = p2[1] - p1[1]
            seg_len = (dx**2 + dy**2)**0.5
            if seg_len > 1.5:
                ax.annotate(
                    "",
                    xy=(p1[0] + 0.55 * dx, p1[1] + 0.55 * dy),
                    xytext=(p1[0] + 0.45 * dx, p1[1] + 0.45 * dy),
                    arrowprops=dict(arrowstyle="->", color=col, lw=1.6, mutation_scale=10),
                    zorder=6
                )

    client_xs = [coords[c][0] for c in clients]
    client_ys = [coords[c][1] for c in clients]
    ax.scatter(client_xs, client_ys, c="#2B5C8F", s=45, marker="o", edgecolors="white", linewidth=0.8, zorder=10, label=f"Clients ({len(clients)})")

    if len(clients) <= 25:
        for c_id in clients:
            pt = coords[c_id]
            ax.text(pt[0], pt[1] - 1.2, str(c_id), fontsize=7, ha="center", va="top", color="#222222", zorder=11)

    for d_id in depots:
        pt = coords[d_id]
        ax.scatter(pt[0], pt[1], c="#D90429", marker="s", s=280, edgecolors="black", linewidth=1.2, zorder=15)
        ax.text(
            pt[0], pt[1] + 2.2, d_id,
            fontsize=8.5, fontweight="bold", ha="center", va="bottom",
            bbox=dict(facecolor="white", alpha=0.85, edgecolor="#D90429", boxstyle="round,pad=0.2"),
            zorder=16
        )

    ax.scatter([], [], c="#D90429", marker="s", s=100, label=f"Dépôts ({len(depots)})")
    ax.legend(loc="upper left", frameon=True, facecolor="white", edgecolor="#D0D5DD", fontsize=8.5)
    ax.set_title(title, fontsize=13.5, fontweight="bold", pad=10)

    ax_p.add_patch(
        FancyBboxPatch((0.01, 0.01), 0.98, 0.98, boxstyle="round,pad=0.015",
                       facecolor="#F8FAFC", edgecolor="#CBD5E1", lw=1.2,
                       transform=ax_p.transAxes, zorder=0, clip_on=False)
    )

    y = 0.97
    y = _panel_section(ax_p, y, "Indicateur & Contexte")
    y = _panel_kv(ax_p, y, "Impact analysé", cat_name, bold_val=True)
    y = _panel_kv(ax_p, y, "Demande totale", f"{stats['total_demand']:.1f} m³")
    y = _panel_kv(ax_p, y, "Nombre de clients", f"{len(clients)}")
    y -= 0.006

    y = _panel_section(ax_p, y, "Bilan Environnemental", color="#B91C1C")
    y = _panel_kv(ax_p, y, "Émissions totales (Z)", f"{stats['total_cost']:.2f} {unit}", key_color="#1E293B", val_color="#B91C1C", bold_val=True)
    y = _panel_kv(ax_p, y, "Distance globale", f"{stats['total_dist']:.1f} km")
    y = _panel_kv(ax_p, y, "Véhicules mobilisés", f"{stats['used_vehicles']} / {len(vehicles)}")
    y = _panel_kv(ax_p, y, "Taux remplissage", f"{stats['avg_fill_rate']:.1f} %", bold_val=True)
    y -= 0.006

    y = _panel_section(ax_p, y, "Véhicules Utilisés")
    n_routes = len(routes)
    lh_veh = 0.028 if n_routes <= 7 else max(0.021, 0.22 / n_routes)
    font_veh = 8.5 if n_routes <= 7 else 8.0

    for k, r_info in routes.items():
        col = route_colors.get(k, "#333333")
        v_name = _format_vehicle_label(k, r_info, vehicles)
        load_text = f"{r_info['load']:.1f}/{r_info['capacity']:.0f} m³ ({r_info['distance']:.0f} km)"

        ax_p.scatter(0.06, y - (lh_veh * 0.35), color=col, s=32, transform=ax_p.transAxes, zorder=5)
        ax_p.text(0.09, y, v_name, transform=ax_p.transAxes, ha="left", va="top", fontsize=font_veh, color="#222222")
        ax_p.text(0.94, y, load_text, transform=ax_p.transAxes, ha="right", va="top", fontsize=font_veh, color="#111111", fontweight="bold")
        y -= lh_veh

    y -= 0.006
    y = _panel_section(ax_p, y, "Performance Solveur")
    status_label = "Optimal" if res.get("status") == GRB.OPTIMAL else ("Temps limite" if res.get("status") == GRB.TIME_LIMIT else f"Code {res.get('status')}")
    y = _panel_kv(ax_p, y, "Statut", status_label)
    y = _panel_kv(ax_p, y, "Temps calcul", f"{res.get('runtime', 0):.2f} s")
    gap_val = f"{res['mip_gap'] * 100:.2f} %" if res.get("mip_gap") is not None else "0.00 %"
    y = _panel_kv(ax_p, y, "MIP Gap", gap_val)

    plt.show()