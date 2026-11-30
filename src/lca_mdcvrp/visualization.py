"""Matplotlib route map and KPI/LCA dashboard visualization for MDCVRP solutions."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
from gurobipy import GRB
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.patches import FancyBboxPatch

from lca_mdcvrp.config import VEHICLE_LABELS, VEHICLE_PLURAL_LABELS
from lca_mdcvrp.lca import LcaSummary
from lca_mdcvrp.solver import OptimizationResult, RouteResult

_HEADER_COLOR = "#1F3864"
_ROUTE_PALETTE = [
    "#1F77B4",
    "#2CA02C",
    "#FF7F0E",
    "#9467BD",
    "#8C564B",
    "#E377C2",
    "#17BECF",
    "#BCBD22",
    "#D62728",
    "#3366CC",
]


def _draw_panel_section(
    ax: Axes,
    y: float,
    title: str,
    *,
    color: str = _HEADER_COLOR,
    line_height: float = 0.030,
    separator_offset: float = 0.006,
) -> float:
    """Render a section heading with a horizontal rule inside the KPI side panel."""
    ax.text(
        0.5,
        y,
        title.upper(),
        transform=ax.transAxes,
        ha="center",
        va="top",
        fontsize=8.8,
        fontweight="bold",
        color=color,
    )
    y -= line_height
    ax.plot(
        [0.04, 0.96],
        [y + separator_offset, y + separator_offset],
        transform=ax.transAxes,
        color=color,
        lw=1,
        alpha=0.4,
    )
    return y


def _draw_panel_kv(
    ax: Axes,
    y: float,
    key: str,
    val: object,
    *,
    line_height: float = 0.023,
    key_color: str = "#505050",
    val_color: str = "#111111",
    bold_val: bool = False,
) -> float:
    """Render a left/right key-value row inside the KPI side panel."""
    ax.text(0.06, y, key, transform=ax.transAxes, ha="left", va="top", fontsize=8.0, color=key_color)
    ax.text(
        0.94,
        y,
        str(val),
        transform=ax.transAxes,
        ha="right",
        va="top",
        fontsize=8.0,
        color=val_color,
        fontweight="bold" if bold_val else "normal",
    )
    return y - line_height


def _format_vehicle_label(route: RouteResult) -> str:
    """Build a concise legend entry for an active vehicle route."""
    type_label = VEHICLE_LABELS.get(route.vehicle_type, route.vehicle_type)
    short_id = route.vehicle_id.split("_")[0] if "_" in route.vehicle_id else route.vehicle_id
    depot_short = route.depot.replace("Ikea ", "")
    if type_label == short_id:
        return f"{short_id} ({depot_short})"
    return f"{type_label} ({short_id} - {depot_short})"


def _format_solver_status(status: int) -> str:
    if status == GRB.OPTIMAL:
        return "Optimal"
    if status == GRB.TIME_LIMIT:
        return "Temps limite"
    return f"Code {status}"


def visualize_mdcvrp(
    result: OptimizationResult,
    *,
    lca_summary: LcaSummary | None = None,
    category: str | None = None,
    unit: str = "",
    title: str = "Optimisation Logistique MDCVRP",
    save_path: str | Path | None = None,
    show: bool = True,
) -> Figure | None:
    """Plot the optimized delivery routes alongside an operational and LCA summary panel.

    Args:
        result: Solved MDCVRP optimization result.
        lca_summary: Optional multi-criteria LCA evaluation to display in the dashboard panel.
        category: Name of the optimized objective/impact category.
        unit: Unit string for the primary objective (used when `lca_summary` is omitted).
        title: Main chart title.
        save_path: Optional file path to export the figure (e.g., PNG at 200 DPI).
        show: Whether to display the figure interactively via `plt.show()`.

    Returns:
        The created Matplotlib `Figure`, or `None` if no feasible solution was found.
    """
    if result.sol_count == 0:
        print(f"Aucune solution réalisable trouvée (Statut solveur : {result.status}).")
        return None

    coords = result.coords
    clients = result.clients
    depots = result.depots
    vehicles = result.vehicles
    routes = result.routes
    stats = result.stats

    plt.style.use("ggplot")
    fig = plt.figure(figsize=(16, 9.5))
    grid = fig.add_gridspec(
        1,
        2,
        width_ratios=[2.3, 1.15],
        left=0.03,
        right=0.98,
        top=0.94,
        bottom=0.04,
        wspace=0.05,
    )

    ax_map = fig.add_subplot(grid[0])
    ax_panel = fig.add_subplot(grid[1])
    ax_panel.axis("off")

    ax_map.set_facecolor("#F2F4F7")
    ax_map.set_xticks([])
    ax_map.set_yticks([])
    for spine in ax_map.spines.values():
        spine.set_visible(False)

    # Plot routes with directional midpoint arrows.
    route_colors: dict[str, str] = {}
    for idx, (vehicle_id, route) in enumerate(routes.items()):
        color = _ROUTE_PALETTE[idx % len(_ROUTE_PALETTE)]
        route_colors[vehicle_id] = color
        xs = [coords[node][0] for node in route.path]
        ys = [coords[node][1] for node in route.path]

        ax_map.plot(xs, ys, color=color, linewidth=2.0, alpha=0.75, zorder=5)

        for step in range(len(route.path) - 1):
            p1 = coords[route.path[step]]
            p2 = coords[route.path[step + 1]]
            dx = p2[0] - p1[0]
            dy = p2[1] - p1[1]
            if (dx * dx + dy * dy) ** 0.5 > 1.5:
                ax_map.annotate(
                    "",
                    xy=(p1[0] + 0.55 * dx, p1[1] + 0.55 * dy),
                    xytext=(p1[0] + 0.45 * dx, p1[1] + 0.45 * dy),
                    arrowprops=dict(arrowstyle="->", color=color, lw=1.6, mutation_scale=10),
                    zorder=6,
                )

    # Plot clients and depots.
    client_xs = [coords[cid][0] for cid in clients]
    client_ys = [coords[cid][1] for cid in clients]
    ax_map.scatter(
        client_xs,
        client_ys,
        c="#2B5C8F",
        s=45,
        marker="o",
        edgecolors="white",
        linewidth=0.8,
        zorder=10,
        label=f"Clients ({len(clients)})",
    )

    for depot_id in depots:
        pt = coords[depot_id]
        ax_map.scatter(
            pt[0],
            pt[1],
            c="#D90429",
            marker="s",
            s=280,
            edgecolors="black",
            linewidth=1.2,
            zorder=15,
        )
        ax_map.text(
            pt[0],
            pt[1] + 2.2,
            depot_id,
            fontsize=8.5,
            fontweight="bold",
            ha="center",
            va="bottom",
            bbox=dict(
                facecolor="white",
                alpha=0.85,
                edgecolor="#D90429",
                boxstyle="round,pad=0.2",
            ),
            zorder=16,
        )

    ax_map.scatter([], [], c="#D90429", marker="s", s=100, label=f"Dépôts ({len(depots)})")
    ax_map.legend(loc="upper left", frameon=True, facecolor="white", edgecolor="#D0D5DD", fontsize=8.5)
    ax_map.set_title(title, fontsize=13.5, fontweight="bold", pad=10)

    # Side KPI / LCA dashboard container.
    ax_panel.add_patch(
        FancyBboxPatch(
            (0.01, 0.01),
            0.98,
            0.98,
            boxstyle="round,pad=0.015",
            facecolor="#F8FAFC",
            edgecolor="#CBD5E1",
            lw=1.2,
            transform=ax_panel.transAxes,
            zorder=0,
            clip_on=False,
        )
    )

    y = 0.975
    y = _draw_panel_section(ax_panel, y, "Contexte & Flotte")
    y = _draw_panel_kv(
        ax_panel,
        y,
        "Objectif optimisé",
        category or "Coût de transport",
        bold_val=True,
    )
    y = _draw_panel_kv(
        ax_panel,
        y,
        "Demande / Clients",
        f"{stats.total_demand:.1f} m³ ({len(clients)} clients)",
    )
    y = _draw_panel_kv(
        ax_panel,
        y,
        "Distance / Remplissage",
        f"{stats.total_distance:.1f} km | {stats.avg_fill_rate:.1f} %",
        bold_val=True,
    )
    if lca_summary is None:
        unit_suffix = f" {unit}" if unit else ""
        y = _draw_panel_kv(
            ax_panel,
            y,
            "Coût total (Z)",
            f"{stats.total_cost:.2f}{unit_suffix}",
            val_color="#B91C1C",
            bold_val=True,
        )
    y -= 0.004

    if lca_summary is not None:
        y = _draw_panel_section(ax_panel, y, "Flux de Référence (t.km)", color="#0051BA")
        for vtype, label in VEHICLE_PLURAL_LABELS.items():
            tkm_val = lca_summary.tkm_by_type.get(vtype, 0.0)
            dist_val = lca_summary.distance_by_type.get(vtype, 0.0)
            if tkm_val > 0:
                y = _draw_panel_kv(ax_panel, y, label, f"{tkm_val:.1f} t.km ({dist_val:.0f} km)")
        y = _draw_panel_kv(
            ax_panel,
            y,
            "Flux total",
            f"{lca_summary.total_tkm:.1f} t.km",
            val_color="#0051BA",
            bold_val=True,
        )
        y -= 0.004

        y = _draw_panel_section(ax_panel, y, "Bilan Multicritère ACV", color="#B91C1C")
        for idx_imp, (imp_label, imp_str) in enumerate(lca_summary.formatted_impacts):
            y = _draw_panel_kv(
                ax_panel,
                y,
                imp_label,
                imp_str,
                val_color="#B91C1C" if idx_imp == 0 else "#111111",
                bold_val=(idx_imp == 0),
            )
        y -= 0.004

    y = _draw_panel_section(
        ax_panel,
        y,
        f"Véhicules Utilisés ({stats.used_vehicles}/{len(vehicles)})",
    )
    n_routes = len(routes)
    lh_veh = min(0.022, 0.25 / max(n_routes, 1))
    font_veh = 7.6

    for vehicle_id, route in routes.items():
        col = route_colors.get(vehicle_id, "#333333")
        veh_label = _format_vehicle_label(route)
        load_text = f"{route.load:.1f}/{route.capacity:.0f} m³ ({route.distance:.0f} km)"

        ax_panel.scatter(
            0.06,
            y - (lh_veh * 0.35),
            color=col,
            s=28,
            transform=ax_panel.transAxes,
            zorder=5,
        )
        ax_panel.text(
            0.09,
            y,
            veh_label,
            transform=ax_panel.transAxes,
            ha="left",
            va="top",
            fontsize=font_veh,
            color="#222222",
        )
        ax_panel.text(
            0.94,
            y,
            load_text,
            transform=ax_panel.transAxes,
            ha="right",
            va="top",
            fontsize=font_veh,
            color="#111111",
            fontweight="bold",
        )
        y -= lh_veh

    y -= 0.004
    y = _draw_panel_section(ax_panel, y, "Performance Solveur")
    status_label = _format_solver_status(result.status)
    runtime_str = f"{result.runtime:.2f} s" if result.runtime < 10 else f"{result.runtime:.0f} s"
    gap_str = f"{result.mip_gap * 100:.1f} %" if result.mip_gap is not None else "0.0 %"
    _draw_panel_kv(
        ax_panel,
        y,
        "Statut / Temps / Gap",
        f"{status_label} | {runtime_str} | {gap_str}",
    )

    if save_path is not None:
        output_path = Path(save_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(output_path, dpi=200, bbox_inches="tight")

    if show:
        plt.show()
    else:
        plt.close(fig)

    return fig
