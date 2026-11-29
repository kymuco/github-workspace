"""Unit tests for the stage-1 dependency graph core."""

import unittest

from dependency_engine import DependencyEngine


class DependencyEngineTests(unittest.TestCase):
    def setUp(self):
        self.engine = DependencyEngine()

    def register(self, *task_ids):
        for task_id in task_ids:
            self.engine.register_task(task_id)

    def test_empty_graph(self):
        self.assertEqual(self.engine.topological_sort(), [])
        self.assertEqual(self.engine.ready_tasks(), [])
        self.assertEqual(self.engine.ready_tasks([]), [])

    def test_single_task(self):
        self.register("solo")
        self.assertEqual(self.engine.topological_sort(), ["solo"])
        self.assertEqual(self.engine.ready_tasks(), ["solo"])
        self.assertEqual(self.engine.ready_tasks(["solo"]), [])

    def test_unique_ids_rejected_without_mutation(self):
        self.register("alpha")
        with self.assertRaises(ValueError):
            self.engine.register_task("alpha")
        self.assertEqual(self.engine.topological_sort(), ["alpha"])

    def test_nonstring_ids_rejected(self):
        for invalid in (None, 0, True, 3.14, (), []):
            with self.subTest(invalid=invalid):
                with self.assertRaises(TypeError):
                    self.engine.register_task(invalid)
        self.assertEqual(self.engine.topological_sort(), [])

    def test_blank_ids_rejected(self):
        for invalid in ("", " ", "\t\n"):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    self.engine.register_task(invalid)
        self.assertEqual(self.engine.topological_sort(), [])

    def test_ids_are_case_sensitive_and_preserved(self):
        self.register("A", "a", "with space")
        self.assertEqual(self.engine.topological_sort(), ["A", "a", "with space"])

    def test_chain_topological_sort_and_readiness(self):
        self.register("third", "first", "second")
        self.engine.add_dependency("second", "first")
        self.engine.add_dependency("third", "second")
        self.assertEqual(self.engine.topological_sort(), ["first", "second", "third"])
        self.assertEqual(self.engine.ready_tasks(), ["first"])
        self.assertEqual(self.engine.ready_tasks({"first"}), ["second"])
        self.assertEqual(self.engine.ready_tasks({"first", "second"}), ["third"])
        self.assertEqual(self.engine.ready_tasks({"first", "second", "third"}), [])

    def test_branching_topological_sort_registration_ties(self):
        self.register("finish", "right", "left", "start")
        self.engine.add_dependency("right", "start")
        self.engine.add_dependency("left", "start")
        self.engine.add_dependency("finish", "right")
        self.engine.add_dependency("finish", "left")
        self.assertEqual(self.engine.topological_sort(), ["start", "right", "left", "finish"])
        self.assertEqual(self.engine.ready_tasks(), ["start"])
        self.assertEqual(self.engine.ready_tasks(["start"]), ["right", "left"])
        self.assertEqual(self.engine.ready_tasks(["start", "right"]), ["left"])
        self.assertEqual(self.engine.ready_tasks(["start", "left", "right"]), ["finish"])

    def test_multiple_roots_and_independent_tasks(self):
        self.register("root-b", "dependent", "root-a", "isolated")
        self.engine.add_dependency("dependent", "root-a")
        self.assertEqual(self.engine.topological_sort(),
                         ["root-b", "root-a", "dependent", "isolated"])
        self.assertEqual(self.engine.ready_tasks(), ["root-b", "root-a", "isolated"])

    def test_unknown_dependent_rejected(self):
        self.register("known")
        with self.assertRaises(KeyError):
            self.engine.add_dependency("missing", "known")
        self.assertEqual(self.engine.topological_sort(), ["known"])

    def test_unknown_prerequisite_rejected(self):
        self.register("known")
        with self.assertRaises(KeyError):
            self.engine.add_dependency("known", "missing")
        self.assertEqual(self.engine.ready_tasks(), ["known"])

    def test_invalid_dependency_id_types_rejected(self):
        self.register("known")
        with self.assertRaises(TypeError):
            self.engine.add_dependency("known", 5)
        with self.assertRaises(ValueError):
            self.engine.add_dependency("known", "")
        with self.assertRaises(TypeError):
            self.engine.add_dependency(None, "known")
        self.assertEqual(self.engine.ready_tasks(), ["known"])

    def test_self_dependency_rejected_without_mutation(self):
        self.register("x")
        with self.assertRaises(ValueError):
            self.engine.add_dependency("x", "x")
        self.assertEqual(self.engine.topological_sort(), ["x"])
        self.assertEqual(self.engine.ready_tasks(), ["x"])

    def test_duplicate_dependency_rejected_without_mutation(self):
        self.register("a", "b")
        self.engine.add_dependency("b", "a")
        with self.assertRaises(ValueError):
            self.engine.add_dependency("b", "a")
        self.assertEqual(self.engine.topological_sort(), ["a", "b"])
        self.assertEqual(self.engine.ready_tasks(["a"]), ["b"])

    def test_two_node_cycle_rejected_without_mutation(self):
        self.register("a", "b")
        self.engine.add_dependency("a", "b")
        with self.assertRaises(ValueError):
            self.engine.add_dependency("b", "a")
        self.assertEqual(self.engine.topological_sort(), ["b", "a"])
        self.assertEqual(self.engine.ready_tasks(), ["b"])

    def test_long_cycle_rejected_without_mutation(self):
        self.register("a", "b", "c", "d")
        self.engine.add_dependency("b", "a")
        self.engine.add_dependency("c", "b")
        self.engine.add_dependency("d", "c")
        before = self.engine.topological_sort()
        with self.assertRaises(ValueError):
            self.engine.add_dependency("a", "d")
        self.assertEqual(self.engine.topological_sort(), before)
        self.assertEqual(self.engine.ready_tasks(["a", "b", "c"]), ["d"])

    def test_cycle_rejection_does_not_prevent_later_valid_edge(self):
        self.register("a", "b", "c")
        self.engine.add_dependency("b", "a")
        with self.assertRaises(ValueError):
            self.engine.add_dependency("a", "b")
        self.engine.add_dependency("c", "b")
        self.assertEqual(self.engine.topological_sort(), ["a", "b", "c"])

    def test_diamond_shared_dependency(self):
        self.register("a", "b", "c", "d")
        self.engine.add_dependency("b", "a")
        self.engine.add_dependency("c", "a")
        self.engine.add_dependency("d", "b")
        self.engine.add_dependency("d", "c")
        self.assertEqual(self.engine.topological_sort(), ["a", "b", "c", "d"])
        self.assertEqual(self.engine.ready_tasks(["a", "b"]), ["c"])
        self.assertEqual(self.engine.ready_tasks(["a", "b", "c"]), ["d"])

    def test_incomplete_prerequisites_not_ready(self):
        self.register("a", "b", "c")
        self.engine.add_dependency("c", "a")
        self.engine.add_dependency("c", "b")
        self.assertEqual(self.engine.ready_tasks(["a"]), ["b"])
        self.assertEqual(self.engine.ready_tasks(["b"]), ["a"])
        self.assertEqual(self.engine.ready_tasks(["a", "b"]), ["c"])

    def test_unknown_completed_task_rejected(self):
        self.register("a")
        with self.assertRaises(KeyError):
            self.engine.ready_tasks(["unknown"])
        self.assertEqual(self.engine.ready_tasks(), ["a"])

    def test_invalid_completed_argument_rejected(self):
        self.register("a")
        for invalid in ("a", b"a", 42):
            with self.subTest(invalid=invalid):
                with self.assertRaises(TypeError):
                    self.engine.ready_tasks(invalid)
        with self.assertRaises(TypeError):
            self.engine.ready_tasks([None])
        with self.assertRaises(ValueError):
            self.engine.ready_tasks([""])

    def test_duplicate_completed_ids_are_harmless(self):
        self.register("a", "b")
        self.engine.add_dependency("b", "a")
        self.assertEqual(self.engine.ready_tasks(["a", "a"]), ["b"])

    def test_generator_completed_ids(self):
        self.register("a", "b")
        self.engine.add_dependency("b", "a")
        self.assertEqual(self.engine.ready_tasks(x for x in ["a"]), ["b"])

    def test_ready_and_sort_do_not_mutate_graph(self):
        self.register("a", "b", "c")
        self.engine.add_dependency("c", "a")
        for _ in range(5):
            self.assertEqual(self.engine.topological_sort(), ["a", "b", "c"])
            self.assertEqual(self.engine.ready_tasks(), ["a", "b"])
        self.engine.add_dependency("b", "a")
        self.assertEqual(self.engine.ready_tasks(), ["a"])

    def test_large_chain_no_recursive_cycle_detection(self):
        ids = [f"t{i}" for i in range(120)]
        self.register(*ids)
        for index in range(1, len(ids)):
            self.engine.add_dependency(ids[index], ids[index - 1])
        self.assertEqual(self.engine.topological_sort(), ids)
        with self.assertRaises(ValueError):
            self.engine.add_dependency(ids[0], ids[-1])
        self.assertEqual(self.engine.topological_sort(), ids)

    def test_states_reserved_for_future_lifecycle(self):
        self.assertEqual(DependencyEngine.STATES,
                         {"pending", "running", "completed", "failed"})
        self.register("task")
        self.assertEqual(self.engine.ready_tasks(), ["task"])


if __name__ == "__main__":
    unittest.main()
