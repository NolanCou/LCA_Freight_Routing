"""Unit tests for Ecoinvent LCA matrix calculations, projection, and data loading."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from lca_mdcvrp.config import (  # noqa: E402
    DEFAULT_AVERAGE_LOADS,
    DEFAULT_CATEGORY,
    DEFAULT_DATA_PATH,
    IMPACT_CATEGORIES,
    PARIS_REF_LAT,
    PARIS_REF_LON,
    POSTAL_CENTROIDS,
)
from lca_mdcvrp.data_loader import (  # noqa: E402
    geocode_address,
    load_case_study_data,
    project_coords,
)
from lca_mdcvrp.lca import (  # noqa: E402
    compute_impact_matrix,
    evaluate_lca_impacts,
    format_lca_report,
    get_emission_factors_per_km,
)
from lca_mdcvrp.solver import OptimizationResult, RouteResult, SolverStats  # noqa: E402


class TestLcaAndDataLoader(unittest.TestCase):
    """Tests for Ecoinvent LCI/LCIA parsing and spatial preprocessing."""

    def test_impact_matrix_shape_and_positivity(self) -> None:
        matrix = compute_impact_matrix(DEFAULT_DATA_PATH)
        expected_categories = {spec.column_name for spec in IMPACT_CATEGORIES}
        expected_vehicles = set(DEFAULT_AVERAGE_LOADS.keys())

        self.assertEqual(set(matrix.index), expected_categories)
        self.assertEqual(set(matrix.columns), expected_vehicles)
        self.assertTrue((matrix.values > 0).all())

    def test_emission_factors_per_km_scaling(self) -> None:
        matrix = compute_impact_matrix(DEFAULT_DATA_PATH)
        factors_default, unit = get_emission_factors_per_km(matrix, category=DEFAULT_CATEGORY)
        factors_double, _ = get_emission_factors_per_km(
            matrix,
            category=DEFAULT_CATEGORY,
            average_loads={"van_elec": DEFAULT_AVERAGE_LOADS["van_elec"] * 2.0},
        )

        self.assertEqual(unit, "kg CO2-eq")
        self.assertAlmostEqual(factors_double["van_elec"], 2.0 * factors_default["van_elec"], places=9)
        self.assertAlmostEqual(factors_double["truck_large"], factors_default["truck_large"], places=9)

    def test_evaluate_lca_impacts_and_report(self) -> None:
        matrix = compute_impact_matrix(DEFAULT_DATA_PATH)
        dummy_route = RouteResult(
            vehicle_id="V1_van_elec",
            vehicle_type="van_elec",
            depot="Châtres",
            path=["Châtres", "C1", "Châtres"],
            distance=100.0,
            cost=5.0,
            load=4.0,
            capacity=6.0,
            fill_rate=66.7,
            cost_per_km=0.05,
        )
        dummy_result = OptimizationResult(
            model=None,  # type: ignore[arg-type]
            status=2,
            sol_count=1,
            runtime=1.0,
            mip_gap=0.0,
            obj_val=5.0,
            routes={"V1_van_elec": dummy_route},
            coords={},
            clients={},
            depots={},
            vehicles={},
            stats=SolverStats(5.0, 100.0, 4.0, 6.0, 6.0, 1, 1, 66.7),
        )

        summary = evaluate_lca_impacts(dummy_result, matrix)
        expected_tkm = 100.0 * DEFAULT_AVERAGE_LOADS["van_elec"]
        self.assertAlmostEqual(summary.total_distance, 100.0, places=6)
        self.assertAlmostEqual(summary.total_tkm, expected_tkm, places=6)
        self.assertEqual(len(summary.impacts), 4)

        report = format_lca_report(summary)
        self.assertIn("van_elec", report)
        self.assertIn("Changement climatique", report)

    def test_project_coords_origin(self) -> None:
        x_km, y_km = project_coords(PARIS_REF_LAT, PARIS_REF_LON)
        self.assertAlmostEqual(x_km, 0.0, places=9)
        self.assertAlmostEqual(y_km, 0.0, places=9)

    def test_offline_geocoding_prefers_postal_code_over_street_number(self) -> None:
        # Street number is "75", postal code is "92290" -> must resolve to Hauts-de-Seine (92).
        coords = geocode_address("75 Rue de la Gare, 92290 Châtenay-Malabry", offline=True)
        self.assertEqual(coords, POSTAL_CENTROIDS["92"])

    def test_load_case_study_data_offline(self) -> None:
        clients, depots, vehicles, _, unit = load_case_study_data(
            DEFAULT_DATA_PATH,
            offline=True,
            cache_path=None,
        )
        self.assertEqual(len(clients), 50)
        self.assertEqual(len(depots), 5)
        self.assertEqual(len(vehicles), 27)
        self.assertEqual(unit, "kg CO2-eq")


if __name__ == "__main__":
    unittest.main()
