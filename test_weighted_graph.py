"""Tests for the public WeightedGraph API."""

import math
import unittest

from weighted_graph import WeightedGraph


class WeightedGraphTests(unittest.TestCase):
    def test_undirected_edges_are_symmetric(self):
        graph = WeightedGraph()
        graph.add_edge("a", "b", 2.5)
        self.assertFalse(graph.directed)
        self.assertAlmostEqual(graph.neighbors("a")["b"], 2.5)
        self.assertAlmostEqual(graph.neighbors("b")["a"], 2.5)

    def test_directed_edges_are_one_way(self):
        graph = WeightedGraph(directed=True)
        graph.add_edge("a", "b", 3)
        self.assertTrue(graph.directed)
        self.assertEqual(graph.neighbors("b"), {})
        self.assertAlmostEqual(graph.neighbors("a")["b"], 3)

    def test_add_vertex_and_isolated_vertices(self):
        graph = WeightedGraph()
        graph.add_vertex("isolated")
        graph.add_vertex("isolated")
        self.assertEqual(graph.neighbors("isolated"), {})
        self.assertEqual(graph.bfs("isolated"), ["isolated"])
        self.assertEqual(graph.dfs("isolated"), ["isolated"])

    def test_edge_auto_adds_vertices(self):
        graph = WeightedGraph()
        graph.add_edge(1, 2, 1)
        self.assertEqual(graph.bfs(1), [1, 2])

    def test_bfs_insertion_order(self):
        graph = WeightedGraph()
        for source, target in (("a", "b"), ("a", "c"), ("b", "d"),
                               ("c", "e"), ("b", "e")):
            graph.add_edge(source, target, 1)
        self.assertEqual(graph.bfs("a"), ["a", "b", "c", "d", "e"])
        self.assertEqual(graph.bfs("a"), graph.bfs("a"))

    def test_dfs_insertion_order(self):
        graph = WeightedGraph(directed=True)
        for source, target in (("a", "b"), ("a", "c"), ("b", "d"),
                               ("b", "e"), ("c", "f")):
            graph.add_edge(source, target, 1)
        self.assertEqual(graph.dfs("a"), ["a", "b", "d", "e", "c", "f"])

    def test_bfs_and_dfs_are_different(self):
        graph = WeightedGraph(directed=True)
        for source, target in ((1, 2), (1, 3), (2, 4), (3, 5)):
            graph.add_edge(source, target, 1)
        self.assertEqual(graph.bfs(1), [1, 2, 3, 4, 5])
        self.assertEqual(graph.dfs(1), [1, 2, 4, 3, 5])

    def test_cycles_are_visited_once(self):
        graph = WeightedGraph(directed=True)
        for source, target in (("a", "b"), ("b", "c"), ("c", "a"),
                               ("c", "c")):
            graph.add_edge(source, target, 1)
        self.assertEqual(graph.bfs("a"), ["a", "b", "c"])
        self.assertEqual(graph.dfs("a"), ["a", "b", "c"])

    def test_undirected_cycle(self):
        graph = WeightedGraph()
        for source, target in ((1, 2), (2, 3), (3, 1)):
            graph.add_edge(source, target, 1)
        self.assertEqual(graph.bfs(1), [1, 2, 3])
        self.assertEqual(graph.dfs(1), [1, 2, 3])

    def test_disconnected_components(self):
        graph = WeightedGraph()
        graph.add_edge("a", "b", 1)
        graph.add_edge("c", "d", 1)
        graph.add_vertex("e")
        self.assertEqual(graph.bfs("a"), ["a", "b"])
        self.assertEqual(graph.dfs("c"), ["c", "d"])
        self.assertEqual(graph.bfs("e"), ["e"])

    def test_directed_reachability(self):
        graph = WeightedGraph(directed=True)
        graph.add_edge("a", "b", 1)
        graph.add_edge("b", "c", 1)
        self.assertEqual(graph.bfs("c"), ["c"])
        self.assertEqual(graph.dfs("b"), ["b", "c"])

    def test_negative_and_fractional_weights(self):
        graph = WeightedGraph()
        graph.add_edge("a", "b", -1.75)
        graph.add_edge("a", "c", 0.0)
        self.assertAlmostEqual(graph.neighbors("a")["b"], -1.75)
        self.assertAlmostEqual(graph.neighbors("b")["a"], -1.75)
        self.assertAlmostEqual(graph.neighbors("a")["c"], 0)

    def test_edge_weight_update_keeps_order(self):
        graph = WeightedGraph()
        graph.add_edge("a", "b", 1)
        graph.add_edge("a", "c", 2)
        graph.add_edge("a", "b", -3.5)
        self.assertEqual(list(graph.neighbors("a")), ["b", "c"])
        self.assertAlmostEqual(graph.neighbors("a")["b"], -3.5)
        self.assertAlmostEqual(graph.neighbors("b")["a"], -3.5)

    def test_self_loop(self):
        graph = WeightedGraph()
        graph.add_edge("a", "a", -2)
        self.assertEqual(graph.bfs("a"), ["a"])
        self.assertEqual(graph.dfs("a"), ["a"])
        self.assertAlmostEqual(graph.neighbors("a")["a"], -2)

    def test_neighbors_copy_does_not_modify_graph(self):
        graph = WeightedGraph()
        graph.add_edge("a", "b", 1)
        neighbors = graph.neighbors("a")
        neighbors["b"] = 99
        neighbors["c"] = 5
        self.assertEqual(graph.neighbors("a"), {"b": 1.0})

    def test_unknown_start_raises_value_error(self):
        graph = WeightedGraph()
        graph.add_vertex("known")
        for method in (graph.bfs, graph.dfs, graph.neighbors):
            with self.subTest(method=method), self.assertRaises(ValueError):
                method("unknown")

    def test_unhashable_vertices_are_rejected(self):
        graph = WeightedGraph()
        for vertex in ([], {}, set()):
            with self.subTest(vertex=type(vertex).__name__):
                with self.assertRaises(TypeError):
                    graph.add_vertex(vertex)
                with self.assertRaises(TypeError):
                    graph.add_edge(vertex, "a", 1)
                with self.assertRaises(TypeError):
                    graph.add_edge("a", vertex, 1)
                with self.assertRaises(TypeError):
                    graph.bfs(vertex)
                with self.assertRaises(TypeError):
                    graph.dfs(vertex)
                with self.assertRaises(TypeError):
                    graph.neighbors(vertex)

    def test_invalid_weight_types(self):
        graph = WeightedGraph()
        for weight in (None, "3", True, 2 + 1j, [1]):
            with self.subTest(weight=weight), self.assertRaises(TypeError):
                graph.add_edge("a", "b", weight)
        self.assertRaises(ValueError, graph.bfs, "a")

    def test_nonfinite_weights(self):
        graph = WeightedGraph()
        for weight in (math.nan, math.inf, -math.inf, 10 ** 10000):
            with self.subTest(kind=type(weight).__name__), self.assertRaises(ValueError):
                graph.add_edge("a", "b", weight)
        self.assertRaises(ValueError, graph.bfs, "a")

    def test_invalid_directed_flag(self):
        for directed in (0, 1, None, "yes"):
            with self.subTest(directed=directed), self.assertRaises(TypeError):
                WeightedGraph(directed=directed)

    def test_tuple_and_integer_vertices(self):
        graph = WeightedGraph(directed=True)
        graph.add_edge((1, 2), -3, -0.5)
        self.assertEqual(graph.bfs((1, 2)), [(1, 2), -3])
        self.assertAlmostEqual(graph.neighbors((1, 2))[-3], -0.5)


class ShortestPathTests(unittest.TestCase):
    def test_dijkstra_directed_multiple_routes(self):
        graph = WeightedGraph(directed=True)
        for a, b, w in (("A", "B", 10), ("A", "C", 1), ("C", "B", 2),
                        ("B", "D", 1), ("C", "D", 9)):
            graph.add_edge(a, b, w)
        graph.add_vertex("unreachable")
        distances = graph.dijkstra("A")
        for vertex, expected in (("A", 0), ("B", 3), ("C", 1), ("D", 4)):
            self.assertAlmostEqual(distances[vertex], expected)
        self.assertEqual(distances["unreachable"], math.inf)

    def test_dijkstra_undirected_and_reverse_paths(self):
        graph = WeightedGraph()
        graph.add_edge("A", "B", 5)
        graph.add_edge("B", "C", 1.25)
        graph.add_edge("A", "C", 10)
        self.assertAlmostEqual(graph.dijkstra("A")["C"], 6.25)
        self.assertAlmostEqual(graph.dijkstra("C")["A"], 6.25)

    def test_dijkstra_zero_weight_and_update(self):
        graph = WeightedGraph(directed=True)
        graph.add_edge("a", "b", 5)
        graph.add_edge("a", "b", 0)
        graph.add_edge("b", "c", 0)
        self.assertAlmostEqual(graph.dijkstra("a")["c"], 0)

    def test_dijkstra_rejects_negative_edge_even_if_unreachable(self):
        for directed in (True, False):
            with self.subTest(directed=directed):
                graph = WeightedGraph(directed=directed)
                graph.add_vertex("start")
                graph.add_edge("elsewhere", "negative", -0.25)
                with self.assertRaisesRegex(ValueError, "nonnegative"):
                    graph.dijkstra("start")

    def test_dijkstra_rejects_negative_self_loop(self):
        graph = WeightedGraph(directed=True)
        graph.add_edge("a", "a", -1)
        with self.assertRaises(ValueError):
            graph.dijkstra("a")

    def test_dijkstra_handles_incomparable_vertices_with_equal_priority(self):
        graph = WeightedGraph(directed=True)
        graph.add_edge("start", (1, 2), 1)
        graph.add_edge("start", 99, 1)
        graph.add_edge((1, 2), "end", 2)
        graph.add_edge(99, "end", 1)
        self.assertAlmostEqual(graph.dijkstra("start")["end"], 2)

    def test_bellman_ford_directed_negative_edges_without_cycle(self):
        graph = WeightedGraph(directed=True)
        for a, b, w in (("A", "B", 4), ("A", "C", 5), ("B", "C", -2),
                        ("C", "D", 3), ("B", "D", 8)):
            graph.add_edge(a, b, w)
        graph.add_vertex("unreachable")
        distances = graph.bellman_ford("A")
        for vertex, expected in (("A", 0), ("B", 4), ("C", 2), ("D", 5)):
            self.assertAlmostEqual(distances[vertex], expected)
        self.assertEqual(distances["unreachable"], math.inf)

    def test_bellman_ford_zero_weight_and_fractional_paths(self):
        graph = WeightedGraph(directed=True)
        graph.add_edge("a", "b", 0)
        graph.add_edge("b", "c", -0.75)
        graph.add_edge("a", "c", 3)
        self.assertAlmostEqual(graph.bellman_ford("a")["c"], -0.75)

    def test_bellman_ford_reachable_negative_cycle(self):
        graph = WeightedGraph(directed=True)
        graph.add_edge("start", "a", 1)
        graph.add_edge("a", "b", -3)
        graph.add_edge("b", "a", 1)
        with self.assertRaisesRegex(ValueError, "negative-weight cycle"):
            graph.bellman_ford("start")

    def test_bellman_ford_reachable_negative_self_loop(self):
        graph = WeightedGraph(directed=True)
        graph.add_edge("a", "a", -0.5)
        with self.assertRaisesRegex(ValueError, "negative-weight cycle"):
            graph.bellman_ford("a")

    def test_bellman_ford_unreachable_negative_cycle(self):
        graph = WeightedGraph(directed=True)
        graph.add_edge("start", "reachable", 2)
        graph.add_edge("x", "y", -3)
        graph.add_edge("y", "x", 1)
        distances = graph.bellman_ford("start")
        self.assertAlmostEqual(distances["reachable"], 2)
        self.assertEqual(distances["x"], math.inf)
        self.assertEqual(distances["y"], math.inf)

    def test_bellman_ford_undirected_nonnegative_edges(self):
        graph = WeightedGraph()
        graph.add_edge("a", "b", 2)
        graph.add_edge("b", "c", 1)
        graph.add_edge("a", "c", 5)
        self.assertAlmostEqual(graph.bellman_ford("a")["c"], 3)
        self.assertAlmostEqual(graph.bellman_ford("c")["a"], 3)

    def test_bellman_ford_undirected_negative_edge_is_cycle(self):
        graph = WeightedGraph()
        graph.add_edge("a", "b", -1)
        with self.assertRaisesRegex(ValueError, "negative-weight cycle"):
            graph.bellman_ford("a")

    def test_bellman_ford_unreachable_undirected_negative_edge(self):
        graph = WeightedGraph()
        graph.add_vertex("isolated")
        graph.add_edge("x", "y", -1)
        distances = graph.bellman_ford("isolated")
        self.assertAlmostEqual(distances["isolated"], 0)
        self.assertEqual(distances["x"], math.inf)
        self.assertEqual(distances["y"], math.inf)

    def test_bellman_ford_positive_cycle(self):
        graph = WeightedGraph(directed=True)
        graph.add_edge("a", "b", 2)
        graph.add_edge("b", "c", -1)
        graph.add_edge("c", "a", 1)
        self.assertAlmostEqual(graph.bellman_ford("a")["c"], 1)

    def test_unknown_and_unhashable_starts(self):
        graph = WeightedGraph()
        graph.add_vertex("known")
        for method in (graph.dijkstra, graph.bellman_ford):
            with self.subTest(method=method):
                with self.assertRaisesRegex(ValueError, "unknown vertex"):
                    method("missing")
                with self.assertRaises(TypeError):
                    method([])

    def test_empty_graph_unknown_start(self):
        graph = WeightedGraph()
        for method in (graph.dijkstra, graph.bellman_ford):
            with self.assertRaises(ValueError):
                method("a")

    def test_isolated_start_and_all_vertices(self):
        graph = WeightedGraph()
        graph.add_vertex("a")
        graph.add_vertex("b")
        for method in (graph.dijkstra, graph.bellman_ford):
            with self.subTest(method=method):
                self.assertEqual(method("a"), {"a": 0.0, "b": math.inf})

    def test_shortest_paths_do_not_change_traversals_or_neighbors(self):
        graph = WeightedGraph(directed=True)
        graph.add_edge("a", "b", 1)
        graph.add_edge("a", "c", 1)
        graph.add_edge("b", "d", 2)
        before_bfs, before_dfs = graph.bfs("a"), graph.dfs("a")
        before_neighbors = {vertex: graph.neighbors(vertex)
                            for vertex in ("a", "b", "c", "d")}
        self.assertAlmostEqual(graph.dijkstra("a")["d"], 3)
        self.assertAlmostEqual(graph.bellman_ford("a")["d"], 3)
        self.assertEqual(graph.bfs("a"), before_bfs)
        self.assertEqual(graph.dfs("a"), before_dfs)
        self.assertEqual({vertex: graph.neighbors(vertex)
                          for vertex in before_neighbors}, before_neighbors)


if __name__ == "__main__":
    unittest.main()
