# NetRescue Simulator

NetRescue is a complete, local-first network resilience and automatic failure recovery simulator. It creates a virtual graph topology, calculates shortest routes using multiple algorithms, injects link or node failures, models signal attenuation and obstacles, and measures whether an alternate route can keep endpoints connected.

This is an educational simulation. It does not inspect, monitor, configure, or modify real networks, and its weighted shortest-path model is not a complete implementation of routing protocols such as OSPF or BGP.

## Key Features

- **Connected network topology generation** with reproducible seeds
- **Multiple pathfinding algorithms**: Dijkstra, A* (with Euclidean heuristic), and Bellman-Ford (handles negative weights)
- **Enhanced link cost model** incorporating bandwidth, attenuation, and queue depth
- **Obstacle shadowing effects** on signal propagation with 2D segment-box intersection detection
- **Link failure and node failure injection** with multi-component support
- **Broken-route detection and alternate-path recovery** with cost and hop comparison
- **Animated packet visualization** showing traffic flow on the active route only
- **Automatic batch experiments** from 1 to 1,000 scenarios with deterministic seeding
- **Dynamic resilience metrics** without a database
- **Algorithm selection UI** with automatic Bellman-Ford selection for negative weights

## Technology

- **Frontend**: React 18, Vite, TypeScript, TanStack Query, Tailwind CSS, Lucide icons
- **Backend**: Python 3.11+, FastAPI, NetworkX, Uvicorn, Pydantic v2
- **Tests**: pytest
- **Storage**: In-memory only; no database or API keys required
- **Deployment**: Docker Compose for containerized deployment

## Project Layout

```text
NetRescue-Simulator-main/
├── backend/                    # Python/FastAPI backend
│   ├── main.py                 # FastAPI application and REST endpoints
│   ├── engine.py               # Core network simulation logic
│   ├── models.py               # Pydantic models for API requests/responses
│   ├── tests/                  # Unit tests
│   │   └── test_engine.py
│   └── requirements.txt        # Python dependencies
├── artifacts/netrescue/        # React/Vite frontend
│   ├── src/
│   │   ├── App.tsx             # Main application component
│   │   ├── components/         # Reusable UI components (shadcn/ui)
│   │   ├── hooks/              # Custom React hooks
│   │   ├── lib/                # Utility functions
│   │   └── pages/              # Page components
│   ├── index.html              # HTML entry point
│   ├── package.json            # Frontend dependencies and scripts
│   ├── vite.config.ts          # Vite configuration
│   └── tsconfig.json           # TypeScript configuration
├── docker-compose.yml          # Docker orchestration
├── backend/Dockerfile          # Backend container definition
└── artifacts/netrescue/Dockerfile  # Frontend container definition
```

## Run Locally

### Quick Start (Windows PowerShell — Easiest)

```powershell
# From project root
.\start-dev.ps1
```

This launches **both** backend and frontend in separate windows, waits for them to start, and opens `http://localhost:4000` in your browser.

- Backend API: `http://localhost:9000` (docs at `/docs`)
- Frontend UI: `http://localhost:4000`

---

### Prerequisites (for manual/Docker runs)

- Python 3.11+
- Node.js 18+ and pnpm
- Docker and Docker Compose (optional)

### Quick Start (Docker)

```bash
# From project root
docker compose up --build
```

This starts:
- Backend API at `http://localhost:8000` (docs at `/docs`)
- Frontend UI at `http://localhost:5173`

### Backend (Manual)

```bash
cd backend
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

API available at `http://localhost:8000/api` with interactive docs at `/docs`.

### Frontend (Manual)

```bash
cd artifacts/netrescue
pnpm install
pnpm run dev
```

Frontend available at `http://localhost:5173` (proxies API to `http://localhost:8000/api`).

## API Endpoints

| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/api/healthz` | Health check |
| POST | `/api/network/generate` | Generate connected topology |
| POST | `/api/network/reset` | Clear active failures and obstacles |
| POST | `/api/route` | Find lowest-cost route (algorithm: dijkstra, astar, bellman_ford) |
| POST | `/api/failure/link` | Inject link failure(s) |
| POST | `/api/failure/node` | Inject node failure(s) |
| POST | `/api/recover` | Compare original vs recovery route |
| POST | `/api/simulate` | Run batch simulation scenarios |
| POST | `/api/obstacles/add` | Add obstacle (x, y, w, h, attenuation_db) |
| POST | `/api/obstacles/remove/{index}` | Remove obstacle by index |
| POST | `/api/obstacles/clear` | Remove all obstacles |

## Link Cost Model

The simulator uses a realistic link cost model:

```
Cost = α·(distance/speed) + β·(1/bandwidth) + γ·(attenuation_dB) + δ·(queue_depth)
```

**Default parameters**: α=1.0, β=100.0, γ=0.5, δ=0.1

- **Distance/speed**: Propagation delay component
- **1/bandwidth**: Transmission delay component (inverse bandwidth)
- **Attenuation**: Signal loss in dB (obstacles add attenuation when intersecting links)
- **Queue depth**: Congestion component

Links with total attenuation > 85 dB are automatically dropped (treated as failed).

## How a Scenario Works

1. **Generate** a connected graph with node count, density, and seed
2. **Choose** two active endpoints
3. **Select** routing algorithm (Dijkstra, A*, or Bellman-Ford)
4. **Run** routing on active links to get the current route, total cost, and hop count
5. **Inject** link or node failure(s) while keeping failed components visible in the topology
6. **Recover** by re-running shortest-path routing on the graph with failed components excluded
7. **Report** `RECOVERED` with cost overhead and hop delta, or `NO ALTERNATIVE PATH` without inventing a route

**Packet animation** shows traffic flowing only on the currently active route (recovery route if available, otherwise original route).

## Batch Simulations

Batch simulations repeat the workflow with a deterministic random generator and return aggregate metrics:
- Affected routes, successful/failed recoveries
- Average original/recovery cost and hop count
- Failure type breakdown (link vs node)
- Recovery success rate

All simulations use the selected algorithm with dynamic costs (obstacles, attenuation) applied consistently.

## Tests

```bash
pytest backend/tests/
```

Test suite covers:
- Connected and deterministic topology generation
- Shortest-path routing with all three algorithms
- Link and node failure injection and detection
- Recovery outcomes (RECOVERED vs NO ALTERNATIVE PATH)
- Batch simulation metrics consistency and seeding
- Negative weight handling and Bellman-Ford behavior
- Obstacle intersection detection

## Architecture Overview

### Backend (`engine.py`)

- **NetworkEngine** class manages in-memory state (graph, failures, obstacles)
- **Pathfinding**: Dijkstra (NetworkX), A* (with Euclidean heuristic), Bellman-Ford (custom implementation for simple paths with negative weights)
- **Dynamic costs**: Applied via `_active_graph_with_dynamic_costs()` for obstacles, attenuation, queue depth
- **Failure injection**: Tracks failed nodes/links separately from base topology
- **Recovery**: Compares stored original route cost with new route on active graph

### Frontend (`App.tsx`)

- **Two views**: Live Network (topology canvas + controls) and Simulations (batch results)
- **Topology canvas**: SVG-based visualization with node positions, edge costs, route highlighting
- **Packet animation**: White dots with glow effect flowing along active route edges
- **State management**: TanStack Query for server state, React hooks for UI state
- **Algorithm selector**: Dropdown with auto-selection for negative weights

## Limitations & Future Enhancements

### Current Limitations

- Single in-memory session (no persistence across restarts)
- Undirected weighted links only
- Simplified obstacle modeling (rectangular only)
- One algorithm per routing call (no concurrent multi-algorithm comparison)
- Educational focus — not for production network planning

### Planned Enhancements

- Persistent topology storage and sharing (import/export)
- Concurrent multi-failure scenarios
- Time-varying link characteristics (bandwidth, queue depth)
- Additional pathfinding algorithms (OSPF-inspired, BGP-inspired)
- Enhanced obstacle modeling (arbitrary polygons, terrain effects)
- Side-by-side algorithm comparison view
- Packet-level simulation with queuing delays