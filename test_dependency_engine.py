"""Regression tests for the dependency graph and task lifecycle."""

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


class DependencyStateTests(unittest.TestCase):
    def setUp(self):
        self.engine = DependencyEngine()

    def register(self, *ids):
        for task_id in ids:
            self.engine.register_task(task_id)

    def snapshot(self):
        return (
            {task_id: set(deps) for task_id, deps in self.engine._dependencies.items()},
            dict(self.engine._states),
            self.engine.topological_sort(),
            self.engine.ready_tasks(),
            self.engine.blocked_tasks(),
        )

    def test_initial_pending_state(self):
        self.register("alpha", "beta")
        self.assertEqual(self.engine.get_state("alpha"), "pending")
        self.assertEqual(self.engine.get_state("beta"), "pending")
        self.assertEqual(self.engine.blocked_tasks(), [])

    def test_get_state_rejects_invalid_and_unknown_ids(self):
        self.register("a")
        with self.assertRaises(KeyError):
            self.engine.get_state("missing")
        with self.assertRaises(TypeError):
            self.engine.get_state(3)
        with self.assertRaises(ValueError):
            self.engine.get_state(" ")
        self.assertEqual(self.engine.get_state("a"), "pending")

    def test_pending_running_completed(self):
        self.register("task")
        self.engine.set_state("task", "running")
        self.assertEqual(self.engine.get_state("task"), "running")
        self.assertEqual(self.engine.ready_tasks(), [])
        self.engine.set_state("task", "completed")
        self.assertEqual(self.engine.get_state("task"), "completed")
        self.assertEqual(self.engine.ready_tasks(), [])
        self.assertEqual(self.engine.blocked_tasks(), [])

    def test_pending_running_failed(self):
        self.register("task")
        self.engine.set_state("task", "running")
        self.engine.set_state("task", "failed")
        self.assertEqual(self.engine.get_state("task"), "failed")
        self.assertEqual(self.engine.ready_tasks(), [])
        self.assertEqual(self.engine.blocked_tasks(), [])

    def test_cannot_start_until_all_dependencies_completed(self):
        self.register("root", "other", "child")
        self.engine.add_dependency("child", "root")
        self.engine.add_dependency("child", "other")
        before = self.snapshot()
        with self.assertRaises(ValueError):
            self.engine.set_state("child", "running")
        self.assertEqual(self.snapshot(), before)
        self.engine.set_state("root", "running")
        with self.assertRaises(ValueError):
            self.engine.set_state("child", "running")
        self.engine.set_state("root", "completed")
        self.engine.set_state("other", "running")
        with self.assertRaises(ValueError):
            self.engine.set_state("child", "running")
        self.engine.set_state("other", "completed")
        self.assertEqual(self.engine.ready_tasks(), ["child"])
        self.engine.set_state("child", "running")
        self.assertEqual(self.engine.get_state("child"), "running")

    def test_chain_unlocks_after_each_completion(self):
        self.register("last", "middle", "first")
        self.engine.add_dependency("middle", "first")
        self.engine.add_dependency("last", "middle")
        self.assertEqual(self.engine.ready_tasks(), ["first"])
        self.engine.set_state("first", "running")
        self.assertEqual(self.engine.ready_tasks(), [])
        self.engine.set_state("first", "completed")
        self.assertEqual(self.engine.ready_tasks(), ["middle"])
        self.engine.set_state("middle", "running")
        self.engine.set_state("middle", "completed")
        self.assertEqual(self.engine.ready_tasks(), ["last"])

    def test_no_pending_to_completed_or_failed(self):
        self.register("task")
        before = self.snapshot()
        for state in ("completed", "failed"):
            with self.subTest(state=state):
                with self.assertRaises(ValueError):
                    self.engine.set_state("task", state)
                self.assertEqual(self.snapshot(), before)

    def test_running_cannot_revert_or_restart(self):
        self.register("task")
        self.engine.set_state("task", "running")
        before = self.snapshot()
        for state in ("pending", "running"):
            with self.subTest(state=state):
                with self.assertRaises(ValueError):
                    self.engine.set_state("task", state)
                self.assertEqual(self.snapshot(), before)

    def test_terminal_states_are_immutable(self):
        self.register("done", "failed")
        self.engine.set_state("done", "running")
        self.engine.set_state("done", "completed")
        self.engine.set_state("failed", "running")
        self.engine.set_state("failed", "failed")
        before = self.snapshot()
        for task_id in ("done", "failed"):
            for state in sorted(self.engine.STATES):
                with self.subTest(task_id=task_id, state=state):
                    with self.assertRaises(ValueError):
                        self.engine.set_state(task_id, state)
                    self.assertEqual(self.snapshot(), before)

    def test_repeated_start_and_completion_rejected(self):
        self.register("task")
        self.engine.set_state("task", "running")
        with self.assertRaises(ValueError):
            self.engine.set_state("task", "running")
        self.engine.set_state("task", "completed")
        with self.assertRaises(ValueError):
            self.engine.set_state("task", "completed")
        self.assertEqual(self.engine.get_state("task"), "completed")

    def test_invalid_state_values_leave_graph_untouched(self):
        self.register("a", "b")
        self.engine.add_dependency("b", "a")
        before = self.snapshot()
        for state, error in (("unknown", ValueError), ("", ValueError),
                             (None, TypeError), (0, TypeError), ([], TypeError)):
            with self.subTest(state=state):
                with self.assertRaises(error):
                    self.engine.set_state("a", state)
                self.assertEqual(self.snapshot(), before)

    def test_unknown_task_transition_is_atomic(self):
        self.register("a")
        before = self.snapshot()
        with self.assertRaises(KeyError):
            self.engine.set_state("missing", "running")
        with self.assertRaises(TypeError):
            self.engine.set_state(None, "running")
        self.assertEqual(self.snapshot(), before)

    def test_direct_failure_blocks_dependent_without_new_state(self):
        self.register("root", "child")
        self.engine.add_dependency("child", "root")
        self.engine.set_state("root", "running")
        self.engine.set_state("root", "failed")
        self.assertEqual(self.engine.blocked_tasks(), ["child"])
        self.assertEqual(self.engine.get_state("child"), "pending")
        self.assertEqual(self.engine.ready_tasks(), [])
        with self.assertRaises(ValueError):
            self.engine.set_state("child", "running")
        self.assertEqual(self.engine.get_state("child"), "pending")

    def test_transitive_failure_blocks_entire_chain(self):
        self.register("last", "middle", "root")
        self.engine.add_dependency("middle", "root")
        self.engine.add_dependency("last", "middle")
        self.engine.set_state("root", "running")
        self.engine.set_state("root", "failed")
        self.assertEqual(self.engine.blocked_tasks(), ["last", "middle"])
        self.assertEqual(self.engine.ready_tasks(), [])
        self.assertEqual(self.engine.topological_sort(), ["root", "middle", "last"])

    def test_failure_blocks_diamond_transitively(self):
        self.register("finish", "right", "left", "root")
        for task_id, prerequisite in (("right", "root"), ("left", "root"),
                                      ("finish", "right"), ("finish", "left")):
            self.engine.add_dependency(task_id, prerequisite)
        self.engine.set_state("root", "running")
        self.engine.set_state("root", "failed")
        self.assertEqual(self.engine.blocked_tasks(), ["finish", "right", "left"])
        self.assertEqual(self.engine.ready_tasks(), [])

    def test_independent_branch_remains_runnable_after_failure(self):
        self.register("failed-root", "blocked", "other-root", "other-child")
        self.engine.add_dependency("blocked", "failed-root")
        self.engine.add_dependency("other-child", "other-root")
        self.engine.set_state("failed-root", "running")
        self.engine.set_state("failed-root", "failed")
        self.assertEqual(self.engine.blocked_tasks(), ["blocked"])
        self.assertEqual(self.engine.ready_tasks(), ["other-root"])
        self.engine.set_state("other-root", "running")
        self.engine.set_state("other-root", "completed")
        self.assertEqual(self.engine.ready_tasks(), ["other-child"])
        self.engine.set_state("other-child", "running")
        self.engine.set_state("other-child", "completed")
        self.assertEqual(self.engine.blocked_tasks(), ["blocked"])

    def test_ready_completed_override_cannot_hide_failed_ancestor(self):
        self.register("root", "middle", "last")
        self.engine.add_dependency("middle", "root")
        self.engine.add_dependency("last", "middle")
        self.engine.set_state("root", "running")
        self.engine.set_state("root", "failed")
        self.assertEqual(self.engine.ready_tasks(["root", "middle"]), [])
        self.assertEqual(self.engine.blocked_tasks(), ["middle", "last"])

    def test_external_completed_override_does_not_authorize_start(self):
        self.register("a", "b")
        self.engine.add_dependency("b", "a")
        self.assertEqual(self.engine.ready_tasks(["a"]), ["b"])
        with self.assertRaises(ValueError):
            self.engine.set_state("b", "running")
        self.assertEqual(self.engine.get_state("b"), "pending")

    def test_add_dependency_to_running_task_rejected_without_mutation(self):
        self.register("a", "b")
        self.engine.set_state("b", "running")
        before = self.snapshot()
        with self.assertRaises(ValueError):
            self.engine.add_dependency("b", "a")
        self.assertEqual(self.snapshot(), before)

    def test_add_dependency_to_terminal_task_rejected_without_mutation(self):
        self.register("a", "done", "failed")
        self.engine.set_state("done", "running")
        self.engine.set_state("done", "completed")
        self.engine.set_state("failed", "running")
        self.engine.set_state("failed", "failed")
        before = self.snapshot()
        for task_id in ("done", "failed"):
            with self.subTest(task_id=task_id):
                with self.assertRaises(ValueError):
                    self.engine.add_dependency(task_id, "a")
                self.assertEqual(self.snapshot(), before)

    def test_add_dependency_to_pending_task_after_failure_blocks_it(self):
        self.register("root", "child")
        self.engine.set_state("root", "running")
        self.engine.set_state("root", "failed")
        self.engine.add_dependency("child", "root")
        self.assertEqual(self.engine.blocked_tasks(), ["child"])
        self.assertEqual(self.engine.ready_tasks(), [])

    def test_ready_order_stable_with_mixed_states(self):
        self.register("a", "b", "c", "d", "e")
        self.engine.add_dependency("d", "a")
        self.engine.add_dependency("e", "b")
        self.engine.set_state("a", "running")
        self.engine.set_state("a", "completed")
        self.engine.set_state("b", "running")
        self.engine.set_state("b", "failed")
        self.assertEqual(self.engine.ready_tasks(), ["c", "d"])
        self.assertEqual(self.engine.blocked_tasks(), ["e"])
        for _ in range(3):
            self.assertEqual(self.engine.ready_tasks(), ["c", "d"])

    def test_failed_task_is_not_a_blocked_task(self):
        self.register("a", "b")
        self.engine.set_state("a", "running")
        self.engine.set_state("a", "failed")
        self.assertEqual(self.engine.blocked_tasks(), [])
        self.assertEqual(self.engine.ready_tasks(), ["b"])

    def test_rejected_transition_preserves_existing_completed_chain(self):
        self.register("a", "b", "c")
        self.engine.add_dependency("b", "a")
        self.engine.add_dependency("c", "b")
        self.engine.set_state("a", "running")
        self.engine.set_state("a", "completed")
        before = self.snapshot()
        with self.assertRaises(ValueError):
            self.engine.set_state("c", "running")
        self.assertEqual(self.snapshot(), before)
        self.engine.set_state("b", "running")
        self.engine.set_state("b", "completed")
        self.assertEqual(self.engine.ready_tasks(), ["c"])


if __name__ == "__main__":
    unittest.main()
