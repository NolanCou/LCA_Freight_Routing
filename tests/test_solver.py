"""Unit tests verifying MDCVRP MILP feasibility, invariants, and validation."""

from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

from gurobipy import GRB

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from lca_mdcvrp.solver import solve_mdcvrp  # noqa: E402


class TestMdcvrpSolver(unittest.TestCase):
    """Tests for the heterogeneous multi-depot CVRP MILP formulation."""

    def setUp(self) -> None:
        self.depots = {
            "D1": {"x": 0.0, "y": 0.0},
            "D2": {"x": 20.0, "y": 0.0},
        }
        self.clients = {
            "C1": {"x": 2.0, "y": 3.0, "demand": 4.0},
            "C2": {"x": 4.0, "y": 1.0, "demand": 5.0},
            "C3": {"x": 18.0, "y": 2.0, "demand": 6.0},
            "C4": {"x": 21.0, "y": 4.0, "demand": 3.0},
            "C5": {"x": 10.0, "y": 5.0, "demand": 5.0},
        }
        self.vehicles = {
            "V1_small": {"depot": "D1", "capacity": 10.0, "cost_per_km": 1.0},
            "V2_large": {"depot": "D1", "capacity": 15.0, "cost_per_km": 1.5},
            "V3_small": {"depot": "D2", "capacity": 10.0, "cost_per_km": 1.0},
            "V4_large": {"depot": "D2", "capacity": 15.0, "cost_per_km": 1.5},
        }

    def test_optimal_solution_satisfies_all_routing_invariants(self) -> None:
        result = solve_mdcvrp(
            clients=self.clients,
            depots=self.depots,
            vehicles=self.vehicles,
            time_limit=30.0,
            mip_gap=0.0,
            output_flag=0,
        )

        self.assertEqual(result.status, GRB.OPTIMAL)
        self.assertGreater(result.sol_count, 0)
        self.assertIsNotNone(result.obj_val)

        visited_clients: list[str] = []
        for vehicle_id, route in result.routes.items():
            depot = self.vehicles[vehicle_id]["depot"]
            # Every route must start and end at its assigned depot without cycles.
            self.assertEqual(route.path[0], depot)
            self.assertEqual(route.path[-1], depot)
            route_clients = route.path[1:-1]
            self.assertEqual(len(route_clients), len(set(route_clients)))
            visited_clients.extend(route_clients)

            # Vehicle capacity must never be exceeded.
            expected_load = sum(self.clients[c]["demand"] for c in route_clients)
            self.assertAlmostEqual(route.load, expected_load, places=6)
            self.assertLessEqual(route.load, route.capacity + 1e-6)

            # Reconstructed Euclidean distance and cost must match coordinates.
            expected_dist = sum(
                math.hypot(
                    result.coords[route.path[i]][0] - result.coords[route.path[i + 1]][0],
                    result.coords[route.path[i]][1] - result.coords[route.path[i + 1]][1],
                )
                for i in range(len(route.path) - 1)
            )
            self.assertAlmostEqual(route.distance, expected_dist, places=6)
            self.assertAlmostEqual(
                route.cost,
                expected_dist * self.vehicles[vehicle_id]["cost_per_km"],
                places=6,
            )

        # Every client must be visited exactly once across the entire fleet.
        self.assertEqual(sorted(visited_clients), sorted(self.clients.keys()))
        self.assertAlmostEqual(result.stats.total_cost, result.obj_val, places=5)

    def test_heavy_client_assigned_only_to_compatible_vehicle(self) -> None:
        depots = {"D1": {"x": 0.0, "y": 0.0}}
        clients = {"C_heavy": {"x": 10.0, "y": 0.0, "demand": 12.0}}
        vehicles = {
            "V_van": {"depot": "D1", "capacity": 6.0, "cost_per_km": 0.1},
            "V_truck": {"depot": "D1", "capacity": 25.0, "cost_per_km": 2.0},
        }
        result = solve_mdcvrp(clients, depots, vehicles, output_flag=0, mip_gap=0.0)

        self.assertEqual(result.status, GRB.OPTIMAL)
        self.assertEqual(list(result.routes.keys()), ["V_truck"])
        self.assertAlmostEqual(result.routes["V_truck"].distance, 20.0, places=6)
        self.assertAlmostEqual(result.stats.total_cost, 40.0, places=6)

    def test_validation_rejects_oversized_demand(self) -> None:
        depots = {"D1": {"x": 0.0, "y": 0.0}}
        clients = {"C1": {"x": 5.0, "y": 0.0, "demand": 100.0}}
        vehicles = {"V1": {"depot": "D1", "capacity": 25.0, "cost_per_km": 1.0}}

        with self.assertRaises(ValueError):
            solve_mdcvrp(clients, depots, vehicles, output_flag=0)

    def test_validation_rejects_unknown_depot(self) -> None:
        depots = {"D1": {"x": 0.0, "y": 0.0}}
        clients = {"C1": {"x": 5.0, "y": 0.0, "demand": 5.0}}
        vehicles = {"V1": {"depot": "D_missing", "capacity": 25.0, "cost_per_km": 1.0}}

        with self.assertRaises(ValueError):
            solve_mdcvrp(clients, depots, vehicles, output_flag=0)


if __name__ == "__main__":
    unittest.main()
