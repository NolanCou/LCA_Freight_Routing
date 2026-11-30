"""LCA-MDCVRP: Environmental Multi-Depot Capacitated Vehicle Routing Optimizer."""

from lca_mdcvrp.data_loader import load_case_study_data, project_coords
from lca_mdcvrp.lca import (
    LcaSummary,
    compute_impact_matrix,
    evaluate_lca_impacts,
    format_lca_report,
    get_emission_factors_per_km,
)
from lca_mdcvrp.solver import OptimizationResult, RouteResult, SolverStats, solve_mdcvrp
from lca_mdcvrp.visualization import visualize_mdcvrp

__all__ = [
    "LcaSummary",
    "OptimizationResult",
    "RouteResult",
    "SolverStats",
    "compute_impact_matrix",
    "evaluate_lca_impacts",
    "format_lca_report",
    "get_emission_factors_per_km",
    "load_case_study_data",
    "project_coords",
    "solve_mdcvrp",
    "visualize_mdcvrp",
]
