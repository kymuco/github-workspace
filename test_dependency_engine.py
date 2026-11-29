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

class DependencyJsonTests(unittest.TestCase):
    """Stage-3 JSON round-trip and hostile-input regression coverage."""

    def setUp(self):
        self.engine = DependencyEngine()

    def register(self, *ids):
        for task_id in ids:
            self.engine.register_task(task_id)

    def payload(self, tasks, version=1):
        import json
        return json.dumps({"version": version, "tasks": tasks})

    def entry(self, task_id, deps=None, state="pending"):
        return {"id": task_id, "dependencies": [] if deps is None else deps,
                "state": state}

    def assert_equivalent(self, restored):
        self.assertEqual(restored.to_json(), self.engine.to_json())
        self.assertEqual(restored.topological_sort(), self.engine.topological_sort())
        self.assertEqual(restored.ready_tasks(), self.engine.ready_tasks())
        self.assertEqual(restored.blocked_tasks(), self.engine.blocked_tasks())
        for task_id in self.engine._dependencies:
            self.assertEqual(restored.get_state(task_id), self.engine.get_state(task_id))
            self.assertEqual(restored._dependencies[task_id],
                             self.engine._dependencies[task_id])

    def test_empty_graph_round_trip(self):
        self.assertEqual(self.engine.to_json(), '{"version":1,"tasks":[]}')
        self.assert_equivalent(DependencyEngine.from_json(self.engine.to_json()))

    def test_single_pending_task_round_trip(self):
        self.register("solo")
        self.assert_equivalent(DependencyEngine.from_json(self.engine.to_json()))

    def test_branching_forward_references_and_order(self):
        self.register("finish", "right", "left", "root")
        self.engine.add_dependency("finish", "left")
        self.engine.add_dependency("finish", "right")
        self.engine.add_dependency("right", "root")
        self.engine.add_dependency("left", "root")
        restored = DependencyEngine.from_json(self.engine.to_json())
        self.assert_equivalent(restored)
        self.assertEqual(restored.topological_sort(),
                         ["root", "right", "left", "finish"])
        self.assertEqual(restored._dependencies["finish"], {"left", "right"})
        self.assertEqual(restored.to_json(), self.engine.to_json())

    def test_all_four_states_round_trip(self):
        self.register("done", "running", "failed", "pending", "after-done")
        self.engine.add_dependency("after-done", "done")
        for task_id in ("done", "running", "failed"):
            self.engine.set_state(task_id, "running")
        self.engine.set_state("done", "completed")
        self.engine.set_state("failed", "failed")
        self.assert_equivalent(DependencyEngine.from_json(self.engine.to_json()))
        self.assertEqual(self.engine.ready_tasks(), ["pending", "after-done"])

    def test_direct_and_transitive_failure_round_trip(self):
        self.register("last", "middle", "root", "free")
        self.engine.add_dependency("last", "middle")
        self.engine.add_dependency("middle", "root")
        self.engine.set_state("root", "running")
        self.engine.set_state("root", "failed")
        restored = DependencyEngine.from_json(self.engine.to_json())
        self.assert_equivalent(restored)
        self.assertEqual(restored.blocked_tasks(), ["last", "middle"])
        self.assertEqual(restored.ready_tasks(), ["free"])

    def test_completed_dependency_unlocks_after_restore(self):
        self.register("dependent", "root")
        self.engine.add_dependency("dependent", "root")
        self.engine.set_state("root", "running")
        self.engine.set_state("root", "completed")
        restored = DependencyEngine.from_json(self.engine.to_json())
        self.assert_equivalent(restored)
        self.assertEqual(restored.ready_tasks(), ["dependent"])
        restored.set_state("dependent", "running")
        restored.set_state("dependent", "completed")
        self.assertEqual(restored.ready_tasks(), [])

    def test_running_dependent_with_completed_prerequisite(self):
        self.register("child", "root")
        self.engine.add_dependency("child", "root")
        self.engine.set_state("root", "running")
        self.engine.set_state("root", "completed")
        self.engine.set_state("child", "running")
        self.assert_equivalent(DependencyEngine.from_json(self.engine.to_json()))

    def test_completed_dependent_with_completed_prerequisite(self):
        self.register("child", "root")
        self.engine.add_dependency("child", "root")
        for task_id in ("root", "child"):
            self.engine.set_state(task_id, "running")
            self.engine.set_state(task_id, "completed")
        self.assert_equivalent(DependencyEngine.from_json(self.engine.to_json()))

    def test_failed_dependent_with_completed_prerequisite(self):
        self.register("child", "root")
        self.engine.add_dependency("child", "root")
        self.engine.set_state("root", "running")
        self.engine.set_state("root", "completed")
        self.engine.set_state("child", "running")
        self.engine.set_state("child", "failed")
        self.assert_equivalent(DependencyEngine.from_json(self.engine.to_json()))

    def test_deterministic_dependency_order_and_serialization(self):
        self.register("child", "z", "a", "m")
        for dep in ("m", "a", "z"):
            self.engine.add_dependency("child", dep)
        serialized = self.engine.to_json()
        self.assertEqual(DependencyEngine.from_json(serialized).to_json(), serialized)
        self.assertEqual(__import__("json").loads(serialized)["tasks"][0]["dependencies"],
                         ["z", "a", "m"])
        self.assertEqual(self.engine.to_json(), serialized)

    def test_unicode_and_escaped_task_ids(self):
        self.register('задача "A"', 'タスク\nB', 'مرحلة\\C')
        self.engine.add_dependency('タスク\nB', 'задача "A"')
        self.assert_equivalent(DependencyEngine.from_json(self.engine.to_json()))

    def test_from_json_creates_independent_graph(self):
        self.register("a")
        restored = DependencyEngine.from_json(self.engine.to_json())
        restored.register_task("b")
        self.assertEqual(self.engine.topological_sort(), ["a"])
        self.assertEqual(restored.topological_sort(), ["a", "b"])

    def test_load_json_replaces_graph_and_returns_self(self):
        self.register("old")
        replacement = self.payload([self.entry("new")])
        self.assertIs(self.engine.load_json(replacement), self.engine)
        self.assertEqual(self.engine.topological_sort(), ["new"])
        self.assertEqual(self.engine.ready_tasks(), ["new"])

    def test_load_json_round_trip_replaces_states_and_blocked(self):
        self.register("old")
        payload = self.payload([self.entry("child", ["root"]),
                                self.entry("root", state="failed")])
        self.engine.load_json(payload)
        self.assertEqual(self.engine.blocked_tasks(), ["child"])
        self.assertEqual(self.engine.ready_tasks(), [])
        self.assertEqual(self.engine.get_state("root"), "failed")

    def test_stage_one_completed_override_survives_restore(self):
        self.register("a", "b")
        self.engine.add_dependency("b", "a")
        restored = DependencyEngine.from_json(self.engine.to_json())
        self.assertEqual(restored.ready_tasks(["a"]), ["b"])
        self.assertEqual(restored.get_state("a"), "pending")

    def test_invalid_json_syntax(self):
        for bad in ("", "{", "not JSON", '{"version":1,', "[1,", "null garbage"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    DependencyEngine.from_json(bad)

    def test_non_string_json_input_rejected(self):
        for bad in (None, 1, {}, [], b'{}'):
            with self.subTest(bad=bad):
                with self.assertRaises(TypeError):
                    DependencyEngine.from_json(bad)

    def test_root_must_be_exact_object(self):
        for bad in ('null', '[]', '42', 'true', '"hello"',
                    '{"version":1}', '{"tasks":[]}',
                    '{"version":1,"tasks":[],"extra":0}'):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    DependencyEngine.from_json(bad)

    def test_version_must_be_exact_integer_one(self):
        for version in (0, 2, -1, True, False, 1.0, "1", None):
            with self.subTest(version=version):
                with self.assertRaises(ValueError):
                    DependencyEngine.from_json(self.payload([], version))

    def test_tasks_must_be_list(self):
        for bad in (None, {}, "task", 3, True):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    DependencyEngine.from_json(self.payload(bad))

    def test_entry_must_be_exact_object(self):
        for bad in (None, [], "task", 0, {}, {"id": "a"},
                    {"id": "a", "dependencies": []},
                    {"id": "a", "dependencies": [], "state": "pending", "x": 1}):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    DependencyEngine.from_json(self.payload([bad]))

    def test_task_ids_must_be_unique_nonblank_strings(self):
        for bad in (None, 0, False, [], {}, "", " \t"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    DependencyEngine.from_json(self.payload([self.entry(bad)]))
        with self.assertRaises(ValueError):
            DependencyEngine.from_json(self.payload([self.entry("a"), self.entry("a")]))

    def test_dependency_list_type_rejected(self):
        for bad in (None, "a", {}, 0, True):
            with self.subTest(bad=bad):
                entry = self.entry("a")
                entry["dependencies"] = bad
                with self.assertRaises(ValueError):
                    DependencyEngine.from_json(self.payload([entry]))

    def test_invalid_dependency_id_types_rejected(self):
        for bad in (None, 1, False, {}, [], "", " \n"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    DependencyEngine.from_json(self.payload([self.entry("a", [bad])]))

    def test_duplicate_dependencies_rejected(self):
        with self.assertRaises(ValueError):
            DependencyEngine.from_json(self.payload([self.entry("a"),
                                                      self.entry("b", ["a", "a"])]))

    def test_unknown_dependency_rejected(self):
        with self.assertRaises(ValueError):
            DependencyEngine.from_json(self.payload([self.entry("a", ["missing"])]))

    def test_self_dependency_rejected(self):
        with self.assertRaises(ValueError):
            DependencyEngine.from_json(self.payload([self.entry("a", ["a"])]))

    def test_two_node_cycle_rejected(self):
        with self.assertRaises(ValueError):
            DependencyEngine.from_json(self.payload([self.entry("a", ["b"]),
                                                      self.entry("b", ["a"])]))

    def test_long_cycle_rejected(self):
        with self.assertRaises(ValueError):
            DependencyEngine.from_json(self.payload([self.entry("a", ["c"]),
                                                      self.entry("b", ["a"]),
                                                      self.entry("c", ["b"])]))

    def test_invalid_states_rejected(self):
        for state in (None, 1, False, {}, [], "", "ready", "blocked", "COMPLETED"):
            with self.subTest(state=state):
                with self.assertRaises(ValueError):
                    DependencyEngine.from_json(self.payload([self.entry("a", state=state)]))

    def test_nonpending_task_requires_completed_prerequisites(self):
        for state in ("running", "completed", "failed"):
            for dep_state in ("pending", "running", "failed"):
                with self.subTest(state=state, dep_state=dep_state):
                    with self.assertRaises(ValueError):
                        DependencyEngine.from_json(self.payload([
                            self.entry("child", ["root"], state),
                            self.entry("root", state=dep_state)]))

    def test_pending_task_can_have_unfinished_prerequisites(self):
        for state in ("pending", "running", "failed", "completed"):
            with self.subTest(state=state):
                restored = DependencyEngine.from_json(self.payload([
                    self.entry("child", ["root"]),
                    self.entry("root", state=state)]))
                self.assertEqual(restored.get_state("child"), "pending")
                self.assertEqual(restored.blocked_tasks(),
                                 ["child"] if state == "failed" else [])

    def test_duplicate_json_object_keys_rejected(self):
        for bad in ('{"version":1,"version":1,"tasks":[]}',
                    '{"version":1,"tasks":[{"id":"a","id":"b",'
                    '"dependencies":[],"state":"pending"}]}'):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    DependencyEngine.from_json(bad)

    def test_nonstandard_json_constants_rejected(self):
        for bad in ('{"version":NaN,"tasks":[]}',
                    '{"version":1,"tasks":Infinity}',
                    '{"version":1,"tasks":-Infinity}'):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    DependencyEngine.from_json(bad)

    def test_rejected_load_is_atomic_for_every_invalid_category(self):
        self.register("root", "child", "free")
        self.engine.add_dependency("child", "root")
        self.engine.set_state("root", "running")
        self.engine.set_state("root", "failed")
        before = self.engine.to_json()
        invalid = (
            "{",
            '{"version":2,"tasks":[]}',
            self.payload([self.entry("a"), self.entry("a")]),
            self.payload([self.entry("a", ["unknown"])]),
            self.payload([self.entry("a", ["b"]), self.entry("b", ["a"])]),
            self.payload([self.entry("a", state="blocked")]),
            self.payload([self.entry("a", ["b"], "running"), self.entry("b")]),
        )
        for bad in invalid:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    self.engine.load_json(bad)
                self.assertEqual(self.engine.to_json(), before)
                self.assertEqual(self.engine.blocked_tasks(), ["child"])
                self.assertEqual(self.engine.ready_tasks(), ["free"])

    def test_json_string_cannot_execute_python(self):
        marker = "__import__('os').system('echo SHOULD_NOT_EXECUTE')"
        with self.assertRaises(ValueError):
            DependencyEngine.from_json(marker)
        self.register(marker)
        self.assert_equivalent(DependencyEngine.from_json(self.engine.to_json()))

    def test_long_chain_round_trip(self):
        ids = [f"task-{i}" for i in range(120)]
        self.register(*ids)
        for index in range(1, len(ids)):
            self.engine.add_dependency(ids[index], ids[index - 1])
        self.assert_equivalent(DependencyEngine.from_json(self.engine.to_json()))


if __name__ == "__main__":
    unittest.main()
