"""MILP solver for the Multi-Depot Capacitated Vehicle Routing Problem (MDCVRP)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import gurobipy as gp
from gurobipy import GRB


@dataclass(frozen=True)
class RouteResult:
    """Optimized delivery route for a single active vehicle."""

    vehicle_id: str
    vehicle_type: str
    depot: str
    path: list[str]
    distance: float
    cost: float
    load: float
    capacity: float
    fill_rate: float
    cost_per_km: float


@dataclass(frozen=True)
class SolverStats:
    """Aggregated operational and utilization metrics for a solved instance."""

    total_cost: float
    total_distance: float
    total_demand: float
    total_capacity: float
    mobilized_capacity: float
    used_vehicles: int
    total_vehicles: int
    avg_fill_rate: float


@dataclass
class OptimizationResult:
    """Container holding Gurobi solver outputs, reconstructed routes, and problem context."""

    model: gp.Model
    status: int
    sol_count: int
    runtime: float
    mip_gap: float | None
    obj_val: float | None
    routes: dict[str, RouteResult]
    coords: dict[str, tuple[float, float]]
    clients: dict[str, dict[str, Any]]
    depots: dict[str, dict[str, Any]]
    vehicles: dict[str, dict[str, Any]]
    stats: SolverStats


def _extract_coords(
    node_id: str,
    clients: dict[str, dict[str, Any]],
    depots: dict[str, dict[str, Any]],
) -> tuple[float, float]:
    """Return `(x, y)` coordinates for a client or depot node."""
    node = clients[node_id] if node_id in clients else depots[node_id]
    if "x" in node and "y" in node:
        return float(node["x"]), float(node["y"])
    coords = node["coords"]
    return float(coords[0]), float(coords[1])


def _validate_inputs(
    clients: dict[str, dict[str, Any]],
    depots: dict[str, dict[str, Any]],
    vehicles: dict[str, dict[str, Any]],
) -> None:
    """Validate basic feasibility preconditions before building the MILP."""
    if not clients:
        raise ValueError("At least one client is required.")
    if not depots:
        raise ValueError("At least one depot is required.")
    if not vehicles:
        raise ValueError("At least one vehicle is required.")

    for vehicle_id, vehicle_info in vehicles.items():
        if vehicle_info["depot"] not in depots:
            raise ValueError(
                f"Vehicle '{vehicle_id}' references unknown depot '{vehicle_info['depot']}'."
            )
        if vehicle_info["capacity"] <= 0:
            raise ValueError(f"Vehicle '{vehicle_id}' must have positive capacity.")

    max_capacity = max(v["capacity"] for v in vehicles.values())
    for client_id, client_info in clients.items():
        if client_info["demand"] < 0:
            raise ValueError(f"Client '{client_id}' has negative demand.")
        if client_info["demand"] > max_capacity:
            raise ValueError(
                f"Client '{client_id}' demand ({client_info['demand']}) exceeds "
                f"maximum vehicle capacity ({max_capacity})."
            )


def _infer_vehicle_type(vehicle_id: str, vehicle_info: dict[str, Any]) -> str:
    """Resolve vehicle class name from explicit metadata or ID suffix."""
    if vehicle_info.get("type"):
        return str(vehicle_info["type"])
    if "_" in vehicle_id:
        return vehicle_id.split("_", 1)[1]
    return vehicle_id


def solve_mdcvrp(
    clients: dict[str, dict[str, Any]],
    depots: dict[str, dict[str, Any]],
    vehicles: dict[str, dict[str, Any]],
    *,
    time_limit: float = 300.0,
    mip_gap: float = 0.05,
    output_flag: int = 1,
    threads: int = 0,
    mip_focus: int = 1,
) -> OptimizationResult:
    """Solve a heterogeneous Multi-Depot Capacitated Vehicle Routing Problem via MILP.

    Mathematical formulation:
        - Decision variables:
            * `x[i, j, k] in {0, 1}`: 1 iff vehicle `k` travels directly from node `i` to `j`.
            * `u[i] in [q_i, Q_max]`: cumulative load after serving client `i` (MTZ variables).
        - Objective:
            Minimize total weighted distance `sum_{k, i, j} c_k * d_{i,j} * x[i, j, k]`,
            where `c_k` can represent either monetary cost/km or environmental impact/km.
        - Constraints:
            1. Each client is visited exactly once by a capacity-compatible vehicle.
            2. Flow conservation at every client node for every vehicle.
            3. Each vehicle departs from and returns to its assigned depot at most once.
            4. Aggregate route demand cannot exceed the vehicle's capacity.
            5. Miller-Tucker-Zemlin (MTZ) constraints eliminate subtours and bound cumulative loads.

    Args:
        clients: Mapping `{client_id: {"x": float, "y": float, "demand": float}}`
            (or `"coords": (x, y)`).
        depots: Mapping `{depot_id: {"x": float, "y": float}}` (or `"coords": (x, y)`).
        vehicles: Mapping `{vehicle_id: {"depot": str, "capacity": float, "cost_per_km": float}}`
            with optional `"type"`.
        time_limit: Maximum solver runtime in seconds.
        mip_gap: Relative optimality gap tolerance (e.g., `0.05` for 5%).
        output_flag: Gurobi console logging toggle (`1` enabled, `0` silent).
        threads: Number of solver threads (`0` lets Gurobi decide automatically).
        mip_focus: Gurobi `MIPFocus` strategy (`1` prioritizes finding feasible solutions quickly).

    Returns:
        `OptimizationResult` containing solver metadata, reconstructed routes, and summary stats.
    """
    _validate_inputs(clients, depots, vehicles)

    all_nodes = list(clients.keys()) + list(depots.keys())
    coords = {node: _extract_coords(node, clients, depots) for node in all_nodes}

    distances: dict[tuple[str, str], float] = {
        (i, j): math.hypot(coords[i][0] - coords[j][0], coords[i][1] - coords[j][1])
        for i in all_nodes
        for j in all_nodes
        if i != j
    }

    max_capacity = max(v["capacity"] for v in vehicles.values())

    model = gp.Model("MDCVRP_Heterogeneous")
    model.setParam("OutputFlag", output_flag)
    model.setParam("TimeLimit", time_limit)
    model.setParam("MIPGap", mip_gap)
    model.setParam("MIPFocus", mip_focus)
    if threads > 0:
        model.setParam("Threads", threads)

    # Pre-filter feasible clients per vehicle to prune infeasible arc variables early.
    feasible_clients: dict[str, list[str]] = {}
    valid_nodes_per_vehicle: dict[str, list[str]] = {}
    x: dict[tuple[str, str, str], gp.Var] = {}

    for vehicle_id, vehicle_info in vehicles.items():
        depot_id = vehicle_info["depot"]
        capacity = vehicle_info["capacity"]
        eligible_clients = [c for c in clients if clients[c]["demand"] <= capacity]
        feasible_clients[vehicle_id] = eligible_clients
        nodes_k = eligible_clients + [depot_id]
        valid_nodes_per_vehicle[vehicle_id] = nodes_k

        for i in nodes_k:
            for j in nodes_k:
                if i != j:
                    x[i, j, vehicle_id] = model.addVar(
                        vtype=GRB.BINARY,
                        name=f"x[{i},{j},{vehicle_id}]",
                    )

    # Continuous MTZ load tracking variables.
    u: dict[str, gp.Var] = {
        client_id: model.addVar(
            lb=clients[client_id]["demand"],
            ub=max_capacity,
            vtype=GRB.CONTINUOUS,
            name=f"u[{client_id}]",
        )
        for client_id in clients
    }

    # Objective: minimize total distance-weighted cost / environmental impact.
    objective = gp.quicksum(
        vehicles[k]["cost_per_km"] * distances[i, j] * var
        for (i, j, k), var in x.items()
    )
    model.setObjective(objective, GRB.MINIMIZE)

    # 1. Every client must be visited exactly once.
    for client_id in clients:
        incoming_arcs = [
            x[j, client_id, k]
            for k in vehicles
            if client_id in feasible_clients[k]
            for j in valid_nodes_per_vehicle[k]
            if (j, client_id, k) in x
        ]
        model.addConstr(gp.quicksum(incoming_arcs) == 1, name=f"visit_{client_id}")

    # 2–4. Flow conservation, depot departure/return, and aggregate capacity per vehicle.
    for vehicle_id, vehicle_info in vehicles.items():
        depot_id = vehicle_info["depot"]
        nodes_k = valid_nodes_per_vehicle[vehicle_id]
        clients_k = feasible_clients[vehicle_id]

        for client_id in clients_k:
            inflow = gp.quicksum(
                x[j, client_id, vehicle_id] for j in nodes_k if (j, client_id, vehicle_id) in x
            )
            outflow = gp.quicksum(
                x[client_id, j, vehicle_id] for j in nodes_k if (client_id, j, vehicle_id) in x
            )
            model.addConstr(inflow == outflow, name=f"flow_{client_id}_{vehicle_id}")

        depot_out = gp.quicksum(
            x[depot_id, j, vehicle_id] for j in clients_k if (depot_id, j, vehicle_id) in x
        )
        depot_in = gp.quicksum(
            x[i, depot_id, vehicle_id] for i in clients_k if (i, depot_id, vehicle_id) in x
        )
        model.addConstr(depot_out <= 1, name=f"depot_out_{vehicle_id}")
        model.addConstr(depot_out == depot_in, name=f"depot_in_{vehicle_id}")

        # Aggregate capacity acts as a valid inequality tightening the LP relaxation alongside MTZ.
        route_demand = gp.quicksum(
            clients[i]["demand"]
            * gp.quicksum(x[i, j, vehicle_id] for j in nodes_k if (i, j, vehicle_id) in x)
            for i in clients_k
        )
        model.addConstr(
            route_demand <= vehicle_info["capacity"] * depot_out,
            name=f"agg_cap_{vehicle_id}",
        )

    # 5. Bind MTZ cumulative load at each client to the serving vehicle's capacity.
    for client_id in clients:
        serving_capacity = gp.quicksum(
            vehicles[k]["capacity"]
            * gp.quicksum(
                x[j, client_id, k]
                for j in valid_nodes_per_vehicle[k]
                if (j, client_id, k) in x
            )
            for k in vehicles
            if client_id in feasible_clients[k]
        )
        model.addConstr(u[client_id] <= serving_capacity, name=f"cap_bound_{client_id}")

    # 6. Miller-Tucker-Zemlin (MTZ) subtour elimination across all client pairs.
    for i in clients:
        for j in clients:
            if i == j:
                continue
            shared_arcs = [x[i, j, k] for k in vehicles if (i, j, k) in x]
            if shared_arcs:
                model.addConstr(
                    u[i] - u[j] + clients[j]["demand"]
                    <= max_capacity * (1 - gp.quicksum(shared_arcs)),
                    name=f"mtz_{i}_{j}",
                )

    model.optimize()

    # Reconstruct ordered routes for active vehicles.
    routes: dict[str, RouteResult] = {}
    if model.SolCount > 0:
        for vehicle_id, vehicle_info in vehicles.items():
            depot_id = vehicle_info["depot"]
            nodes_k = valid_nodes_per_vehicle[vehicle_id]
            successor = {
                i: j
                for i in nodes_k
                for j in nodes_k
                if i != j and x[i, j, vehicle_id].X > 0.5
            }
            if depot_id not in successor:
                continue

            path = [depot_id]
            current = depot_id
            visited_clients: set[str] = set()
            while True:
                next_node = successor[current]
                path.append(next_node)
                if next_node == depot_id:
                    break
                if next_node in visited_clients:
                    raise RuntimeError(
                        f"Cycle detected during route reconstruction for vehicle '{vehicle_id}'."
                    )
                visited_clients.add(next_node)
                current = next_node

            route_distance = sum(
                distances[path[idx], path[idx + 1]] for idx in range(len(path) - 1)
            )
            route_cost = route_distance * vehicle_info["cost_per_km"]
            route_load = sum(clients[node]["demand"] for node in path if node in clients)
            capacity = float(vehicle_info["capacity"])

            routes[vehicle_id] = RouteResult(
                vehicle_id=vehicle_id,
                vehicle_type=_infer_vehicle_type(vehicle_id, vehicle_info),
                depot=depot_id,
                path=path,
                distance=route_distance,
                cost=route_cost,
                load=route_load,
                capacity=capacity,
                fill_rate=(route_load / capacity) * 100.0 if capacity > 0 else 0.0,
                cost_per_km=float(vehicle_info["cost_per_km"]),
            )

    total_cost = sum(route.cost for route in routes.values())
    total_distance = sum(route.distance for route in routes.values())
    total_demand = sum(float(c["demand"]) for c in clients.values())
    total_capacity = sum(float(v["capacity"]) for v in vehicles.values())
    mobilized_capacity = sum(route.capacity for route in routes.values())
    avg_fill_rate = (total_demand / mobilized_capacity * 100.0) if mobilized_capacity > 0 else 0.0

    stats = SolverStats(
        total_cost=total_cost,
        total_distance=total_distance,
        total_demand=total_demand,
        total_capacity=total_capacity,
        mobilized_capacity=mobilized_capacity,
        used_vehicles=len(routes),
        total_vehicles=len(vehicles),
        avg_fill_rate=avg_fill_rate,
    )

    return OptimizationResult(
        model=model,
        status=model.Status,
        sol_count=model.SolCount,
        runtime=model.Runtime,
        mip_gap=model.MIPGap if model.SolCount > 0 else None,
        obj_val=model.ObjVal if model.SolCount > 0 else None,
        routes=routes,
        coords=coords,
        clients=clients,
        depots=depots,
        vehicles=vehicles,
        stats=stats,
    )
