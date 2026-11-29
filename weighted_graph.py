"""Deterministic weighted graphs using only the Python standard library."""

from collections import deque
import math
from numbers import Real


def _require_hashable(vertex):
    """Reject vertices that cannot be used as dictionary keys."""
    try:
        hash(vertex)
    except TypeError as exc:
        raise TypeError("vertex must be hashable") from exc


def _finite_weight(weight):
    """Validate and convert a finite real-valued edge weight."""
    if isinstance(weight, bool) or not isinstance(weight, Real):
        raise TypeError("edge weight must be a finite real number")
    try:
        result = float(weight)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError("edge weight must be a finite real number") from exc
    if not math.isfinite(result):
        raise ValueError("edge weight must be finite")
    return result


class WeightedGraph:
    """A directed or undirected graph with insertion-ordered neighbors.

    Adding an edge automatically registers its endpoints. Re-adding an edge
    replaces its weight without changing the order of existing neighbors.
    """

    def __init__(self, directed=False):
        if not isinstance(directed, bool):
            raise TypeError("directed must be a bool")
        self.directed = directed
        self._adjacency = {}

    def add_vertex(self, vertex):
        """Register a hashable vertex; repeated additions are harmless."""
        _require_hashable(vertex)
        self._adjacency.setdefault(vertex, {})

    def add_edge(self, source, target, weight):
        """Add or update a weighted edge, registering both endpoints."""
        _require_hashable(source)
        _require_hashable(target)
        value = _finite_weight(weight)
        self.add_vertex(source)
        self.add_vertex(target)
        self._adjacency[source][target] = value
        if not self.directed:
            self._adjacency[target][source] = value

    def _require_known(self, vertex):
        _require_hashable(vertex)
        if vertex not in self._adjacency:
            raise ValueError("unknown vertex")

    def neighbors(self, vertex):
        """Return a separate insertion-ordered mapping of neighbor to weight."""
        self._require_known(vertex)
        return dict(self._adjacency[vertex])

    def bfs(self, start):
        """Return breadth-first visit order within start's reachable component."""
        self._require_known(start)
        visited = {start}
        queue = deque([start])
        order = []
        while queue:
            current = queue.popleft()
            order.append(current)
            for neighbor in self._adjacency[current]:
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)
        return order

    def dfs(self, start):
        """Return depth-first visit order, respecting neighbor insertion order."""
        self._require_known(start)
        visited = set()
        stack = [start]
        order = []
        while stack:
            current = stack.pop()
            if current in visited:
                continue
            visited.add(current)
            order.append(current)
            stack.extend(reversed(self._adjacency[current]))
        return order
