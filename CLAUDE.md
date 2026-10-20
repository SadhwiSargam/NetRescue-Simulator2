# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## NetRescue Simulator Overview

NetRescue is a local-first network resilience and automatic failure recovery simulator. It creates a virtual graph topology, calculates shortest routes, injects link or node failures, and measures whether alternate routes can keep endpoints connected.

### Key Features
- Connected network topology generation with reproducible seeds
- Dijkstra shortest-path routing with positive edge costs  
- Link failure and node failure injection
- Broken-route detection and alternate-path recovery
- Recovery cost and hop comparison
- Automatic batch experiments from 1 to 1,000 scenarios
- Dynamic resilience metrics without a database
- Enhanced link cost model with bandwidth, attenuation, and queue depth
- Obstacle shadowing effects on signal propagation
- Multi-failure injection and multiple pathfinding algorithms (Dijkstra, A*, Bellman-Ford)
- Animated packet visualization and algorithm selection UI
- Dockerized deployment for easy setup

## Development Setup

### Prerequisites
- Python 3.11+ (for backend)
- Node.js 18+ and pnpm (for frontend)
- Docker and Docker Compose (optional, for containerized deployment)

### Backend Setup
```bash
# Navigate to backend directory
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Run tests
pytest tests/

# Run the API server
uvicorn main:app --reload
```
The API will be available at `http://localhost:8000/api` with interactive docs at `/docs`.

### Frontend Setup
```bash
# Navigate to frontend directory
cd artifacts/netrescue

# Install dependencies
pnpm install

# Run development server
pnpm run dev
```
The frontend will be available at `http://localhost:5173` and will automatically proxy API requests to `http://localhost:8000/api`.

### Docker Deployment
```bash
# From project root
docker compose up --build
```
This will start:
- Backend API at `http://localhost:8000`
- Frontend UI at `http://localhost:5173`

## Available Commands

### Backend
- `pytest tests/` - Run test suite
- `uvicorn main:app --reload` - Start development server with hot reload
- `uvicorn main:app --host 0.0.0.0 --port 8000` - Start production server

### Frontend  
- `pnpm run dev` - Start development server
- `pnpm run build` - Build for production
- `pnpm run serve` - Preview production build locally

### Docker
- `docker compose up --build` - Build and start all services
- `docker compose up -d` - Start services in background
- `docker compose down` - Stop and remove services
- `docker compose logs` - View service logs

## API Endpoints

| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/api/healthz` | Health check |
| POST | `/api/network/generate` | Generate connected topology |
| POST | `/api/network/reset` | Clear active failures |
| POST | `/api/route` | Find lowest-cost route |
| POST | `/api/failure/link` | Inject link failure(s) |
| POST | `/api/failure/node` | Inject node failure(s) |
| POST | `/api/recover` | Compare original vs recovery route |
| POST | `/api/simulate` | Run batch simulation scenarios |

### Enhanced Endpoints (Added Features)
- **Multi-failure**: Failure endpoints now accept arrays of components
- **Algorithm selection**: Route endpoint accepts `algorithm` parameter (`dijkstra`, `astar`, `bellman_ford`)
- **Obstacle management**: 
  - POST `/api/obstacles/add` - Add obstacle
  - POST `/api/obstacles/remove/{index}` - Remove obstacle by index
  - POST `/api/obstacles/clear` - Remove all obstacles

## Project Architecture

### High-Level Structure
```
NetRescue-Simulator-main/
├── backend/                    # Python/FastAPI backend
│   ├── main.py                 # FastAPI application and endpoints
│   ├── engine.py               # Core network simulation logic
│   ├── models.py               # Pydantic models for API requests/responses
│   ├── tests/                  # Unit tests
│   └── requirements.txt        # Python dependencies
├── artifacts/netrescue/        # React/Vite frontend
│   ├── src/                    # Source code
│   │   ├── App.tsx             # Main application component
│   │   ├── components/         # Reusable UI components
│   │   └── index.css           # Styling
│   ├── index.html              # HTML entry point
│   ├── package.json            # Frontend dependencies and scripts
│   └── vite.config.ts          # Vite configuration
├── docker-compose.yml          # Docker orchestration
├── backend/Dockerfile          # Backend container definition
└── artifacts/netrescue/Dockerfile  # Frontend container definition
```

### Backend Architecture
1. **API Layer** (`main.py`): FastAPI application defining REST endpoints
2. **Engine Layer** (`engine.py`): 
   - Network topology generation using NetworkX
   - Link cost model with dynamic bandwidth/attenuation/queue depth factors
   - Obstacle shadowing with 2D segment-box intersection detection
   - Multiple pathfinding algorithms (Dijkstra, A*, Bellman-Ford)
   - Failure injection and recovery logic
   - In-memory state management
3. **Model Layer** (`models.py`): Pydantic models for request/response validation

### Frontend Architecture
1. **State Management**: React hooks and TanStack Query for data fetching
2. **Visualization**: SVG-based topology diagram with:
   - Animated packet dots showing traffic flow
   - Algorithm-dependent path visualization
   - Failure injection visual feedback
   - Obstacle rendering (planned enhancement)
3. **User Interface**: 
   - Topology canvas for network visualization
   - Controls for network generation, routing, and failure injection
   - Algorithm selection dropdown
   - Real-time metrics and operational readouts
   - Batch simulation results dashboard

### Key Algorithms Implemented
1. **Pathfinding Algorithms**:
   - Dijkstra's algorithm - Guaranteed shortest path for non-negative weights
   - A* algorithm - Dijkstra with Euclidean heuristic for better performance
   - Bellman-Ford algorithm - Handles negative weights, detects negative cycles

2. **Link Cost Model**:
   ```
   Cost = α*(distance/speed) + β*(1/bandwidth) + γ*(attenuation_db) + δ*(queue_depth)
   ```
   Default parameters: α=1.0, β=100.0, γ=0.5, δ=0.1

3. **Failure Detection**:
   - Link/node failure injection with multi-component support
   - Obstacle-induced attenuation (85 dB threshold for link failure)
   - Automatic alternate path calculation upon failure

## Testing

### Backend Tests
Located in `backend/tests/test_engine.py`, covering:
- Network generation and connectivity validation
- Shortest path routing accuracy
- Failure injection and detection
- Recovery path calculation
- Batch simulation statistics
- Link cost model calculations
- Obstacle intersection detection
- Multiple algorithm consistency

Run with: `pytest backend/tests/`

### Frontend Testing
Currently relies on manual verification and visual testing. The simulation view provides automated batch testing capabilities.

## Database and State Management
- All state is maintained in-memory (no external database)
- Network topology, failures, and obstacles exist only during runtime
- Each API request operates on the current in-memory state
- Reset endpoints clear all failure and obstacle state
- New network generation creates fresh topology with default state

## Security Considerations
- CORS middleware configured to allow all origins (adjust for production)
- Input validation through Pydantic models
- Containerized deployment runs as non-root user
- No storage of sensitive information (designed for educational use)

## Limitations and Future Enhancements
### Current Limitations
- Single in-memory session (no persistence)
- One failure type at a time per component (enhanced to support multi-failure)
- Undirected weighted links only
- Simplified obstacle modeling (rectangular only)
- Educational focus - not for production network planning

### Planned Enhancements
- Persistent topology storage and sharing
- Concurrent failure scenarios
- Time-varying link characteristics
- Import/export of network topologies (GeoJSON, etc.)
- Additional pathfinding algorithms (OSPF, BGP-inspired)
- Enhanced obstacle modeling (arbitrary polygons, terrain effects)