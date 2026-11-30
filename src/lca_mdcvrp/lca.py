"""Life Cycle Assessment (LCA / ACV) matrix calculations based on Ecoinvent data."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from lca_mdcvrp.config import (
    DEFAULT_AVERAGE_LOADS,
    DEFAULT_CATEGORY,
    ECOINVENT_COLUMN_PATTERNS,
    IMPACT_CATEGORIES,
    IMPACT_CATEGORY_MAP,
)
from lca_mdcvrp.solver import OptimizationResult


@dataclass(frozen=True)
class LcaSummary:
    """Multi-criteria LCA evaluation results for an optimized routing solution."""

    distance_by_type: dict[str, float]
    tkm_by_type: dict[str, float]
    total_distance: float
    total_tkm: float
    impacts: dict[str, tuple[float, str]]
    formatted_impacts: list[tuple[str, str]]


def _parse_ecoinvent_sheet(excel_path: Path, sheet_name: str) -> pd.DataFrame:
    """Extract the numeric Ecoinvent matrix starting at column C of a worksheet."""
    raw = (
        pd.read_excel(excel_path, sheet_name=sheet_name, skiprows=1)
        .iloc[:, 2:]
        .dropna(how="all")
    )
    table = raw.iloc[1:].copy()
    table.columns = raw.iloc[0].values
    return table.iloc[:, 1:].astype(float)


def _map_vehicle_columns(columns: pd.Index) -> dict[str, str]:
    """Match Ecoinvent process column headers to internal vehicle class identifiers."""
    mapping: dict[str, str] = {}
    for vehicle_type, pattern in ECOINVENT_COLUMN_PATTERNS.items():
        matches = [col for col in columns if pattern in str(col).lower()]
        if len(matches) != 1:
            raise ValueError(
                f"Expected exactly 1 Ecoinvent column matching '{pattern}' for '{vehicle_type}', "
                f"found {len(matches)}."
            )
        mapping[vehicle_type] = matches[0]
    return mapping


def compute_impact_matrix(excel_path: str | Path) -> pd.DataFrame:
    """Compute the LCIA impact matrix (impact per tonne-kilometre) for all vehicle classes.

    Performs the standard LCA matrix product `C^T @ B`, where `B` is the LCI elementary flow
    matrix (emissions & extractions per t·km) and `C` is the LCIA characterization matrix.

    Args:
        excel_path: Path to the Excel workbook containing Ecoinvent LCI and LCIA sheets.

    Returns:
        DataFrame indexed by impact category name with columns corresponding to vehicle types
        (`van_diesel`, `van_elec`, `truck_small`, `truck_medium`, `truck_large`), expressed in
        impact units per `t·km`.
    """
    path = Path(excel_path)
    emissions_df = _parse_ecoinvent_sheet(path, "Facteurs d'émission extractions")
    characterization_df = _parse_ecoinvent_sheet(path, "Facteurs de caractérisation")

    raw_impacts = characterization_df.T @ emissions_df
    col_map = _map_vehicle_columns(emissions_df.columns)

    impact_matrix = pd.DataFrame(
        {vtype: raw_impacts[col] for vtype, col in col_map.items()},
        index=raw_impacts.index,
    )
    return impact_matrix


def resolve_average_loads(average_loads: dict[str, float] | None = None) -> dict[str, float]:
    """Merge optional load-factor overrides onto the default Ecoinvent/case-study load factors."""
    merged = dict(DEFAULT_AVERAGE_LOADS)
    if average_loads:
        merged.update(average_loads)
    return merged


def get_emission_factors_per_km(
    impact_matrix: pd.DataFrame,
    category: str = DEFAULT_CATEGORY,
    average_loads: dict[str, float] | None = None,
) -> tuple[dict[str, float], str]:
    """Convert per-t·km impact factors into per-km routing costs for a given impact category.

    Args:
        impact_matrix: DataFrame returned by `compute_impact_matrix`.
        category: Target environmental impact category (row label in `impact_matrix`).
        average_loads: Optional override of average freight loads (metric tons) by vehicle class.

    Returns:
        Tuple `(cost_per_km, unit)` where `cost_per_km` maps each vehicle class to its impact
        per kilometre driven.
    """
    if category not in impact_matrix.index:
        valid = ", ".join(impact_matrix.index)
        raise ValueError(f"Unknown impact category '{category}'. Valid options: {valid}")

    loads = resolve_average_loads(average_loads)
    cost_per_km = {
        vtype: float(impact_matrix.loc[category, vtype]) * loads[vtype]
        for vtype in loads
    }
    spec = IMPACT_CATEGORY_MAP.get(category)
    unit = spec.unit if spec else "impact-eq"
    return cost_per_km, unit


def evaluate_lca_impacts(
    result: OptimizationResult,
    impact_matrix: pd.DataFrame,
    average_loads: dict[str, float] | None = None,
) -> LcaSummary:
    """Compute reference flows (km, t·km) and all 4 LCA impact scores for a routing solution.

    Args:
        result: Solved MDCVRP result containing active vehicle routes.
        impact_matrix: Precomputed impact matrix per `t·km`.
        average_loads: Optional override of average freight load factors (metric tons).

    Returns:
        `LcaSummary` aggregating fleet distances, tonne-kilometres, and multi-criteria impacts.
    """
    loads = resolve_average_loads(average_loads)
    distance_by_type = {vtype: 0.0 for vtype in loads}

    for route in result.routes.values():
        if route.vehicle_type not in distance_by_type:
            raise ValueError(f"Unrecognized vehicle type '{route.vehicle_type}' in route results.")
        distance_by_type[route.vehicle_type] += route.distance

    tkm_by_type = {vtype: distance_by_type[vtype] * loads[vtype] for vtype in loads}

    impacts: dict[str, tuple[float, str]] = {}
    formatted_impacts: list[tuple[str, str]] = []

    for spec in IMPACT_CATEGORIES:
        costs_per_km, unit = get_emission_factors_per_km(
            impact_matrix,
            category=spec.column_name,
            average_loads=loads,
        )
        score = sum(distance_by_type[vtype] * costs_per_km[vtype] for vtype in loads)
        impacts[spec.column_name] = (score, unit)
        formatted_impacts.append((spec.short_label, f"{spec.value_format.format(score)} {unit}"))

    return LcaSummary(
        distance_by_type=distance_by_type,
        tkm_by_type=tkm_by_type,
        total_distance=sum(distance_by_type.values()),
        total_tkm=sum(tkm_by_type.values()),
        impacts=impacts,
        formatted_impacts=formatted_impacts,
    )


def format_lca_report(summary: LcaSummary) -> str:
    """Format a console-friendly report of reference flows and multi-criteria LCA impacts."""
    lines = ["", "=== BILAN DES FLUX DE RÉFÉRENCE (SCÉNARIO OPTIMISÉ) ==="]
    for vtype, dist in summary.distance_by_type.items():
        if dist > 0:
            lines.append(
                f"  - {vtype:14s} : {dist:6.1f} km  |  {summary.tkm_by_type[vtype]:6.1f} t.km"
            )
    lines.append(
        f"  TOTAL            : {summary.total_distance:6.1f} km  |  {summary.total_tkm:6.1f} t.km"
    )

    lines.append("")
    lines.append("=== BILAN MULTICRITÈRE ACV (4 CATÉGORIES D'IMPACT) ===")
    for spec in IMPACT_CATEGORIES:
        score, unit = summary.impacts[spec.column_name]
        lines.append(f"  - {spec.column_name:48s} : {score:.4e} {unit}")

    return "\n".join(lines)
