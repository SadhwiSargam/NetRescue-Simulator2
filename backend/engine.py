from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Iterable

import networkx as nx
import math

# Link cost model parameters
ALPHA = 1.0    # distance/speed weight
BETA = 100.0   # bandwidth weight
GAMMA = 0.5    # attenuation weight
DELTA = 0.1    # queue depth weight

from .models import (
    FailureResult,
    NegativeCycleResult,
    NetworkEdge,
    NetworkNode,
    NetworkState,
    RecoveryResult,
    RouteResult,
    SimulationResult,
)


def _round(value: float) -> float:
    return round(float(value), 2)


def _link_key(source: str, target: str) -> tuple[str, str]:
    return tuple(sorted((source, target)))


def _intersects_segment_box(p1, p2, box_x, box_y, box_w, box_h) -> bool:
    """
    Check if a line segment (p1 to p2) intersects an axis-aligned box.
    Box is defined by center (box_x, box_y), width (box_w), and height (box_h).
    Returns True if there is an intersection.
    """
    # Convert box to min/max coordinates
    x_min = box_x - box_w / 2
    x_max = box_x + box_w / 2
    y_min = box_y - box_h / 2
    y_max = box_y + box_h / 2

    # Check if either endpoint is inside the box
    if (x_min <= p1[0] <= x_max and y_min <= p1[1] <= y_max) or \
       (x_min <= p2[0] <= x_max and y_min <= p2[1] <= y_max):
        return True

    # Check if segment intersects any of the box's four edges
    # Top edge: (x_min, y_max) to (x_max, y_max)
    if _segments_intersect(p1, p2, (x_min, y_max), (x_max, y_max)):
        return True
    # Bottom edge: (x_min, y_min) to (x_max, y_min)
    if _segments_intersect(p1, p2, (x_min, y_min), (x_max, y_min)):
        return True
    # Left edge: (x_min, y_min) to (x_min, y_max)
    if _segments_intersect(p1, p2, (x_min, y_min), (x_min, y_max)):
        return True
    # Right edge: (x_max, y_min) to (x_max, y_max)
    if _segments_intersect(p1, p2, (x_max, y_min), (x_max, y_max)):
        return True

    return False


def _segments_intersect(p1, p2, p3, p4) -> bool:
    """
    Check if two line segments (p1-p2 and p3-p4) intersect.
    Uses the cross-product method.
    """
    def ccw(A, B, C):
        return (C[1] - A[1]) * (B[0] - A[0]) > (B[1] - A[1]) * (C[0] - A[0])

    return ccw(p1, p3, p4) != ccw(p2, p3, p4) and ccw(p1, p2, p3) != ccw(p1, p2, p4)


def _make_graph(
    node_count: int,
    seed: int,
    density: float,
    negative_weight_probability: float = 0.0,
) -> nx.Graph:
    rng = random.Random(seed)
    graph = nx.Graph()
    node_ids = [f"N{i}" for i in range(1, node_count + 1)]

    for index, node_id in enumerate(node_ids):
        angle = (index / node_count) * 6.283185307
        radius = 34 + ((index * 17) % 16)
        graph.add_node(
            node_id,
            x=_round(50 + radius * __import__("math").cos(angle)),
            y=_round(50 + radius * __import__("math").sin(angle)),
        )

    # Helper to generate edge cost with optional negative weights
    def _generate_cost() -> int:
        if negative_weight_probability > 0 and rng.random() < negative_weight_probability:
            # Negative weight: -5 to -1
            return rng.randint(-5, -1)
        # Positive weight: 1 to 9
        return rng.randint(1, 9)

    # Start with a random spanning tree so every generated topology is connected.
    for index in range(1, node_count):
        parent = rng.randrange(index)
        # Initialize with default values for new link properties
        graph.add_edge(
            node_ids[index],
            node_ids[parent],
            cost=_generate_cost(),
            bandwidth=100.0,  # Default 100 Mbps
            attenuation_db=0.0,  # No attenuation initially
            queue_depth=0  # No queue depth initially
        )

    # Add a small number of redundant links according to the requested density.
    possible_edges = [
        (node_ids[left], node_ids[right])
        for left in range(node_count)
        for right in range(left + 1, node_count)
        if not graph.has_edge(node_ids[left], node_ids[right])
    ]
    rng.shuffle(possible_edges)
    target_edges = max(node_count - 1, round(node_count * (node_count - 1) * density / 2))
    for source, target in possible_edges[: max(0, target_edges - graph.number_of_edges())]:
        graph.add_edge(
            source,
            target,
            cost=_generate_cost(),
            bandwidth=100.0,  # Default 100 Mbps
            attenuation_db=0.0,  # No attenuation initially
            queue_depth=0  # No queue depth initially
        )

    return graph


@dataclass
class NetworkEngine:
    graph: nx.Graph | None = None
    failed_nodes: set[str] = field(default_factory=set)
    failed_links: set[tuple[str, str]] = field(default_factory=set)
    obstacles: list[dict] = field(default_factory=list)  # List of obstacle dictionaries
    seed: int = 42
    density: float = 0.34
    original_route: list[str] = field(default_factory=list)
    source: str | None = None
    destination: str | None = None
    failed_component: str | None = None
    failure_type: str | None = None
    last_algorithm: str = field(default="dijkstra")  # Track last used algorithm
    original_route_cost: float = 0.0  # Store cost when route was originally found

    def generate(
        self, node_count: int, seed: int, density: float, negative_weight_probability: float = 0.0
    ) -> NetworkState:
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

    def require_graph(self) -> nx.Graph:
        if self.graph is None:
            raise ValueError("Network has not been generated")
        return self.graph

    def active_graph(self) -> nx.Graph:
        graph = self.require_graph().copy()
        graph.remove_nodes_from(self.failed_nodes)
        graph.remove_edges_from(self.failed_links)
        return graph

    def _active_graph_with_dynamic_costs(self) -> nx.Graph:
        """Return active graph with edge costs updated for obstacles, queue depth, etc."""
        graph = self.active_graph()
        for source, target, data in graph.edges(data=True):
            source_pos = (float(graph.nodes[source]["x"]), float(graph.nodes[source]["y"]))
            target_pos = (float(graph.nodes[target]["x"]), float(graph.nodes[target]["y"]))
            distance = math.sqrt(
                (source_pos[0] - target_pos[0]) ** 2 +
                (source_pos[1] - target_pos[1]) ** 2
            )
            bandwidth = data.get("bandwidth", 100.0)
            base_attenuation_db = data.get("attenuation_db", 0.0)
            queue_depth = data.get("queue_depth", 0)

            # Add obstacle attenuation
            total_attenuation_db = base_attenuation_db
            for obstacle in self.obstacles:
                if _intersects_segment_box(
                    source_pos, target_pos,
                    obstacle["x"], obstacle["y"],
                    obstacle["w"], obstacle["h"]
                ):
                    total_attenuation_db += obstacle["attenuation_db"]

            # Check if link should be dropped due to high attenuation
            if total_attenuation_db > 85.0:
                graph.remove_edge(source, target)
                continue

            # Calculate dynamic cost
            speed = max(bandwidth, 0.1)
            dynamic_cost = (
                ALPHA * (distance / speed) +
                BETA * (1.0 / bandwidth) +
                GAMMA * total_attenuation_db +
                DELTA * queue_depth
            )
            data["cost"] = _round(dynamic_cost)
        return graph

    def state(self) -> NetworkState:
        graph = self.require_graph()
        nodes = [
            NetworkNode(
                id=node_id,
                active=node_id not in self.failed_nodes,
                x=float(graph.nodes[node_id]["x"]),
                y=float(graph.nodes[node_id]["y"]),
            )
            for node_id in graph.nodes
        ]
        edges = []
        for source, target, data in graph.edges(data=True):
            # Get node positions for distance calculation
            source_pos = (float(graph.nodes[source]["x"]), float(graph.nodes[source]["y"]))
            target_pos = (float(graph.nodes[target]["x"]), float(graph.nodes[target]["y"]))

            # Calculate Euclidean distance
            distance = math.sqrt(
                (source_pos[0] - target_pos[0]) ** 2 +
                (source_pos[1] - target_pos[1]) ** 2
            )

            # Get link properties with defaults
            bandwidth = data.get("bandwidth", 100.0)  # Mbps
            base_attenuation_db = data.get("attenuation_db", 0.0)
            queue_depth = data.get("queue_depth", 0)

            # Check for obstacle intersections and accumulate attenuation
            total_attenuation_db = base_attenuation_db
            for obstacle in self.obstacles:
                if _intersects_segment_box(
                    source_pos, target_pos,
                    obstacle["x"], obstacle["y"],
                    obstacle["w"], obstacle["h"]
                ):
                    total_attenuation_db += obstacle["attenuation_db"]

            # Check if total attenuation exceeds drop threshold (85 dB)
            # If so, treat the edge as failed by setting active to False
            edge_active = (
                source not in self.failed_nodes
                and target not in self.failed_nodes
                and _link_key(source, target) not in self.failed_links
                and total_attenuation_db <= 85.0  # Drop threshold
            )

            # Get the original edge cost from the graph (preserves negative weights)
            original_cost = data.get("cost", 1.0)

            # Calculate dynamic cost for display/reference (but don't overwrite original)
            # Avoid division by zero
            speed = max(bandwidth, 0.1)  # Minimum speed to prevent division by zero

            dynamic_cost = (
                ALPHA * (distance / speed) +
                BETA * (1.0 / bandwidth) +
                GAMMA * total_attenuation_db +
                DELTA * queue_depth
            )

            # Use original cost (which may be negative) for routing, dynamic cost for display if positive
            # If original cost is negative, keep it; otherwise use dynamic cost
            display_cost = original_cost if original_cost < 0 else _round(dynamic_cost)

            edges.append(
                NetworkEdge(
                    source=source,
                    target=target,
                    cost=display_cost,
                    active=edge_active,
                    bandwidth=bandwidth,
                    attenuation_db=total_attenuation_db,  # Store total attenuation
                    queue_depth=queue_depth,
                )
            )
        # Check if any edge has negative weight
        has_negative_weights = any(data.get("cost", 0) < 0 for _, _, data in graph.edges(data=True))

        return NetworkState(
            nodes=nodes,
            edges=edges,
            node_count=graph.number_of_nodes(),
            edge_count=graph.number_of_edges(),
            connected=nx.is_connected(graph) if graph.number_of_nodes() else False,
            failed_nodes=sorted(self.failed_nodes),
            failed_links=[list(link) for link in sorted(self.failed_links)],
            has_negative_weights=has_negative_weights,
            negative_cycle=None,  # Only populated when Bellman-Ford routing fails
        )

    def route(self, source: str, destination: str, algorithm: str = "dijkstra", remember: bool = True) -> RouteResult:
        graph = self.require_graph()
        if source not in graph or destination not in graph:
            raise ValueError("Source or destination node does not exist")
        if source in self.failed_nodes or destination in self.failed_nodes:
            raise ValueError("Source and destination must be active")
        if source == destination:
            raise ValueError("Source and destination must be different")

        # Use active graph with dynamic costs applied
        active_with_costs = self._active_graph_with_dynamic_costs()
        try:
            if algorithm == "dijkstra":
                path = self._dijkstra_path(active_with_costs, source, destination)
                cost = self._path_weight(active_with_costs, path)
            elif algorithm == "astar":
                path = self._astar_path(active_with_costs, source, destination)
                cost = self._path_weight(active_with_costs, path)
            elif algorithm == "bellman_ford":
                path = self._bellman_ford_path(active_with_costs, source, destination)
                cost = self._path_weight(active_with_costs, path)
            else:
                # Default to dijkstra
                path = self._dijkstra_path(active_with_costs, source, destination)
                cost = self._path_weight(active_with_costs, path)
        except (ValueError, nx.NetworkXNoPath):
            raise ValueError("No path exists between source and destination")
        except nx.NetworkXUnbounded:
            # Negative cycle detected during Bellman-Ford
            raise ValueError("Negative cycle detected - shortest path is undefined")
        if remember:
            self.original_route = list(path)
            self.source = source
            self.destination = destination
            self.last_algorithm = algorithm
            self.original_route_cost = _round(cost)
        return RouteResult(
            route=list(path),
            total_cost=_round(cost),
            hop_count=max(0, len(path) - 1),
            reachable=True,
            source=source,
            destination=destination,
        )

    def route_on_graph(
        self, graph: nx.Graph, source: str, destination: str
    ) -> tuple[list[str] | None, float | None]:
        """Find route on a graph with dynamic costs applied (obstacles, queue depth, etc.)"""
        # Apply dynamic costs to the graph copy
        graph_with_costs = self._apply_dynamic_costs_to_graph(graph)
        try:
            if self.last_algorithm == "dijkstra":
                path = self._dijkstra_path(graph_with_costs, source, destination)
                cost = self._path_weight(graph_with_costs, path)
            elif self.last_algorithm == "astar":
                path = self._astar_path(graph_with_costs, source, destination)
                cost = self._path_weight(graph_with_costs, path)
            elif self.last_algorithm == "bellman_ford":
                path = self._bellman_ford_path(graph_with_costs, source, destination)
                cost = self._path_weight(graph_with_costs, path)
            else:
                # Default to dijkstra
                path = self._dijkstra_path(graph_with_costs, source, destination)
                cost = self._path_weight(graph_with_costs, path)
            return list(path), float(cost)
        except (ValueError, nx.NetworkXNoPath, nx.NodeNotFound, nx.NetworkXUnbounded):
            return None, None

    def _apply_dynamic_costs_to_graph(self, graph: nx.Graph) -> nx.Graph:
        """Apply dynamic costs (obstacles, attenuation, queue depth) to a graph copy"""
        graph = graph.copy()
        for source, target, data in graph.edges(data=True):
            source_pos = (float(graph.nodes[source]["x"]), float(graph.nodes[source]["y"]))
            target_pos = (float(graph.nodes[target]["x"]), float(graph.nodes[target]["y"]))
            distance = math.sqrt(
                (source_pos[0] - target_pos[0]) ** 2 +
                (source_pos[1] - target_pos[1]) ** 2
            )
            bandwidth = data.get("bandwidth", 100.0)
            base_attenuation_db = data.get("attenuation_db", 0.0)
            queue_depth = data.get("queue_depth", 0)

            # Add obstacle attenuation
            total_attenuation_db = base_attenuation_db
            for obstacle in self.obstacles:
                if _intersects_segment_box(
                    source_pos, target_pos,
                    obstacle["x"], obstacle["y"],
                    obstacle["w"], obstacle["h"]
                ):
                    total_attenuation_db += obstacle["attenuation_db"]

            # Check if link should be dropped due to high attenuation
            if total_attenuation_db > 85.0:
                graph.remove_edge(source, target)
                continue

            # Calculate dynamic cost
            speed = max(bandwidth, 0.1)
            dynamic_cost = (
                ALPHA * (distance / speed) +
                BETA * (1.0 / bandwidth) +
                GAMMA * total_attenuation_db +
                DELTA * queue_depth
            )
            data["cost"] = _round(dynamic_cost)
        return graph

    def fail_link(self, source: str, target: str) -> FailureResult:
        graph = self.require_graph()
        key = _link_key(source, target)
        if not graph.has_edge(source, target):
            raise ValueError("Link does not exist")
        if key in self.failed_links:
            raise ValueError("Failure already exists for this link")
        if source in self.failed_nodes or target in self.failed_nodes:
            raise ValueError("Cannot fail a link connected to a failed node")
        self.failed_links.add(key)
        self.failed_component = f"{source} — {target}"
        self.failure_type = "LINK"
        return self.failure_result(key in self.route_links(self.original_route))

    def fail_node(self, node: str) -> FailureResult:
        graph = self.require_graph()
        if node not in graph:
            raise ValueError("Node does not exist")
        if node in self.failed_nodes:
            raise ValueError("Failure already exists for this node")
        self.failed_nodes.add(node)
        self.failed_component = node
        self.failure_type = "NODE"
        return self.failure_result(node in self.original_route)

    def route_links(self, route: Iterable[str]) -> set[tuple[str, str]]:
        values = list(route)
        return {_link_key(values[index], values[index + 1]) for index in range(len(values) - 1)}

    def _dijkstra_path(self, graph: nx.Graph, source: str, destination: str) -> list[str]:
        """Find shortest path using Dijkstra's algorithm"""
        try:
            return nx.shortest_path(graph, source, destination, weight="cost")
        except nx.NetworkXNoPath:
            raise ValueError("No path exists between source and destination")
        except ValueError as e:
            if "negative weight" in str(e).lower() or "contradictory" in str(e).lower():
                raise ValueError("Dijkstra cannot handle negative weights — use Bellman-Ford algorithm")
            raise

    def _astar_path(self, graph: nx.Graph, source: str, destination: str) -> list[str]:
        """Find shortest path using A* algorithm with Euclidean heuristic"""
        try:
            # Define heuristic function based on Euclidean distance
            def heuristic(u, v):
                u_pos = (float(graph.nodes[u]["x"]), float(graph.nodes[u]["y"]))
                v_pos = (float(graph.nodes[v]["x"]), float(graph.nodes[v]["y"]))
                return math.sqrt(
                    (u_pos[0] - v_pos[0]) ** 2 +
                    (u_pos[1] - v_pos[1]) ** 2
                )

            return nx.astar_path(graph, source, destination, heuristic=heuristic, weight="cost")
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            raise ValueError("No path exists between source and destination")
        except ValueError as e:
            if "negative weight" in str(e).lower() or "contradictory" in str(e).lower():
                raise ValueError("A* cannot handle negative weights — use Bellman-Ford algorithm")
            raise

    def _bellman_ford_path(self, graph: nx.Graph, source: str, destination: str) -> list[str]:
        """Find shortest simple path (no repeated vertices) in graph with possible negative weights.
        Uses a modified Dijkstra-like approach with state (node, visited_set) for small graphs.
        Falls back to standard Bellman-Ford if no negative weights."""
        # Check if there are any negative weights
        has_negative = any(data.get("cost", 0) < 0 for _, _, data in graph.edges(data=True))

        if not has_negative:
            # No negative weights - use standard Dijkstra
            try:
                return nx.shortest_path(graph, source, destination, weight="cost")
            except nx.NetworkXNoPath:
                raise ValueError("No path exists between source and destination")

        # Has negative weights - use BFS with priority queue tracking visited nodes
        # This finds shortest simple paths (no repeated vertices)
        import heapq

        # State: (total_cost, current_node, path_as_tuple, visited_set)
        # Using tuple for path to make it hashable
        initial_state = (0.0, source, (source,), {source})
        pq = [initial_state]
        best_cost = {source: 0.0}  # node -> best cost (for pruning)

        while pq:
            cost, node, path, visited = heapq.heappop(pq)

            if node == destination:
                return list(path)

            # Prune if we've found a better path to this node
            if cost > best_cost.get(node, float('inf')):
                continue

            for neighbor in graph.neighbors(node):
                if neighbor in visited:
                    continue  # Skip cycles - only simple paths

                edge_data = graph.get_edge_data(node, neighbor)
                w = edge_data.get("cost", 1.0) if edge_data else 1.0
                new_cost = cost + w

                # Prune if not better than known best to this neighbor
                if new_cost >= best_cost.get(neighbor, float('inf')):
                    continue

                best_cost[neighbor] = new_cost
                new_path = path + (neighbor,)
                new_visited = visited | {neighbor}
                heapq.heappush(pq, (new_cost, neighbor, new_path, new_visited))

        raise ValueError("No path exists between source and destination")

    def _path_weight(self, graph: nx.Graph, path: list[str]) -> float:
        """Calculate the total weight of a path"""
        if not path or len(path) < 2:
            return 0.0
        return nx.path_weight(graph, path, weight="cost")

    def _detect_negative_cycles(self, graph: nx.Graph, algorithm: str = "dijkstra") -> tuple[bool, list[str] | None, float | None]:
        """Detect negative cycles that affect pathfinding.
        Only runs for Bellman-Ford algorithm since Dijkstra/A* don't handle negative weights.
        Checks the component containing source/destination if set.
        Filters out trivial 2-edge back-and-forth cycles (A-B-A) which are artifacts of undirected graphs.
        Returns (has_negative_cycle, cycle_nodes, cycle_cost)"""
        # Only detect for Bellman-Ford since other algorithms don't support negative weights
        if algorithm != "bellman_ford":
            return False, None, None

        try:
            # Determine which component to check
            target_component = None

            # If source and destination are set, check their component
            if self.source and self.destination and self.source in graph and self.destination in graph:
                for component in nx.connected_components(graph):
                    if self.source in component and self.destination in component:
                        target_component = component
                        break

            # If no specific component, check the largest component
            if target_component is None and graph.number_of_nodes() > 0:
                target_component = max(nx.connected_components(graph), key=len)

            if target_component is None or len(target_component) < 3:
                return False, None, None

            subgraph = graph.subgraph(target_component)

            # Check for negative cycles reachable from source
            if self.source and self.source in subgraph:
                try:
                    nx.bellman_ford_predecessor_and_distance(subgraph, self.source, weight="cost")
                except nx.NetworkXUnbounded:
                    cycle = nx.find_negative_cycle(subgraph, self.source, weight="cost")
                    if cycle and self._is_meaningful_cycle(cycle, subgraph):
                        cycle_cost = nx.path_weight(subgraph, cycle, weight="cost")
                        return True, cycle, cycle_cost
        except Exception:
            pass
        return False, None, None

    def _is_meaningful_cycle(self, cycle: list[str], graph: nx.Graph) -> bool:
        """Check if a cycle is meaningful (not just A-B-A back-and-forth on a single edge)."""
        # Cycle format from find_negative_cycle: [A, B, A] or [A, B, C, A]
        # A meaningful cycle has at least 3 unique edges (4+ nodes in the list including return)
        if len(cycle) < 4:
            return False
        # Check if it's just A-B-A pattern (only 2 unique nodes besides start/end)
        unique_nodes = set(cycle[:-1])  # Exclude the repeated last node
        if len(unique_nodes) < 3:
            return False
        # Check if any edge in the cycle has negative weight (the cycle should involve negative edges)
        # Actually, the cycle is negative overall, so at least one edge must be negative
        return True

    def failure_result(self, affected: bool) -> FailureResult:
        reachable = False
        if self.source and self.destination:
            _, recovery_cost = self.route_on_graph(
                self.active_graph(), self.source, self.destination
            )
            reachable = recovery_cost is not None
        return FailureResult(
            failure_type=self.failure_type or "LINK",
            failed_component=self.failed_component or "Unknown",
            affected_route=affected,
            destination_reachable=reachable,
            network=self.state(),
        )

    def recover(self) -> RecoveryResult:
        if not self.original_route or not self.source or not self.destination:
            raise ValueError("Find an initial route before attempting recovery")

        # Use the stored original cost from when the route was found
        original_cost = self.original_route_cost

        recovery_route, recovery_cost = self.route_on_graph(
            self.active_graph(), self.source, self.destination
        )
        if recovery_route is None or recovery_cost is None:
            return RecoveryResult(
                status="NO ALTERNATIVE PATH",
                original_route=self.original_route,
                recovery_route=[],
                original_cost=original_cost,
                recovery_cost=None,
                additional_cost=None,
                original_hops=max(0, len(self.original_route) - 1),
                recovery_hops=None,
                failed_component=self.failed_component,
            )
        return RecoveryResult(
            status="RECOVERED",
            original_route=self.original_route,
            recovery_route=recovery_route,
            original_cost=original_cost,
            recovery_cost=_round(recovery_cost),
            additional_cost=_round(recovery_cost - original_cost),
            original_hops=max(0, len(self.original_route) - 1),
            recovery_hops=max(0, len(recovery_route) - 1),
            failed_component=self.failed_component,
        )

    def reset(self) -> NetworkState:
        self.require_graph()
        self.failed_nodes.clear()
        self.failed_links.clear()
        self.obstacles.clear()
        self.failed_component = None
        self.failure_type = None
        return self.state()

    def add_obstacle(self, x: float, y: float, w: float, h: float, attenuation_db: float) -> dict:
        """Add an obstacle to the network"""
        self.obstacles.append({
            "x": x,
            "y": y,
            "w": w,
            "h": h,
            "attenuation_db": attenuation_db
        })
        return {"status": "obstacle added", "obstacle_count": len(self.obstacles)}

    def remove_obstacle(self, index: int) -> dict:
        """Remove an obstacle by index"""
        if 0 <= index < len(self.obstacles):
            self.obstacles.pop(index)
            return {"status": "obstacle removed", "obstacle_count": len(self.obstacles)}
        else:
            raise ValueError("Invalid obstacle index")

    def clear_obstacles(self) -> dict:
        """Remove all obstacles"""
        count = len(self.obstacles)
        self.obstacles.clear()
        return {"status": "all obstacles cleared", "removed_count": count}


def run_batch(
    simulations: int, node_count: int, seed: int, density: float, algorithm: str = "dijkstra", negative_weight_probability: float = 0.0
) -> SimulationResult:
    rng = random.Random(seed)
    original_costs: list[float] = []
    recovery_costs: list[float] = []
    overheads: list[float] = []
    original_hops: list[int] = []
    recovery_hops: list[int] = []
    affected = successful = failed = 0
    breakdown = {"link": 0, "node": 0}

    # Create a single engine instance to reuse for routing with the selected algorithm
    engine = NetworkEngine()
    engine.last_algorithm = algorithm

    for i in range(simulations):
        # Use a different seed for each simulation to ensure variety
        sim_seed = rng.randrange(0, 2**31)
        graph = _make_graph(node_count, sim_seed, density, negative_weight_probability)
        nodes = list(graph.nodes)
        source, destination = rng.sample(nodes, 2)

        # Use the engine with the selected algorithm
        engine.graph = graph
        engine.failed_nodes.clear()
        engine.failed_links.clear()
        engine.obstacles.clear()
        engine.source = source
        engine.destination = destination

        # Find original route using engine's route method (applies dynamic costs)
        route_result = engine.route(source, destination, algorithm=algorithm, remember=True)
        if not route_result.reachable:
            # Still count as a simulation but no failure generated
            continue
        original_costs.append(route_result.total_cost)
        original_hops.append(route_result.hop_count)
        path = route_result.route

        failure_type = rng.choice(["link", "node"])
        if failure_type == "link":
            edge = rng.choice(list(graph.edges))
            # Inject failure via engine to properly track state
            try:
                engine.fail_link(edge[0], edge[1])
            except ValueError:
                continue
            breakdown["link"] += 1
            affected_by_failure = _link_key(*edge) in {
                _link_key(path[index], path[index + 1]) for index in range(len(path) - 1)
            }
        else:
            failed_node = rng.choice(nodes)
            try:
                engine.fail_node(failed_node)
            except ValueError:
                continue
            breakdown["node"] += 1
            affected_by_failure = failed_node in path

        if not affected_by_failure:
            # Reset failures for next iteration
            engine.failed_nodes.clear()
            engine.failed_links.clear()
            continue
        affected += 1

        # Find recovery route using engine's route method on active graph with dynamic costs
        # Note: if source or destination failed, route() will raise ValueError
        try:
            recovery_result = engine.route(source, destination, algorithm=algorithm, remember=False)
            if not recovery_result.reachable:
                failed += 1
            else:
                successful += 1
                recovery_costs.append(recovery_result.total_cost)
                overheads.append(recovery_result.total_cost - route_result.total_cost)
                recovery_hops.append(recovery_result.hop_count)
        except ValueError:
            # Source or destination failed - recovery impossible
            failed += 1

        # Reset failures for next iteration
        engine.failed_nodes.clear()
        engine.failed_links.clear()

    def average(values: list[float | int]) -> float:
        return _round(sum(values) / len(values)) if values else 0.0

    return SimulationResult(
        total_simulations=simulations,
        failures_generated=breakdown["link"] + breakdown["node"],
        affected_routes=affected,
        successful_recoveries=successful,
        failed_recoveries=failed,
        recovery_success_rate=_round((successful / affected) * 100) if affected else 0.0,
        average_original_cost=average(original_costs),
        average_recovery_cost=average(recovery_costs),
        average_additional_cost=average(overheads),
        average_original_hops=average(original_hops),
        average_recovery_hops=average(recovery_hops),
        failure_breakdown=breakdown,
    )