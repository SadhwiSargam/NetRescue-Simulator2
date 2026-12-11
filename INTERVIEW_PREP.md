# NetRescue Simulator — Interview Preparation Guide

> **Target Roles:** Full-Stack Developer, SWE/SDE, Backend Engineer
> **Time to Master:** 4–6 hours of focused study
> **Last Updated:** 2026-12-11

---

## Table of Contents

1. [Project Elevator Pitch](#1-project-elevator-pitch)
2. [High-Level Architecture](#2-high-level-architecture)
3. [Backend Deep Dive](#3-backend-deep-dive)
4. [Frontend Deep Dive](#4-frontend-deep-dive)
5. [Algorithms & Data Structures](#5-algorithms--data-structures)
6. [API Design & Contracts](#6-api-design--contracts)
7. [Key Technical Decisions](#7-key-technical-decisions)
8. [System Design & Scalability](#8-system-design--scalability)
9. [Interview Questions & Model Answers](#9-interview-questions--model-answers)
10. [Technologies & Tools Reference](#10-technologies--tools-reference)
11. [Code Walkthrough Scripts](#11-code-walkthrough-scripts)

---

## 1. Project Elevator Pitch

> **"NetRescue is a local-first network resilience simulator. It generates deterministic connected graph topologies, computes shortest paths using Dijkstra/A*/Bellman-Ford with a physics-inspired link cost model, injects link/node failures, and measures recovery path overhead — all with animated packet visualization and batch simulation analytics."**

**One-liner for resume:** *Built a full-stack network simulator with 3 pathfinding algorithms, dynamic cost modeling (bandwidth/attenuation/queue), obstacle shadowing, and real-time SVG visualization — Python/FastAPI + React/TypeScript.*

---

## 2. High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        NETRESCUE SYSTEM                         │
├─────────────────────────────┬───────────────────────────────────┤
│        BACKEND (FastAPI)    │      FRONTEND (React/Vite)        │
│  ┌─────────────────────┐    │  ┌─────────────────────────────┐  │
│  │ NetworkEngine       │◄───┤  │ AppShell (state + views)    │  │
│  │  - graph (nx.Graph) │    │  │  - network view (Topology)  │  │
│  │  - failed_nodes     │    │  │  - simulations view         │  │
│  │  - failed_links     │    │  │  - packet animation         │  │
│  │  - obstacles        │    │  └──────────────┬──────────────┘  │
│  │  - original_route   │    │                 │                 │
│  │  - original_cost    │    │  TanStack Query │                 │
│  └──────────┬──────────┘    │  (server state) │                 │
│             │               └────────┬────────┘                 │
│  REST API   │                        │                          │
│  /api/*     │◄───────────────────────┘                          │
│             │          HTTP/JSON                                 │
└─────────────┴───────────────────────────────────────────────────┘
```

### Data Flow: Single Scenario

```
User Action              Backend                          Frontend
──────────────────────────────────────────────────────────────────
Generate Network    →  engine.generate()            →  setNetwork()
Find Route          →  engine.route()               →  setRoute()
Inject Failure      →  engine.fail_link()/node()    →  setFailure() + setNetwork()
Recover             →  engine.recover()             →  setRecovery()
                                    →  packets animate on recoveryRoute
```

### State Ownership

| State | Owner | Persistence |
|-------|-------|-------------|
| Graph topology | Backend (NetworkEngine.graph) | In-memory only |
| Failed nodes/links | Backend (NetworkEngine.failed_*) | In-memory only |
| Obstacles | Backend (NetworkEngine.obstacles) | In-memory only |
| Original route + cost | Backend (NetworkEngine.original_*) | In-memory only |
| Current view/selection | Frontend (React useState) | Ephemeral |
| Server cache | Frontend (TanStack Query) | Memory + refetch |

---

## 3. Backend Deep Dive

### 3.1 File: `backend/engine.py` — The Core

#### Class: `NetworkEngine` (Dataclass)

```python
@dataclass
class NetworkEngine:
    graph: nx.Graph | None = None           # Full topology (never mutated)
    failed_nodes: set[str] = field(default_factory=set)
    failed_links: set[tuple[str, str]] = field(default_factory=set)
    obstacles: list[dict] = field(default_factory=list)
    seed: int = 42
    density: float = 0.34
    original_route: list[str] = field(default_factory=list)
    source: str | None = None
    destination: str | None = None
    failed_component: str | None = None
    failure_type: str | None = None
    last_algorithm: str = "dijkstra"
    original_route_cost: float = 0.0         # ← CRITICAL: stored at route time
```

**Why dataclass?** Clean, immutable-by-default fields; easy to reset via `generate()`.

---

#### Method: `generate(node_count, seed, density, negative_weight_probability)`

```python
def generate(self, node_count, seed, density, negative_weight_probability=0.0):
    self.graph = _make_graph(node_count, seed, density, negative_weight_probability)
    self.failed_nodes.clear()
    self.failed_links.clear()
    self.obstacles.clear()
    self.seed = seed
    self.density = density
    self.original_route.clear()
    self.original_route_cost = 0.0
    self.source = None
    self.destination = None
    self.failed_component = None
    self.failure_type = None
    return self.state()
```

**Key points:**
- **Deterministic:** Same seed → identical graph (seeded `random.Random`)
- **Guaranteed connected:** Starts with random spanning tree (N-1 edges)
- **Density controls extra edges:** `target_edges = max(N-1, N*(N-1)*density/2)`
- **Negative weights:** Optional, forces Bellman-Ford selection on frontend

---

#### Helper: `_make_graph()` — Topology Generation

```python
def _make_graph(node_count, seed, density, negative_weight_probability):
    rng = random.Random(seed)
    graph = nx.Graph()
    node_ids = [f"N{i}" for i in range(1, node_count + 1)]

    # 1. Place nodes in circle with varying radius (visual spread)
    for index, node_id in enumerate(node_ids):
        angle = (index / node_count) * 2π
        radius = 34 + ((index * 17) % 16)      # pseudo-random radius variation
        graph.add_node(node_id, x=50+radius*cos(angle), y=50+radius*sin(angle))

    # 2. Spanning tree for connectivity (N-1 edges)
    for index in range(1, node_count):
        parent = rng.randrange(index)
        graph.add_edge(node_ids[index], node_ids[parent],
                       cost=_generate_cost(), bandwidth=100.0, attenuation_db=0.0, queue_depth=0)

    # 3. Add redundant edges per density
    possible_edges = [(a,b) for a in nodes for b in nodes if a<b and not graph.has_edge(a,b)]
    rng.shuffle(possible_edges)
    for source, target in possible_edges[:target_edges - (N-1)]:
        graph.add_edge(source, target, cost=_generate_cost(), ...)

    return graph
```

**Interview insight:** *Why spanning tree first?* Ensures connectivity regardless of density. Pure random edge addition at low density often yields disconnected graphs.

---

#### Method: `active_graph()` — Failure-Aware View

```python
def active_graph(self):
    graph = self.require_graph().copy()
    graph.remove_nodes_from(self.failed_nodes)
    graph.remove_edges_from(self.failed_links)
    return graph
```

- **Copy, don't mutate** original graph
- **O(N + E)** copy cost — acceptable for N≤40
- Failed components remain in `graph` for visualization (grayed out)

---

#### Method: `_active_graph_with_dynamic_costs()` — Cost Model Applied

```python
def _active_graph_with_dynamic_costs(self):
    graph = self.active_graph()  # start with failure-free view
    for source, target, data in graph.edges(data=True):
        # 1. Euclidean distance from node positions
        distance = hypot(source.x - target.x, source.y - target.y)

        # 2. Link properties (with defaults)
        bandwidth = data.get("bandwidth", 100.0)
        base_attenuation = data.get("attenuation_db", 0.0)
        queue_depth = data.get("queue_depth", 0)

        # 3. Obstacle attenuation (segment-box intersection)
        total_attenuation = base_attenuation
        for obs in self.obstacles:
            if _intersects_segment_box(source_pos, target_pos, obs):
                total_attenuation += obs["attenuation_db"]

        # 4. Drop threshold
        if total_attenuation > 85.0:
            graph.remove_edge(source, target)
            continue

        # 5. Physics-inspired cost formula
        speed = max(bandwidth, 0.1)
        dynamic_cost = (ALPHA * (distance/speed) +
                        BETA * (1.0/bandwidth) +
                        GAMMA * total_attenuation +
                        DELTA * queue_depth)
        data["cost"] = round(dynamic_cost, 2)
    return graph
```

**Cost Parameters (module-level constants):**
| Constant | Value | Physical Meaning |
|----------|-------|------------------|
| `ALPHA` | 1.0 | Propagation delay weight |
| `BETA` | 100.0 | Transmission delay weight (inverse bandwidth) |
| `GAMMA` | 0.5 | Signal loss penalty |
| `DELTA` | 0.1 | Congestion penalty |

**Interview insight:** *Why apply costs dynamically?* Obstacles/queue depth change at runtime; base graph stores static properties only.

---

#### Pathfinding Methods

##### Dijkstra (Non-negative weights)
```python
def _dijkstra_path(self, graph, source, destination):
    return nx.shortest_path(graph, source, destination, weight="cost")
```
- **Complexity:** O(E + V log V) with binary heap
- **Guarantee:** Optimal for non-negative weights
- **NetworkX handles:** Priority queue, visited set, distance map

##### A* (Heuristic-guided Dijkstra)
```python
def _astar_path(self, graph, source, destination):
    def heuristic(u, v):
        u_pos = graph.nodes[u]["x"], graph.nodes[u]["y"]
        v_pos = graph.nodes[v]["x"], graph.nodes[v]["y"]
        return hypot(u_pos[0]-v_pos[0], u_pos[1]-v_pos[1])  # Euclidean

    return nx.astar_path(graph, source, destination, heuristic=heuristic, weight="cost")
```
- **Heuristic:** Euclidean distance (admissible: never overestimates true cost)
- **Speedup:** Explores fewer nodes when heuristic is informative
- **Same guarantee as Dijkstra** when heuristic is admissible

##### Bellman-Ford (Negative weights + simple paths)
```python
def _bellman_ford_path(self, graph, source, destination):
    has_negative = any(data.get("cost", 0) < 0 for _, _, data in graph.edges(data=True))
    if not has_negative:
        return nx.shortest_path(graph, source, destination, weight="cost")  # Dijkstra

    # Custom BFS + PQ for SIMPLE paths (no repeated vertices)
    import heapq
    pq = [(0.0, source, (source,), {source})]  # (cost, node, path_tuple, visited_set)
    best_cost = {source: 0.0}

    while pq:
        cost, node, path, visited = heapq.heappop(pq)
        if node == destination:
            return list(path)
        if cost > best_cost.get(node, inf): continue

        for neighbor in graph.neighbors(node):
            if neighbor in visited: continue  # ← KEY: no cycles
            w = graph.get_edge_data(node, neighbor).get("cost", 1.0)
            new_cost = cost + w
            if new_cost >= best_cost.get(neighbor, inf): continue
            best_cost[neighbor] = new_cost
            heapq.heappush(pq, (new_cost, neighbor, path+(neighbor,), visited|{neighbor}))

    raise ValueError("No path exists")
```

**Why custom implementation?**
- NetworkX's `bellman_ford_path` returns *walks* (can repeat vertices)
- In undirected graphs with negative edges, this creates infinite negative cycles (A-B-A-B...)
- **We need simple paths only** — no vertex visited twice
- State = `(node, visited_set)` → exponential worst case, but N≤40 keeps it tractable

**Interview gold:** *Explain the state space explosion and why it's acceptable here.*

---

#### Method: `route(source, destination, algorithm, remember=True)`

```python
def route(self, source, destination, algorithm="dijkstra", remember=True):
    # Validation
    if source in self.failed_nodes or destination in self.failed_nodes:
        raise ValueError("Source and destination must be active")

    # Use active graph WITH dynamic costs
    active_with_costs = self._active_graph_with_dynamic_costs()

    # Dispatch to algorithm
    if algorithm == "dijkstra":
        path = self._dijkstra_path(active_with_costs, source, destination)
    elif algorithm == "astar":
        path = self._astar_path(active_with_costs, source, destination)
    elif algorithm == "bellman_ford":
        path = self._bellman_ford_path(active_with_costs, source, destination)

    cost = self._path_weight(active_with_costs, path)

    if remember:
        self.original_route = list(path)
        self.source = source
        self.destination = destination
        self.last_algorithm = algorithm
        self.original_route_cost = round(cost, 2)  # ← STORED for recovery comparison

    return RouteResult(route=path, total_cost=round(cost,2), hop_count=len(path)-1, ...)
```

**Key design decisions:**
- **Routes on active graph + dynamic costs** — consistent with what user sees
- **`remember=True`** stores route for later recovery comparison
- **`original_route_cost` captured at routing time** — not recalculated later (obstacles may have changed)

---

#### Failure Injection

```python
def fail_link(self, source, target):
    key = _link_key(source, target)  # sorted tuple for undirected
    if key in self.failed_links: raise ValueError("Already failed")
    self.failed_links.add(key)
    self.failed_component = f"{source} — {target}"
    self.failure_type = "LINK"
    return self.failure_result(key in self.route_links(self.original_route))

def fail_node(self, node):
    if node in self.failed_nodes: raise ValueError("Already failed")
    self.failed_nodes.add(node)
    self.failed_component = node
    self.failure_type = "NODE"
    return self.failure_result(node in self.original_route)
```

- **Separate sets** for nodes vs links (different semantics)
- **`route_links(route)`** converts path → edge set for "was route affected?" check
- **Returns `FailureResult`** with updated network state + `affected_route` boolean

---

#### Recovery

```python
def recover(self):
    if not self.original_route or not self.source or not self.destination:
        raise ValueError("Find an initial route before attempting recovery")

    original_cost = self.original_route_cost  # ← Use stored cost!

    recovery_route, recovery_cost = self.route_on_graph(
        self.active_graph(), self.source, self.destination
    )

    if recovery_route is None:
        return RecoveryResult(status="NO ALTERNATIVE PATH", original_cost=original_cost, ...)

    return RecoveryResult(
        status="RECOVERED",
        original_cost=original_cost,
        recovery_cost=round(recovery_cost, 2),
        additional_cost=round(recovery_cost - original_cost, 2),
        original_hops=len(self.original_route)-1,
        recovery_hops=len(recovery_route)-1,
        failed_component=self.failed_component
    )
```

**Why use stored `original_route_cost`?**
- Recalculating on current graph would include new obstacles/attenuation
- Comparison would be unfair (original path didn't have those obstacles)
- **Stored cost = true baseline at time of routing**

---

#### Method: `route_on_graph(graph, source, destination)`

```python
def route_on_graph(self, graph, source, destination):
    # Apply dynamic costs to ANY graph passed in
    graph_with_costs = self._apply_dynamic_costs_to_graph(graph)
    # Use last_selected_algorithm for consistency
    return self._dispatch_algorithm(graph_with_costs, source, destination)
```

- **Used by:** `recover()`, `failure_result()`, `run_batch()`
- **Applies dynamic costs** to the passed graph (could be a broken copy)

---

### 3.2 Batch Simulation: `run_batch()`

```python
def run_batch(simulations, node_count, seed, density, algorithm, negative_weight_probability):
    rng = random.Random(seed)
    # ... accumulators ...

    engine = NetworkEngine()
    engine.last_algorithm = algorithm

    for i in range(simulations):
        sim_seed = rng.randrange(0, 2**31)
        graph = _make_graph(node_count, sim_seed, density, negative_weight_probability)
        nodes = list(graph.nodes)
        source, destination = rng.sample(nodes, 2)

        engine.graph = graph
        engine.failed_nodes.clear()
        engine.failed_links.clear()
        engine.obstacles.clear()
        engine.source = source
        engine.destination = destination

        # 1. Original route
        route_result = engine.route(source, destination, algorithm=algorithm, remember=True)
        if not route_result.reachable: continue

        # 2. Random failure
        failure_type = rng.choice(["link", "node"])
        if failure_type == "link":
            edge = rng.choice(list(graph.edges))
            engine.fail_link(*edge)
            affected = edge in route_links(route_result.route)
        else:
            failed_node = rng.choice(nodes)
            engine.fail_node(failed_node)
            affected = failed_node in route_result.route

        if not affected:
            engine.failed_nodes.clear(); engine.failed_links.clear()
            continue

        # 3. Recovery attempt
        try:
            recovery_result = engine.route(source, destination, algorithm=algorithm, remember=False)
            if recovery_result.reachable:
                successful += 1; recovery_costs.append(recovery_result.total_cost)
            else:
                failed += 1
        except ValueError:  # source/dest failed
            failed += 1

        # 4. Reset for next iteration
        engine.failed_nodes.clear(); engine.failed_links.clear()

    return SimulationResult(...)
```

**Design highlights:**
- **Single engine reused** — avoids object allocation overhead
- **Deterministic per-iteration seed** → reproducible results
- **Only counts "affected" routes** — failure not on path = not a recovery scenario
- **Handles source/dest failure gracefully** → catches `ValueError`, counts as failed recovery
- **Aggregates:** success rate, avg cost delta, hop delta, failure type breakdown

---

### 3.3 File: `backend/models.py` — Pydantic Contracts

```python
# Request Models
class NetworkGenerateInput(BaseModel):
    node_count: int = Field(ge=4, le=40)
    seed: int = Field(ge=0)
    density: float = Field(default=0.34, ge=0.15, le=0.9)
    negative_weight_probability: float = Field(default=0.0, ge=0.0, le=1.0)

class RouteInput(BaseModel):
    source: str = Field(min_length=1)
    destination: str = Field(min_length=1)
    algorithm: str = Field(default="dijkstra", pattern="^(dijkstra|astar|bellman_ford)$")

class LinkFailureInput(BaseModel):
    source: str | None = None
    target: str | None = None
    failures: list[list[str]] | None = None  # multi-failure support

class NodeFailureInput(BaseModel):
    node: str | None = None
    nodes: list[str] | None = None  # multi-failure support

# Response Models
class NetworkEdge(BaseModel):
    source: str
    target: str
    cost: float
    active: bool
    bandwidth: float | None = None
    attenuation_db: float | None = None
    queue_depth: int | None = None

class NetworkState(BaseModel):
    nodes: list[NetworkNode]
    edges: list[NetworkEdge]
    node_count: int
    edge_count: int
    connected: bool
    failed_nodes: list[str]
    failed_links: list[list[str]]
    has_negative_weights: bool = False
    negative_cycle: NegativeCycleResult | None = None

class RecoveryResult(BaseModel):
    status: Literal["RECOVERED", "NO ALTERNATIVE PATH"]
    original_route: list[str]
    recovery_route: list[str]
    original_cost: float
    recovery_cost: float | None
    additional_cost: float | None
    original_hops: int
    recovery_hops: int | None
    failed_component: str | None
```

**Key patterns:**
- **Validation at boundary** — Pydantic rejects bad input before hitting engine
- **Optional fields** for extensibility (bandwidth, attenuation, queue_depth)
- **Literal enums** for status fields — prevents typos
- **Multi-failure support** via `failures`/`nodes` arrays (backward compatible with single)

---

### 3.4 File: `backend/main.py` — FastAPI Routes

```python
app = FastAPI(title="NetRescue API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

engine = NetworkEngine()  # ← SINGLETON: shared across requests

# Health
@app.get("/api/healthz")
def health(): return {"status": "ok"}

# Network
@app.post("/api/network/generate")
def generate_network(request: NetworkGenerateInput):
    return engine.generate(request.node_count, request.seed, request.density, request.negative_weight_probability)

@app.post("/api/network/reset")
def reset_network():
    return engine.reset()

# Routing
@app.post("/api/route")
def find_route(request: RouteInput):
    return engine.route(request.source, request.destination, request.algorithm)

# Failures (support both single + multi)
@app.post("/api/failure/link")
def fail_link(request: LinkFailureInput):
    if request.failures:
        failures = request.failures
    elif request.source and request.target:
        failures = [(request.source, request.target)]
    else:
        raise ValueError("Provide failures list or source+target")
    results = [engine.fail_link(s, t) for s, t in failures]
    return results[0] if len(results) == 1 else {"results": results, "count": len(results)}

@app.post("/api/failure/node")
def fail_node(request: NodeFailureInput):
    # similar pattern

# Recovery
@app.post("/api/recover")
def recover_route():
    return engine.recover()

# Batch
@app.post("/api/simulate")
def simulate(request: SimulationInput):
    return run_batch(request.simulations, request.node_count, request.seed, request.density, request.algorithm, request.negative_weight_probability)

# Obstacles
@app.post("/api/obstacles/add")
def add_obstacle(request: ObstacleInput):
    return engine.add_obstacle(request.x, request.y, request.w, request.h, request.attenuation_db)
```

**Architecture notes:**
- **Singleton `engine`** — in-memory state shared across requests (no DB)
- **CORS `*`** — development only; restrict in production
- **Error wrapper** `user_error(ValueError) → HTTPException(400)` — clean error handling
- **Backward compatibility** — single-failure fields + multi-failure arrays

---

## 4. Frontend Deep Dive

### 4.1 File: `artifacts/netrescue/src/App.tsx` — Main Component

#### State Management

```typescript
// Server state (TanStack Query)
const queryClient = new QueryClient();
const generate = useGenerateNetwork();
const findRoute = useFindRoute();
const failLink = useFailLink();
const failNode = useFailNode();
const recover = useRecoverRoute();
const runSimulation = useRunSimulation();

// Local UI state
const [view, setView] = useState<'network' | 'simulations'>('network');
const [network, setNetwork] = useState<NetworkState>(fallbackNetwork);
const [route, setRoute] = useState<RouteResult | null>(null);
const [failure, setFailure] = useState<FailureResult | null>(null);
const [recovery, setRecovery] = useState<RecoveryResult | null>(null);
const [algorithm, setAlgorithm] = useState<'dijkstra' | 'astar' | 'bellman_ford'>('dijkstra');

// Animation state
const [animationTime, setAnimationTime] = useState(0);
const [animatePackets, setAnimatePackets] = useState(false);
const animationRef = useRef<number | null>(null);
```

**Pattern:** TanStack Query for server state (caching, loading, error), React state for UI.

---

#### Component: `Topology` — SVG Visualization

```tsx
function Topology({ network, route, recoveryRoute, failedComponent, animationTime, animatePackets, failedLinkPulse }) {
  const nodeMap = useMemo(() =>
    new Map(network.nodes.map(n => [n.id, {x: n.x, y: n.y}])), [network.nodes]);

  const routeEdges = useMemo(() => new Set(route.slice(0,-1).map((id,i)=>`${id}|${route[i+1]}`)), [route]);
  const recoveryEdges = useMemo(() => new Set(recoveryRoute.slice(0,-1).map((id,i)=>`${id}|${recoveryRoute[i+1]}`)), [recoveryRoute]);

  // Edge rendering
  const line = (source, target) => {
    const a = nodeMap.get(source), b = nodeMap.get(target);
    const failed = !network.edges.find(e => (e.source===source&&e.target===target)||...)?.active;
    const activeRoute = routeEdges.has(normal) || routeEdges.has(reverse);
    const activeRecovery = recoveryEdges.has(normal) || recoveryEdges.has(reverse);

    return <line
      x1={a.x * W/100} y1={a.y * H/100}
      x2={b.x * W/100} y2={b.y * H/100}
      stroke={failed ? 'red' : activeRecovery ? 'amber' : activeRoute ? 'cyan' : 'gray'}
      strokeWidth={activeRecovery || activeRoute ? 3 : 1.5}
      strokeDasharray={failed ? '6 5' : undefined}
    />;
  };

  // Packet animation — ONLY on active route
  {animatePackets && (
    <>
      {(() => {
        const activeRoute = recoveryRoute.length > 0 ? recoveryRoute : route;
        const color = recoveryRoute.length > 0 ? 'hsl(37 94% 62%)' : 'hsl(187 89% 55%)';
        const key = recoveryRoute.length > 0 ? 'recovery' : 'route';

        return activeRoute.slice(0,-1).map((source,i) => {
          const target = activeRoute[i+1];
          const a = nodeMap.get(source), b = nodeMap.get(target);
          const progress = ((animationTime/1000) + (i*0.1)) % 1;
          const px = a.x*W/100 + (b.x*W/100 - a.x*W/100)*progress;
          const py = a.y*H/100 + (b.y*H/100 - a.y*H/100)*progress;

          return (
            <g key={`packet-${key}-${i}`} filter="url(#packet-glow)">
              <circle cx={px} cy={py} r="5" fill="white" stroke={color} strokeWidth="1.5"/>
            </g>
          );
        });
      })()}
      <defs><filter id="packet-glow">...</filter></defs>
    </>
  )}
}
```

**Key frontend insights:**
- **Coordinate mapping:** Node positions stored as 0-100 percentages → scaled to SVG (760×430)
- **Edge deduplication:** Normal + reverse keys for undirected graph lookup
- **Packet animation:** Time-based progress per segment, staggered by index
- **Glow filter:** SVG `<feGaussianBlur>` + `<feMerge>` for visual pop
- **Active route logic:** Recovery route takes precedence if it exists

---

#### Animation Loop

```typescript
// Start/stop based on route existence
useEffect(() => {
  if ((routeList.length > 0 || recoveryList.length > 0) && !animatePackets) {
    setAnimatePackets(true); setAnimationTime(0);
  }
  if ((routeList.length === 0 && recoveryList.length === 0) && animatePackets) {
    setAnimatePackets(false);
    if (animationRef.current) cancelAnimationFrame(animationRef.current);
  }
}, [routeList, recoveryList, animatePackets]);

// RAF loop
useEffect(() => {
  if (!animatePackets) return;
  const animate = (time) => {
    setAnimationTime(time);
    animationRef.current = requestAnimationFrame(animate);
  };
  animationRef.current = requestAnimationFrame(animate);
  return () => { if (animationRef.current) cancelAnimationFrame(animationRef.current); };
}, [animatePackets]);
```

---

### 4.2 Auto-Generated API Client (`@workspace/api-client-react`)

- Generated from OpenAPI spec (`lib/api-spec/openapi.yaml`)
- Provides typed hooks: `useGenerateNetwork()`, `useFindRoute()`, etc.
- Handles request/response serialization, error states, caching

---

## 5. Algorithms & Data Structures

### 5.1 Graph Representation

| Structure | Use Case |
|-----------|----------|
| `nx.Graph` (undirected) | Full topology, active graph views |
| `dict` (node_id → {x,y}) | Position lookup for rendering/cost calc |
| `set[str]` | Failed nodes (O(1) membership) |
| `set[tuple[str,str]]` | Failed links (sorted tuple for undirected) |
| `list[dict]` | Obstacles [{x,y,w,h,attenuation_db}] |

### 5.2 Algorithm Comparison

| Aspect | Dijkstra | A* | Bellman-Ford (Custom) |
|--------|----------|-----|----------------------|
| **Weights** | ≥ 0 | ≥ 0 | Any (including negative) |
| **Complexity** | O(E + V log V) | O(E + V log V) best | O(V·E) worst, but simple-path state space |
| **Heuristic** | None | Euclidean distance | None |
| **Optimality** | Guaranteed | Guaranteed (admissible h) | Guaranteed (simple paths) |
| **Use Case** | Default | Large graphs, speed | Negative weights present |
| **NetworkX** | `shortest_path` | `astar_path` | Custom BFS+PQ |

### 5.3 Negative Weight Handling

- **Generation:** `_generate_cost()` returns -5 to -1 with probability `negative_weight_probability`
- **Detection:** `has_negative_weights` in `NetworkState` → frontend warns
- **Auto-selection:** Frontend switches to Bellman-Ford if negative weights detected
- **Cycle detection:** `_detect_negative_cycles()` runs Bellman-Ford on relevant component, filters trivial A-B-A cycles

---

## 6. API Design & Contracts

### 6.1 Endpoint Summary

| Method | Path | Request | Response | Purpose |
|--------|------|---------|----------|---------|
| GET | `/api/healthz` | — | `{status:"ok"}` | Health check |
| POST | `/api/network/generate` | `NetworkGenerateInput` | `NetworkState` | Create topology |
| POST | `/api/network/reset` | — | `NetworkState` | Clear failures/obstacles |
| POST | `/api/route` | `RouteInput` | `RouteResult` | Find shortest path |
| POST | `/api/failure/link` | `LinkFailureInput` | `FailureResult` | Fail link(s) |
| POST | `/api/failure/node` | `NodeFailureInput` | `FailureResult` | Fail node(s) |
| POST | `/api/recover` | — | `RecoveryResult` | Compute alternate path |
| POST | `/api/simulate` | `SimulationInput` | `SimulationResult` | Batch experiments |
| POST | `/api/obstacles/add` | `ObstacleInput` | `{status, count}` | Add obstacle |
| POST | `/api/obstacles/remove/{i}` | — | `{status, count}` | Remove obstacle |
| POST | `/api/obstacles/clear` | — | `{status, removed}` | Clear all obstacles |

### 6.2 Error Handling

```python
def user_error(error: ValueError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(error))

# Every endpoint wraps engine calls:
try:
    return engine.route(...)
except ValueError as error:
    raise user_error(error)
```

- **400 Bad Request** for all validation/logic errors
- **Error messages** are user-facing strings from engine
- **Frontend** displays via `ErrorNotice` component with retry button

---

## 7. Key Technical Decisions

| Decision | Rationale | Trade-off |
|----------|-----------|-----------|
| **In-memory only** | Simplicity, zero config, deterministic | No persistence, single-user |
| **NetworkX for graph** | Battle-tested algorithms, focus on domain logic | Extra dependency, less control |
| **Custom Bellman-Ford** | Need simple paths, not walks | More code to maintain |
| **Stored original cost** | Fair recovery comparison (obstacles change) | Extra field to manage |
| **SVG visualization** | Crisp at any scale, DOM-accessible for tooltips | Slower than Canvas for 1000s of nodes |
| **TanStack Query** | Caching, deduping, loading/error states | Learning curve |
| **Single engine singleton** | Shared state across requests | Not horizontally scalable |

---

## 8. System Design & Scalability

### Current Limits
- **Nodes:** ≤ 40 (UI slider max)
- **Simulations:** ≤ 1,000 per batch
- **Concurrency:** Single process, no locking (race conditions possible)

### Scaling Strategies

| Bottleneck | Solution |
|------------|----------|
| **Concurrent users** | Redis for session state, multiple engine instances |
| **Large graphs (10k+)** | Hierarchical routing, contraction hierarchies, landmark-based A* |
| **Batch simulation time** | Parallelize iterations (Ray, multiprocessing, or worker queue) |
| **Real-time updates** | WebSocket for live packet positions, SSE for simulation progress |
| **Persistence** | PostgreSQL + PostGIS for topology storage/sharing |

### Horizontal Scaling Architecture (Future)

```
                    ┌─────────────┐
                    │  Load Balancer  │
                    └──────┬──────┘
           ┌──────────────┼──────────────┐
           ▼              ▼              ▼
      ┌─────────┐   ┌─────────┐   ┌─────────┐
      │API Pod 1│   │API Pod 2│   │API Pod N│  (stateless, shared Redis)
      └────┬────┘   └────┬────┘   └────┬────┘
           │             │             │
           └─────────────┼─────────────┘
                         ▼
                  ┌─────────────┐
                  │   Redis     │  (session state: graph, failures, obstacles)
                  └─────────────┘
```

---

## 9. Interview Questions & Model Answers

### Q1: "Walk me through how a shortest path is computed in your system."

**Answer:**
1. **Frontend** calls `POST /api/route` with `{source, destination, algorithm}`
2. **FastAPI** validates via `RouteInput` Pydantic model
3. **Engine.route()** validates source/dest are active and exist
4. **Builds active graph:** Copies full graph, removes failed nodes/links
5. **Applies dynamic costs:** For each edge, computes distance, adds obstacle attenuation, checks 85dB drop threshold, calculates cost using physics formula
6. **Dispatches algorithm:** Dijkstra (default), A* (with Euclidean heuristic), or custom Bellman-Ford (for negative weights)
7. **Returns:** Path (node list), total cost, hop count, reachability
8. **If `remember=True`:** Stores path + cost for later recovery comparison
9. **Frontend** updates state, triggers packet animation on the route

---

### Q2: "Why did you implement Bellman-Ford yourself instead of using NetworkX?"

**Answer:**
NetworkX's `bellman_ford_path` returns *walks* (vertices can repeat). In undirected graphs with negative edges, this creates infinite negative cycles like A-B-A-B... because each back-and-forth traversal reduces cost. Our simulator needs *simple paths* (no repeated vertices) — a path that visits each node at most once.

My implementation uses a priority queue with state `(cost, node, path_tuple, visited_set)`. When expanding a node, I skip neighbors already in `visited_set`. This guarantees simple paths. The state space is exponential worst-case, but with N≤40 and sparse graphs, it's fast enough. I also fall back to Dijkstra when no negative weights exist.

---

### Q3: "How do you ensure the generated graph is always connected?"

**Answer:**
Two-phase generation:
1. **Spanning tree first:** For N nodes, connect node i to random parent in [0, i-1]. This creates N-1 edges and guarantees connectivity by construction.
2. **Add redundant edges:** Compute all possible non-existing edges, shuffle, add up to `density * N*(N-1)/2` total edges.

This is O(N²) for the possible edges list, but N≤40 makes it trivial. The key insight: starting with a random spanning tree is simpler and more reliable than generating random graphs until one is connected.

---

### Q4: "Explain your link cost model. Why those terms?"

**Answer:**
`Cost = α·(distance/speed) + β·(1/bandwidth) + γ·(attenuation_dB) + δ·(queue_depth)`

- **distance/speed** → propagation delay (physics: time = distance / velocity)
- **1/bandwidth** → transmission delay (time to push packet onto link)
- **attenuation_dB** → signal quality penalty (higher loss = less reliable = higher effective cost)
- **queue_depth** → congestion penalty (more queued packets = more delay)

Parameters (α=1, β=100, γ=0.5, δ=0.1) weight each factor. Bandwidth dominates (β=100) because transmission delay is typically larger than propagation delay in packet networks. Obstacles add attenuation when they intersect the link segment; >85dB drops the link entirely.

---

### Q5: "How does recovery work? Why store the original cost?"

**Answer:**
1. User finds route → `engine.route()` stores `original_route` + `original_route_cost`
2. User injects failure → `fail_link()` adds to `failed_links` set
3. User clicks "Recover" → `engine.recover()`:
   - Uses **stored** `original_route_cost` (not recalculated!)
   - Runs `route_on_graph(active_graph())` with same algorithm
   - Compares new cost vs stored cost → `additional_cost = recovery - original`

**Why stored cost?** Obstacles can be added/removed between routing and recovery. If we recalculated original cost on the *current* graph, it would include new obstacles the original path didn't experience — unfair comparison. Stored cost = true baseline at time of routing.

---

### Q6: "What happens if the source or destination node fails during batch simulation?"

**Answer:**
In `run_batch()`, after injecting a random node failure, I call `engine.route()` for recovery. If the failed node was the source or destination, the engine raises `ValueError("Source and destination must be active")`. The batch loop catches this and counts it as a **failed recovery** — not a crash. This is correct: if your endpoint dies, you can't recover to it.

---

### Q7: "How does the packet animation know which route to show?"

**Answer:**
In `Topology` component:
```tsx
const activeRoute = recoveryRoute.length > 0 ? recoveryRoute : route;
```
If a recovery route exists (user clicked "Calculate Recovery" and it succeeded), packets flow on the **recovery route** (amber). Otherwise, they flow on the **original route** (cyan). This prevents the confusing UX of packets moving through failed links.

Animation uses `requestAnimationFrame` with time-based progress: each segment gets a staggered offset (`i * 0.1`) so packets appear spaced out. SVG glow filter adds visual pop.

---

### Q8: "How would you scale this to 10,000 nodes?"

**Answer:**
1. **Algorithm:** Dijkstra with binary heap is O(E log V) — too slow for 10k. Use **Contraction Hierarchies** or **Transit Node Routing** (preprocess graph, answer queries in microseconds).
2. **A* with landmarks:** Precompute distances to ~16 landmark nodes; use as heuristic for fast point-to-point.
3. **Batch simulation:** Parallelize iterations across workers (each iteration independent). Use Ray or Celery.
3. **Frontend:** Switch SVG → Canvas/WebGL for rendering; virtualize node rendering (only visible viewport).
4. **State:** Move engine to Redis-backed sessions; stateless API pods behind load balancer.
5. **Cost model:** Precompute static costs; only dynamic factors (queue depth) update at runtime.

---

### Q9: "What are the concurrency issues with the current singleton engine?"

**Answer:**
`engine = NetworkEngine()` is a module-level singleton. FastAPI runs async, but engine methods are synchronous and mutate shared state (`failed_nodes`, `failed_links`, `original_route`, etc.). Two concurrent requests could:
- Overwrite each other's `original_route`/`original_cost`
- Race on failure injection (check-then-act not atomic)
- See inconsistent state during recovery

**Fixes:**
- Per-request engine instances (stateless, graph passed in)
- Or Redis-backed sessions with optimistic locking
- Or asyncio locks per session ID

---

### Q10: "How do you test deterministic batch simulations?"

**Answer:**
`run_batch(seed=42)` uses `random.Random(seed)` for **all** randomness:
- Per-simulation seed: `sim_seed = rng.randrange(2**31)` → deterministically derived from main seed
- Graph generation, node selection, failure type, edge/node choice — all from same RNG stream

Test: `run_batch(25, 10, 42, 0.34)` called twice produces **identical** `SimulationResult` (verified by `model_dump() == model_dump()`). This catches regressions in algorithms, cost model, failure logic.

---

## 10. Technologies & Tools Reference

### Backend
| Tool | Version | Purpose |
|------|---------|---------|
| Python | 3.11+ | Runtime |
| FastAPI | 0.100+ | Web framework, auto OpenAPI |
| Uvicorn | 0.29+ | ASGI server |
| NetworkX | 3.2+ | Graph algorithms |
| Pydantic | 2.7+ | Validation, serialization |
| pytest | 7.4+ | Testing |

### Frontend
| Tool | Version | Purpose |
|------|---------|---------|
| React | 18.2+ | UI library |
| TypeScript | 5.3+ | Type safety |
| Vite | 5.0+ | Build tool, dev server |
| TanStack Query | 5.0+ | Server state management |
| Tailwind CSS | 3.4+ | Utility-first styling |
| shadcn/ui | — | Accessible component primitives |
| Lucide React | — | Icons |
| Wouter | 3.1+ | Minimalist routing |

### DevOps
| Tool | Purpose |
|------|---------|
| Docker Compose | Multi-container orchestration |
| pnpm | Fast, disk-efficient package manager |
| ESLint/Prettier | Code quality |

---

## 11. Code Walkthrough Scripts

### Script 1: "Generate → Route → Fail → Recover" (2 min)
```
1. Open http://localhost:4000 (or 5173)
2. Click "Generate topology" (default 12 nodes, seed 17)
3. Source: N1, Destination: N12, Algorithm: Dijkstra → "Find lowest-cost route"
4. Observe cyan path + packets flowing
5. "Inject failure" → Link → select an edge ON the path → "Inject link failure"
6. Path turns dashed red, packets STOP (animation switches to recovery only)
7. "Calculate recovery" → amber path appears, packets flow on NEW path
8. Readout shows: original cost, recovery cost, delta, hop delta
```

### Script 2: "Negative Weights → Bellman-Ford" (1 min)
```
1. Set "Negative weight probability" to 0.3
2. Generate topology → notice warning banner "Negative weights detected — Bellman-Ford required"
3. Click "Auto-select" or manually choose Bellman-Ford
4. Route → works correctly (Dijkstra would throw error)
5. Explain: custom Bellman-Ford handles negative weights with simple-path constraint
```

### Script 3: "Batch Simulation" (1 min)
```
1. Switch to "Simulations" tab (top right)
2. Set iterations: 100, algorithm: A*, negative weight prob: 0
3. "Run simulation" → watch metrics populate
4. Explain: deterministic, reproducible, aggregates recovery success rate, cost overhead
```

### Script 4: "Obstacle Shadowing" (1 min)
```
1. Back in Network view, generate topology
2. (API only currently) POST /api/obstacles/add with x=50,y=50,w=20,h=20,attenuation_db=30
3. Route across the obstacle → cost increases, packets detour if alternate path cheaper
4. Add high attenuation (60dB) → link drops (85dB threshold), route recomputes
```

---

## Appendix: File Line Reference

| File | Key Lines |
|------|-----------|
| `engine.py` | `_make_graph`: 81-140, `active_graph`: 179-183, `_active_graph_with_dynamic_costs`: 185-223, `route`: 316-356, `_bellman_ford_path`: 439-490, `recover`: 570-600, `run_batch`: 637-715 |
| `models.py` | Request models: 8-41, Response models: 43-119 |
| `main.py` | Endpoints: 42-148 |
| `App.tsx` | `Topology`: 93-236, `AppShell`: 238-504, Animation: 289-321 |

---

## Final Tips for Interview

1. **Draw the architecture** on whiteboard — show data flow
2. **Know the cost formula by heart** — explain each term physically
3. **Be ready to code** the Bellman-Ford simple-path variant
4. **Discuss trade-offs** honestly (in-memory limits, singleton issues)
5. **Connect frontend to backend** — how animation reflects engine state
6. **Mention testing strategy** — deterministic seeds, property-based testing ideas
7. **Have extension ideas ready** — persistence, WebSockets, ML, hierarchical routing

---

*Good luck! This project demonstrates full-stack depth: algorithms, API design, state management, visualization, and systems thinking.*