"""Standalone demo solving a synthetic 2-depot, 10-client heterogeneous MDCVRP instance."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from lca_mdcvrp.solver import solve_mdcvrp  # noqa: E402
from lca_mdcvrp.visualization import visualize_mdcvrp  # noqa: E402


def build_synthetic_instance() -> tuple[dict, dict, dict]:
    """Return a small 2-depot, 10-client, 4-vehicle heterogeneous MDCVRP benchmark."""
    depots = {
        "D1": {"x": 20.0, "y": 30.0},
        "D2": {"x": 75.0, "y": 65.0},
    }
    clients = {
        "C1": {"x": 12.0, "y": 42.0, "demand": 4.0},
        "C2": {"x": 25.0, "y": 58.0, "demand": 7.0},
        "C3": {"x": 32.0, "y": 18.0, "demand": 5.0},
        "C4": {"x": 42.0, "y": 68.0, "demand": 8.0},
        "C5": {"x": 52.0, "y": 32.0, "demand": 6.0},
        "C6": {"x": 68.0, "y": 82.0, "demand": 3.0},
        "C7": {"x": 78.0, "y": 28.0, "demand": 9.0},
        "C8": {"x": 82.0, "y": 52.0, "demand": 4.0},
        "C9": {"x": 90.0, "y": 18.0, "demand": 6.0},
        "C10": {"x": 86.0, "y": 74.0, "demand": 5.0},
    }
    vehicles = {
        "V1": {"depot": "D1", "capacity": 18.0, "cost_per_km": 1.20},
        "V2": {"depot": "D1", "capacity": 18.0, "cost_per_km": 1.20},
        "V3": {"depot": "D2", "capacity": 22.0, "cost_per_km": 1.55},
        "V4": {"depot": "D2", "capacity": 22.0, "cost_per_km": 1.55},
    }
    return clients, depots, vehicles


def main(argv: list[str] | None = None) -> int:
    """Solve and visualize the synthetic MDCVRP demonstration instance."""
    parser = argparse.ArgumentParser(description="Run the 10-client synthetic MDCVRP demo.")
    parser.add_argument("--save-fig", type=Path, default=None, help="Optional PNG output path.")
    parser.add_argument("--no-show", action="store_true", help="Skip interactive plot window.")
    parser.add_argument("--quiet", action="store_true", help="Suppress Gurobi solver logs.")
    args = parser.parse_args(argv)

    clients, depots, vehicles = build_synthetic_instance()
    result = solve_mdcvrp(
        clients=clients,
        depots=depots,
        vehicles=vehicles,
        time_limit=120.0,
        mip_gap=0.01,
        output_flag=0 if args.quiet else 1,
    )

    print(
        f"Solved synthetic demo: cost={result.stats.total_cost:.2f} €, "
        f"distance={result.stats.total_distance:.1f} km, "
        f"vehicles={result.stats.used_vehicles}/{result.stats.total_vehicles}"
    )

    visualize_mdcvrp(
        result,
        category="Coût de transport",
        unit="€",
        title="MDCVRP - Flotte Hétérogène Multi-Dépôt (Démo Synthétique)",
        save_path=args.save_fig,
        show=not args.no_show,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
