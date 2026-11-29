# GitHub Workspace

## Weighted graphs

`weighted_graph.py` provides a standard-library-only `WeightedGraph(directed=False)` class for directed and undirected weighted graphs. Vertices may be any **hashable** objects, such as strings, integers or tuples. Edge weights must be **finite real numbers**; negative and zero weights are allowed.

### API

- `WeightedGraph(directed=False)` creates an undirected graph by default. Set `directed=True` for one-way edges.
- `add_vertex(vertex)` registers a vertex, including an isolated one. Adding the same vertex again is harmless.
- `add_edge(source, target, weight)` adds both endpoints automatically if absent. Re-adding an edge updates its weight without changing neighbor insertion order. In undirected graphs the reverse edge is updated as well.
- `neighbors(vertex)` returns a **copy** of the insertion-ordered mapping `{neighbor: weight}`. Mutating the returned mapping does not change the graph.
- `bfs(start)` returns a list of vertices in breadth-first order, using `collections.deque`.
- `dfs(start)` returns a list of vertices in depth-first order, without revisiting vertices.

BFS and DFS visit only vertices reachable from the supplied start. Their order follows the order in which neighbors were first added. An unknown start vertex raises `ValueError`. Unhashable vertices and unsupported weight types raise `TypeError`; non-finite weights raise `ValueError`.

### Example

```python
from weighted_graph import WeightedGraph

graph = WeightedGraph(directed=False)
graph.add_edge("A", "B", 1.5)
graph.add_edge("A", "C", -2)
graph.add_edge("B", "D", 3)
graph.add_vertex("isolated")

print(graph.neighbors("A"))  # {'B': 1.5, 'C': -2.0}
print(graph.bfs("A"))        # ['A', 'B', 'C', 'D']
print(graph.dfs("A"))        # ['A', 'B', 'D', 'C']
```

### Tests

Run from the repository root:

```sh
python -m unittest discover -v
```

`test_weighted_graph.py` covers both graph types, traversal order, cycles, isolated and disconnected vertices, negative weights, and invalid inputs.

**Scope:** This initial stage does not implement Dijkstra, Bellman–Ford, or negative-cycle detection. Those algorithms are reserved for the next task.
