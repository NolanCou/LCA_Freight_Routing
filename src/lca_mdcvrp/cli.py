"""Command-line interface for running the IKEA Île-de-France LCA-MDCVRP case study."""

from __future__ import annotations

import argparse
from pathlib import Path

from lca_mdcvrp.config import (
    DEFAULT_AVERAGE_LOADS,
    DEFAULT_CATEGORY,
    DEFAULT_DATA_PATH,
    IMPACT_CATEGORIES,
)
from lca_mdcvrp.data_loader import load_case_study_data
from lca_mdcvrp.lca import evaluate_lca_impacts, format_lca_report
from lca_mdcvrp.solver import solve_mdcvrp
from lca_mdcvrp.visualization import visualize_mdcvrp


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser for the LCA-MDCVRP case study CLI."""
    valid_categories = [spec.column_name for spec in IMPACT_CATEGORIES]
    parser = argparse.ArgumentParser(
        description=(
            "Optimize last-mile freight delivery routes (MDCVRP) under Life Cycle "
            "Assessment (LCA) environmental impact objectives."
        )
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=DEFAULT_DATA_PATH,
        help="Path to the Excel dataset containing client deliveries and Ecoinvent tables.",
    )
    parser.add_argument(
        "--category",
        type=str,
        default=DEFAULT_CATEGORY,
        choices=valid_categories,
        help="Environmental impact category minimized by the MILP objective.",
    )
    parser.add_argument(
        "--time-limit",
        type=float,
        default=300.0,
        help="Gurobi solver time limit in seconds (default: 300).",
    )
    parser.add_argument(
        "--mip-gap",
        type=float,
        default=0.05,
        help="Target relative MIP optimality gap (default: 0.05).",
    )
    parser.add_argument(
        "--threads",
        type=int,
        default=0,
        help="Number of Gurobi threads (0 = automatic).",
    )
    parser.add_argument(
        "--van-diesel-load",
        type=float,
        default=DEFAULT_AVERAGE_LOADS["van_diesel"],
        help="Average payload in metric tons for diesel vans (for sensitivity analysis).",
    )
    parser.add_argument(
        "--van-elec-load",
        type=float,
        default=DEFAULT_AVERAGE_LOADS["van_elec"],
        help="Average payload in metric tons for electric vans (for sensitivity analysis).",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Skip BAN API calls and rely on cached coordinates or departmental centroids.",
    )
    parser.add_argument(
        "--save-fig",
        type=Path,
        default=None,
        help="Optional output path to save the route & LCA dashboard figure as PNG.",
    )
    parser.add_argument(
        "--no-show",
        action="store_true",
        help="Do not open an interactive Matplotlib window (useful for headless runs).",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress Gurobi solver log output.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the full LCA-MDCVRP workflow from data ingestion to visualization."""
    args = build_parser().parse_args(argv)
    average_loads = {
        "van_diesel": args.van_diesel_load,
        "van_elec": args.van_elec_load,
    }

    clients, depots, vehicles, impact_matrix, unit = load_case_study_data(
        args.data,
        category=args.category,
        average_loads=average_loads,
        offline=args.offline,
    )

    result = solve_mdcvrp(
        clients=clients,
        depots=depots,
        vehicles=vehicles,
        time_limit=args.time_limit,
        mip_gap=args.mip_gap,
        output_flag=0 if args.quiet else 1,
        threads=args.threads,
    )

    if result.sol_count == 0:
        print(f"No feasible solution found (Gurobi status: {result.status}).")
        return 1

    lca_summary = evaluate_lca_impacts(
        result,
        impact_matrix,
        average_loads=average_loads,
    )
    print(format_lca_report(lca_summary))

    visualize_mdcvrp(
        result,
        lca_summary=lca_summary,
        category=args.category,
        unit=unit,
        title=f"Optimisation MDCVRP - {args.category}",
        save_path=args.save_fig,
        show=not args.no_show,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
