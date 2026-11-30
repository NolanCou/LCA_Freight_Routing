"""Domain constants and default configuration for the LCA-MDCVRP case study."""

from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_PATH = PROJECT_ROOT / "data" / "freight_lca_data.xlsx"
DEFAULT_GEOCACHE_PATH = PROJECT_ROOT / "data" / "geocache.json"

DEFAULT_CATEGORY = "Changement climatique"

# Reference point for local equirectangular projection (Paris city center).
PARIS_REF_LAT = 48.8566
PARIS_REF_LON = 2.3522

# Geographic coordinates (WGS84) of IKEA Île-de-France distribution center and stores.
DEPOTS: dict[str, dict[str, float]] = {
    "Châtres": {"lat": 48.7115, "lon": 2.8125},
    "Ikea Évry": {"lat": 48.6250, "lon": 2.4345},
    "Ikea Vélizy": {"lat": 48.7818, "lon": 2.2215},
    "Ikea Roissy": {"lat": 48.9735, "lon": 2.5152},
    "Ikea Franconville": {"lat": 48.9886, "lon": 2.2210},
}

# Maximum volumetric payload capacity per vehicle class (m^3).
VEHICLE_CAPACITIES: dict[str, float] = {
    "van_elec": 6.0,
    "van_diesel": 6.0,
    "truck_small": 25.0,
    "truck_medium": 40.0,
    "truck_large": 70.0,
}

# Average freight load factor per vehicle class (metric tons), including empty return trips.
# Truck loads come from Ecoinvent (Tremove v2.7b / EcoTransIT); van loads are case-study assumptions.
DEFAULT_AVERAGE_LOADS: dict[str, float] = {
    "truck_large": 5.79,
    "truck_medium": 3.29,
    "truck_small": 0.98,
    "van_elec": 0.40,
    "van_diesel": 0.15,
}

# Human-readable labels for plotting and reporting.
VEHICLE_LABELS: dict[str, str] = {
    "truck_large": "Camion 16-32 t",
    "truck_medium": "Camion 7.5-16 t",
    "truck_small": "Camion 3.5-7.5 t",
    "van_elec": "Camionnette élec.",
    "van_diesel": "Camionnette diesel",
}

VEHICLE_PLURAL_LABELS: dict[str, str] = {
    "truck_large": "Camions 16-32 t",
    "truck_medium": "Camions 7.5-16 t",
    "truck_small": "Camions 3.5-7.5 t",
    "van_elec": "Camionnettes élec.",
    "van_diesel": "Camionnettes diesel",
}

# Substring patterns used to reliably identify Ecoinvent columns in the LCI sheet.
ECOINVENT_COLUMN_PATTERNS: dict[str, str] = {
    "van_diesel": "light commercial vehicle",
    "truck_large": "16-32 metric ton",
    "truck_small": "3.5-7.5 metric ton",
    "truck_medium": "7.5-16 metric ton",
    "van_elec": "battery electric",
}


@dataclass(frozen=True)
class ImpactCategorySpec:
    """Metadata describing an LCIA impact category."""

    column_name: str
    short_label: str
    unit: str
    value_format: str


IMPACT_CATEGORIES: tuple[ImpactCategorySpec, ...] = (
    ImpactCategorySpec("Changement climatique", "Climat", "kg CO2-eq", "{:.2f}"),
    ImpactCategorySpec("Acidification", "Acidification", "mol H+-eq", "{:.3f}"),
    ImpactCategorySpec("Formation de particules fines", "Particules fines", "incid. maladie", "{:.2e}"),
    ImpactCategorySpec(
        "Formation d'ozone photochimique : santé humaine",
        "Ozone photochim.",
        "kg NMVOC-eq",
        "{:.3f}",
    ),
)

IMPACT_CATEGORY_MAP: dict[str, ImpactCategorySpec] = {
    spec.column_name: spec for spec in IMPACT_CATEGORIES
}

# Fallback departmental centroids (WGS84) for offline geocoding in Île-de-France.
POSTAL_CENTROIDS: dict[str, tuple[float, float]] = {
    "75": (48.8566, 2.3522),
    "92": (48.8924, 2.2153),
    "93": (48.9106, 2.4390),
    "94": (48.7886, 2.4641),
    "78": (48.8049, 2.1204),
    "91": (48.5321, 2.2612),
    "77": (48.6000, 2.8000),
    "95": (49.0500, 2.1000),
}

# Default fleet allocation across the 5 depots (27 freight vehicles total, matching Table 1).
DEFAULT_FLEET_ALLOCATION: list[tuple[str, str, int]] = [
    ("Châtres", "truck_large", 2),
    ("Châtres", "truck_medium", 1),
    ("Châtres", "truck_small", 1),
    ("Châtres", "van_diesel", 2),
    ("Châtres", "van_elec", 1),
    ("Ikea Évry", "truck_medium", 1),
    ("Ikea Évry", "truck_small", 1),
    ("Ikea Évry", "van_diesel", 2),
    ("Ikea Évry", "van_elec", 1),
    ("Ikea Vélizy", "truck_large", 1),
    ("Ikea Vélizy", "truck_small", 1),
    ("Ikea Vélizy", "van_diesel", 2),
    ("Ikea Vélizy", "van_elec", 1),
    ("Ikea Roissy", "truck_large", 1),
    ("Ikea Roissy", "truck_medium", 1),
    ("Ikea Roissy", "truck_small", 1),
    ("Ikea Roissy", "van_diesel", 2),
    ("Ikea Roissy", "van_elec", 1),
    ("Ikea Franconville", "truck_small", 1),
    ("Ikea Franconville", "van_diesel", 2),
    ("Ikea Franconville", "van_elec", 1),
]
