"""Data loading, geocoding (with local JSON cache), and coordinate projection utilities."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from lca_mdcvrp.config import (
    DEFAULT_CATEGORY,
    DEFAULT_FLEET_ALLOCATION,
    DEFAULT_GEOCACHE_PATH,
    DEPOTS,
    PARIS_REF_LAT,
    PARIS_REF_LON,
    POSTAL_CENTROIDS,
    VEHICLE_CAPACITIES,
)
from lca_mdcvrp.lca import compute_impact_matrix, get_emission_factors_per_km

_BAN_API_URL = "https://api-adresse.data.gouv.fr/search/"
_POSTAL_CODE_RE = re.compile(r"\b(75|77|78|91|92|93|94|95)\d{3}\b")


def project_coords(
    lat: float,
    lon: float,
    *,
    lat_ref: float = PARIS_REF_LAT,
    lon_ref: float = PARIS_REF_LON,
) -> tuple[float, float]:
    """Project WGS84 `(lat, lon)` coordinates onto a local tangent plane in kilometres.

    Uses an equirectangular approximation centered on Paris, which keeps distortion
    negligible at the Île-de-France regional scale (~100 km radius).
    """
    x_km = (lon - lon_ref) * 111.0 * math.cos(math.radians(lat_ref))
    y_km = (lat - lat_ref) * 111.0
    return x_km, y_km


def _fallback_coords_from_address(address: str) -> tuple[float, float]:
    """Infer approximate departmental coordinates from a French 5-digit postal code."""
    match = _POSTAL_CODE_RE.search(address)
    if match:
        return POSTAL_CENTROIDS[match.group(1)]

    for dept_prefix, coords in POSTAL_CENTROIDS.items():
        if dept_prefix in address:
            return coords
    return PARIS_REF_LAT, PARIS_REF_LON


def geocode_address(
    address: str,
    *,
    offline: bool = False,
    cache: dict[str, list[float]] | None = None,
    timeout: float = 3.0,
) -> tuple[float, float]:
    """Geocode a French street address via the BAN API with cache and offline fallback.

    Args:
        address: Full street address string.
        offline: If True, skip HTTP requests and use cache or departmental centroids.
        cache: Optional mutable dictionary `{address: [lat, lon]}` updated in place.
        timeout: HTTP timeout in seconds for the BAN API call.

    Returns:
        Tuple `(latitude, longitude)` in WGS84 degrees.
    """
    if cache is not None and address in cache:
        lat, lon = cache[address]
        return float(lat), float(lon)

    if not offline:
        try:
            response = requests.get(
                _BAN_API_URL,
                params={"q": address, "limit": 1},
                timeout=timeout,
            )
            if response.status_code == 200:
                features = response.json().get("features")
                if features:
                    lon, lat = features[0]["geometry"]["coordinates"]
                    if cache is not None:
                        cache[address] = [float(lat), float(lon)]
                    return float(lat), float(lon)
        except requests.RequestException:
            pass

    return _fallback_coords_from_address(address)


def _load_geocache(cache_path: Path | None) -> dict[str, list[float]]:
    if cache_path is None or not cache_path.exists():
        return {}
    try:
        return json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save_geocache(cache_path: Path | None, cache: dict[str, list[float]]) -> None:
    if cache_path is None or not cache:
        return
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def build_fleet(
    costs_per_km: dict[str, float],
    fleet_allocation: list[tuple[str, str, int]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Instantiate the heterogeneous vehicle dictionary from a depot-level allocation spec."""
    allocation = fleet_allocation or DEFAULT_FLEET_ALLOCATION
    vehicles: dict[str, dict[str, Any]] = {}
    counter = 1

    for depot_name, vehicle_type, count in allocation:
        for _ in range(count):
            vehicles[f"V{counter}_{vehicle_type}"] = {
                "depot": depot_name,
                "type": vehicle_type,
                "capacity": VEHICLE_CAPACITIES[vehicle_type],
                "cost_per_km": costs_per_km[vehicle_type],
            }
            counter += 1

    return vehicles


def load_case_study_data(
    excel_path: str | Path,
    *,
    category: str = DEFAULT_CATEGORY,
    average_loads: dict[str, float] | None = None,
    offline: bool = False,
    cache_path: Path | None = DEFAULT_GEOCACHE_PATH,
) -> tuple[
    dict[str, dict[str, Any]],
    dict[str, dict[str, float]],
    dict[str, dict[str, Any]],
    pd.DataFrame,
    str,
]:
    """Load the IKEA Île-de-France freight dataset and Ecoinvent LCA factors.

    Args:
        excel_path: Path to the case study Excel workbook.
        category: Target environmental impact category to optimize.
        average_loads: Optional load-factor overrides (metric tons) for sensitivity analysis.
        offline: If True, do not call the online geocoding API.
        cache_path: Optional path to a local JSON geocoding cache file.

    Returns:
        Tuple `(clients, depots, vehicles, impact_matrix, unit)`.
    """
    workbook_path = Path(excel_path)
    if not workbook_path.exists():
        raise FileNotFoundError(f"Case study workbook not found: {workbook_path}")

    impact_matrix = compute_impact_matrix(workbook_path)
    costs_per_km, unit = get_emission_factors_per_km(
        impact_matrix,
        category=category,
        average_loads=average_loads,
    )

    raw_clients = pd.read_excel(workbook_path, sheet_name="Livraisons clients", skiprows=1)
    clients_df = raw_clients.iloc[1:, 2:5].copy()
    clients_df.columns = ["id", "volume", "adresse"]
    clients_df = clients_df.dropna(subset=["id"])

    geocache = _load_geocache(cache_path)
    initial_cache_size = len(geocache)

    clients: dict[str, dict[str, Any]] = {}
    for _, row in clients_df.iterrows():
        client_id = f"C{int(row['id'])}"
        volume = float(row["volume"])
        address = str(row["adresse"])
        lat, lon = geocode_address(address, offline=offline, cache=geocache)
        x_km, y_km = project_coords(lat, lon)
        clients[client_id] = {"x": x_km, "y": y_km, "demand": volume, "address": address}

    if len(geocache) > initial_cache_size:
        _save_geocache(cache_path, geocache)

    depots: dict[str, dict[str, float]] = {}
    for depot_name, geo in DEPOTS.items():
        x_km, y_km = project_coords(geo["lat"], geo["lon"])
        depots[depot_name] = {"x": x_km, "y": y_km}

    vehicles = build_fleet(costs_per_km)
    return clients, depots, vehicles, impact_matrix, unit
