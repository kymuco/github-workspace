import unittest
from . import Graph, Task, Status, execute


class GraphTests(unittest.TestCase):
    def test_invalid_task_entry(self):
        with self.assertRaises(ValueError):
            Graph([None])

    def test_unexpected_handler(self):
        calls = []
        with self.assertRaises(ValueError):
            execute(Graph([Task("a")]), {"a": calls.append, "typo": calls.append})
        self.assertEqual(calls, [])

    def test_order(self):
        tasks = [Task("z", ("a", "b")), Task("b"), Task("a")]
        self.assertEqual(Graph(tasks).order, ("a", "b", "z"))
        self.assertEqual(Graph(reversed(tasks)).order, ("a", "b", "z"))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            Graph([Task("a"), Task("a")])

    def test_unknown(self):
        with self.assertRaises(ValueError):
            Graph([Task("a", ("missing",))])

    def test_cycle(self):
        with self.assertRaises(ValueError):
            Graph([Task("a", ("b",)), Task("b", ("a",))])

    def test_self_cycle(self):
        with self.assertRaises(ValueError):
            Graph([Task("a", ("a",))])

    def test_invalid_retries(self):
        for retries in (-1, True, 1.5):
            with self.subTest(retries=retries), self.assertRaises(ValueError):
                Task("a", retries=retries)

    def test_duplicate_dependency(self):
        with self.assertRaises(ValueError):
            Task("a", ("b", "b"))


class RunnerTests(unittest.TestCase):
    def test_pipeline(self):
        graph = Graph([Task("a"), Task("b", ("a",)), Task("c", ("a", "b"))])
        report = execute(graph, {
            "a": lambda _: 2,
            "b": lambda inputs: inputs["a"] * 3,
            "c": lambda inputs: sum(inputs.values()),
        })
        self.assertTrue(report.ok)
        self.assertEqual(report.results["c"].value, 8)
        self.assertEqual(len(report.events), 6)

    def test_retry(self):
        calls = []
        def flaky(_):
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("temporary")
            return 42
        report = execute(Graph([Task("a", retries=1)]), {"a": flaky})
        self.assertTrue(report.ok)
        self.assertEqual(report.results["a"].attempts, 2)
        self.assertEqual([e.kind for e in report.events],
                         ["started", "failed", "started", "succeeded"])

    def test_failure_propagation(self):
        def fail(_):
            raise RuntimeError("broken")
        graph = Graph([Task("a", retries=2), Task("b", ("a",)),
                       Task("c", ("b",)), Task("independent")])
        def forbidden(_):
            self.fail("Blocked handler must not execute")
        report = execute(graph, {"a": fail, "b": forbidden, "c": forbidden,
                                 "independent": lambda _: 7})
        self.assertFalse(report.ok)
        self.assertEqual(report.results["a"].attempts, 3)
        self.assertEqual(report.results["a"].status, Status.FAILED)
        self.assertEqual(report.results["b"].blocked_by, ("a",))
        self.assertEqual(report.results["c"].blocked_by, ("b",))
        self.assertEqual(report.results["independent"].value, 7)
        self.assertEqual(report.results["b"].attempts, 0)

    def test_preflight(self):
        calls = []
        with self.assertRaises(ValueError):
            execute(Graph([Task("a"), Task("b")]), {"a": calls.append})
        self.assertEqual(calls, [])

    def test_empty(self):
        self.assertTrue(execute(Graph([]), {}).ok)

    def test_readonly_inputs(self):
        def mutate(inputs):
            inputs["a"] = 3
        report = execute(Graph([Task("a"), Task("b", ("a",))]),
                         {"a": lambda _: 1, "b": mutate})
        self.assertEqual(report.results["b"].status, Status.FAILED)

    def test_readonly_report(self):
        report = execute(Graph([Task("a")]), {"a": lambda _: 1})
        with self.assertRaises(TypeError):
            report.results["a"] = None


if __name__ == "__main__":
    unittest.main()
