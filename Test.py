import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent))

from Model_opti import solve_mdcvrp
from Visualize import visualize_mdcvrp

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