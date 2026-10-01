import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from gurobipy import GRB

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