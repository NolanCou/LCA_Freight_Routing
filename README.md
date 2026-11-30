# LCA-Freight-Routing — Environmental MDCVRP Optimizer

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Gurobi](https://img.shields.io/badge/Solver-Gurobi%20MILP-EE3524)
![LCA](https://img.shields.io/badge/Methodology-LCA%20%2F%20Ecoinvent-2E7D32)

An Operations Research & Life Cycle Assessment (LCA / *ACV*) framework that optimizes last-mile freight delivery routes using a **Mixed-Integer Linear Program (MILP)** for the **Heterogeneous Multi-Depot Capacitated Vehicle Routing Problem (MDCVRP)**, minimizing real-world environmental impacts computed from **Ecoinvent** inventory and characterization matrices.

---

## Visual Preview

Optimization of **50 home-delivery orders (265.5 m³)** across **Île-de-France** served from **5 depots** by a **27-vehicle heterogeneous fleet** (minimizing Climate Change impact):

![Optimized MDCVRP Routes and Environmental KPIs](assets/optimized_routes.png)

> *In the illustrated run: 12 / 27 vehicles mobilized, 90.0% average payload fill rate, 669.6 km total distance, and 231.90 kg CO₂-eq across all deliveries.*

---

## Problem Statement & LCA Methodology

Developed around a freight logistics case study (IKEA Île-de-France home deliveries; full specification in [`docs/case_study_subject.pdf`](docs/case_study_subject.pdf)), the project bridges **mathematical optimization** and **ISO 14040/14044 Life Cycle Assessment**:

- **Functional Unit:** Deliver 50 customer furniture orders (total volume 265.5 m³) from 5 regional depots (*Châtres*, *Ikea Évry*, *Ikea Vélizy*, *Ikea Roissy*, *Ikea Franconville*).
- **Reference Flows:** Distance driven per vehicle class (km) converted to tonne-kilometres (`t·km`) via Ecoinvent average load factors (including empty return trips).
- **Multi-Criteria Impact Assessment:** Given the Ecoinvent LCI emission/extraction matrix $\mathbf{B}$ (per `t·km`) and the LCIA characterization matrix $\mathbf{C}$, the impact matrix per `t·km` is computed directly as:

$$\mathbf{M} = \mathbf{C}^T \mathbf{B}$$

Each vehicle class $v$ is then assigned an environmental routing cost per kilometre $c_v = M_{\text{cat}, v} \cdot \bar{\ell}_v$ (where $\bar{\ell}_v$ is its average load in metric tons), and the resulting routes are evaluated across all **4 environmental impact categories**:

| Impact Category | Unit |
| :--- | :--- |
| Climate Change (*Changement climatique*) | `kg CO2-eq` |
| Acidification (*Acidification*) | `mol H+-eq` |
| Fine Particulate Matter Formation (*Formation de particules fines*) | `incid. maladie` |
| Photochemical Ozone Formation (*Formation d'ozone photochimique*) | `kg NMVOC-eq` |

### Heterogeneous Fleet Characteristics

| Vehicle Class | Max Volume (`m³`) | Default Avg Load (`t`) | Available Units | Ecoinvent Process |
| :--- | :---: | :---: | :---: | :--- |
| Electric Van (`van_elec`) | 6 | 0.40 | 5 | Battery electric lorry, 3.5 t (WEU) |
| Diesel Van (`van_diesel`) | 6 | 0.15 | 10 | Light commercial vehicle, fleet avg (Europe) |
| Small Truck (`truck_small`) | 25 | 0.98 | 5 | Lorry 3.5–7.5 t, diesel, EURO VI (RER) |
| Medium Truck (`truck_medium`) | 40 | 3.29 | 3 | Lorry 7.5–16 t, diesel, EURO VI (RER) |
| Large Truck (`truck_large`) | 70 | 5.79 | 4 | Lorry 16–32 t, diesel, EURO VI (RER) |

---

## Mathematical Formulation (MILP)

Let $C$ be the set of clients (each with volume demand $q_i$), $D$ the set of depots, and $K$ the set of heterogeneous vehicles. Each vehicle $k \in K$ is assigned to a home depot $d_k \in D$, has volumetric capacity $Q_k$, unit impact/cost per km $c_k$, and capacity-feasible client set $C_k = \{i \in C \mid q_i \le Q_k\}$. Let $V_k = C_k \cup \{d_k\}$ and $Q_{\max} = \max_{k \in K} Q_k$.

### Decision Variables
- $x_{ijk} \in \{0, 1\}$: equals $1$ if vehicle $k \in K$ travels directly from node $i$ to node $j$ ($i \neq j \in V_k$).
- $u_i \in [q_i, Q_{\max}]$: continuous Miller–Tucker–Zemlin (MTZ) variable tracking cumulative load after serving client $i \in C$.

### Objective & Constraints

$$\min \sum_{k \in K} \sum_{\substack{i, j \in V_k \\ i \neq j}} c_k \, d_{ij} \, x_{ijk}$$

subject to:

1. **Single visit per client:**
   $$\sum_{k \in K : i \in C_k} \sum_{j \in V_k \setminus \{i\}} x_{jik} = 1 \qquad \forall i \in C$$
2. **Flow conservation:**
   $$\sum_{j \in V_k \setminus \{i\}} x_{jik} = \sum_{j \in V_k \setminus \{i\}} x_{ijk} \qquad \forall k \in K,\; \forall i \in C_k$$
3. **Depot departure and return (at most one tour per vehicle):**
   $$\sum_{j \in C_k} x_{d_k j k} \le 1, \qquad \sum_{j \in C_k} x_{d_k j k} = \sum_{i \in C_k} x_{i d_k k} \qquad \forall k \in K$$
4. **Aggregate vehicle capacity (tightening valid inequality):**
   $$\sum_{i \in C_k} q_i \sum_{j \in V_k \setminus \{i\}} x_{ijk} \le Q_k \sum_{j \in C_k} x_{d_k j k} \qquad \forall k \in K$$
5. **Vehicle-specific MTZ capacity upper bound:**
   $$u_i \le \sum_{k \in K : i \in C_k} Q_k \sum_{j \in V_k \setminus \{i\}} x_{jik} \qquad \forall i \in C$$
6. **MTZ subtour elimination:**
   $$u_i - u_j + q_j \le Q_{\max} \left(1 - \sum_{k \in K : (i,j,k) \in A} x_{ijk}\right) \qquad \forall i \neq j \in C$$

---

## Repository Structure

```text
LCA-Freight-Routing/
├── assets/
│   └── optimized_routes.png       # Sample output map & KPI dashboard
├── data/
│   └── freight_lca_data.xlsx      # Customer orders + Ecoinvent LCI/LCIA sheets
├── docs/
│   └── case_study_subject.pdf     # Full academic case study specification
├── scripts/
│   ├── run_case_study.py          # CLI entry point for the Île-de-France case study
│   └── run_synthetic_demo.py      # Quick 2-depot / 10-client synthetic demo
├── src/
│   └── lca_mdcvrp/
│       ├── __init__.py            # Public package exports
│       ├── cli.py                 # Argument parsing & end-to-end orchestration
│       ├── config.py              # Fleet specs, depots, impact categories, constants
│       ├── data_loader.py         # Excel parsing, BAN geocoding w/ JSON cache & projection
│       ├── lca.py                 # Single-pass Ecoinvent matrix math & multi-criteria reporting
│       ├── solver.py              # Gurobi MILP formulation & route reconstruction
│       └── visualization.py       # Matplotlib route map + LCA KPI dashboard
├── tests/
│   ├── test_lca.py                # Unit tests for LCA matrix math, projection & offline loading
│   └── test_solver.py             # Unit tests for MILP routing invariants & input validation
├── pyproject.toml                 # Package metadata and console script definition
├── requirements.txt               # Direct pip dependencies
└── README.md
```

---

## Setup & Installation

### Prerequisites
- **Python 3.10+**
- A valid **Gurobi** license (free academic licenses are available via [gurobi.com](https://www.gurobi.com/academia/academic-program-and-licenses/); small instances such as the synthetic demo and unit tests run within Gurobi's built-in size-limited trial license).

### Installation

```bash
git clone https://github.com/NolanCou/LCA-Freight-Routing.git
cd LCA-Freight-Routing

# Create and activate a virtual environment (recommended)
python -m venv .venv
# Windows (PowerShell): .venv\Scripts\Activate.ps1
# Linux / macOS:        source .venv/bin/activate

# Install in editable mode
pip install -e .
# Or install dependencies directly:
# pip install -r requirements.txt
```

---

## Usage

### 1. Run the IKEA Île-de-France Case Study

```bash
# Default run (Climate Change objective, 300 s time limit, 5% MIP gap)
python scripts/run_case_study.py

# Or via the installed console script:
lca-freight-routing --time-limit 600 --mip-gap 0.05 --save-fig assets/result.png
```

Optimize a different environmental indicator or run a **sensitivity analysis** on average van payload assumptions:

```bash
# Minimize Fine Particulate Matter Formation
python scripts/run_case_study.py \
  --category "Formation de particules fines" \
  --time-limit 300 \
  --save-fig assets/pm_routes.png \
  --no-show

# Sensitivity analysis on electric & diesel van load factors (in metric tons)
python scripts/run_case_study.py \
  --van-diesel-load 0.30 \
  --van-elec-load 0.60 \
  --offline \
  --no-show
```

> **Geocoding & Offline Mode:** By default, addresses are geocoded via the French national address API (`api-adresse.data.gouv.fr`) and cached locally in `data/geocache.json`. Pass `--offline` to skip HTTP calls and use cached coordinates or Île-de-France departmental centroids.

### 2. Run the Synthetic Demo (Fast, < 1 s)

```bash
python scripts/run_synthetic_demo.py
```

### 3. Run the Automated Test Suite

```bash
python -m unittest discover -s tests -v
```

---

## Engineering Highlights & Future Work

- **Variable Pruning & Tightening:** Arc variables $x_{ijk}$ are only instantiated for capacity-compatible `(client, vehicle)` pairs, and aggregate capacity constraints tighten the LP relaxation alongside MTZ subtour elimination.
- **Single-Pass LCA Matrix Engine:** Ecoinvent LCI/LCIA sheets are parsed once per run and matched by process signature rather than brittle column indices.
- **Modular & Testable Design:** Clear separation between optimization (`solver.py`), environmental accounting (`lca.py`), spatial I/O (`data_loader.py`), and rendering (`visualization.py`), backed by automated invariant tests.
- **Potential Extensions:**
  - Replace Euclidean tangent-plane distances with road-network distance/duration matrices (e.g., via OSRM or OpenRouteService) and driver time-window constraints (MDCVRPTW).
  - Scale beyond 50–100 customers using metaheuristics (ALNS / Hybrid Genetic Search) or Branch-and-Price (column generation) to handle larger instances without MTZ LP relaxation looseness.
  - Multi-objective Pareto frontier analysis (e.g., $\varepsilon$-constraint trade-off between CO₂-eq and operational cost or particulate matter).
