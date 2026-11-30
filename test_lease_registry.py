"""Deterministic unit tests for registration, exclusive leases, and fencing."""

import unittest
from dataclasses import FrozenInstanceError

from lease_registry import Lease, LeaseRegistry


class FakeClock:
    def __init__(self, now=100.0):
        self.now = now
        self.calls = 0

    def __call__(self):
        self.calls += 1
        return self.now

    def advance(self, seconds):
        self.now += seconds


class LeaseRegistryTests(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.registry = LeaseRegistry(self.clock)

    def register(self, *ids):
        for resource_id in ids:
            self.registry.register_resource(resource_id)

    def test_empty_registry(self):
        self.assertEqual(self.registry._resources, {})

    def test_register_without_clock(self):
        self.register("gpu")
        self.assertEqual(self.registry.last_token("gpu"), 0)
        self.assertIsNone(self.registry.get_lease("gpu"))
        self.assertFalse(self.registry.is_expired("gpu"))
        self.assertEqual(self.clock.calls, 0)

    def test_case_sensitive_ids_and_order(self):
        self.register("GPU", "gpu", "with space")
        self.assertEqual(list(self.registry._resources), ["GPU", "gpu", "with space"])

    def test_duplicate_registration_atomic(self):
        self.register("gpu")
        before = dict(self.registry._resources["gpu"])
        with self.assertRaises(ValueError):
            self.registry.register_resource("gpu")
        self.assertEqual(self.registry._resources["gpu"], before)

    def test_invalid_resource_ids(self):
        for value in (None, 0, True, 3.5, [], {}, b"gpu"):
            with self.subTest(value=value), self.assertRaises(TypeError):
                self.registry.register_resource(value)
        for value in ("", " \t\n"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.registry.register_resource(value)
        self.assertEqual(self.registry._resources, {})

    def test_immutable_lease_snapshot(self):
        self.register("gpu")
        lease = self.registry.acquire("gpu", "ragna", 10)
        self.assertIsInstance(lease, Lease)
        self.assertEqual((lease.resource_id, lease.agent_id, lease.token, lease.expires_at),
                         ("gpu", "ragna", 1, 110.0))
        self.assertIs(self.registry.get_lease("gpu"), lease)
        with self.assertRaises(FrozenInstanceError):
            lease.agent_id = "yuki"

    def test_exclusive_against_other_agent(self):
        self.register("gpu")
        first = self.registry.acquire("gpu", "ragna", 10)
        with self.assertRaises(ValueError):
            self.registry.acquire("gpu", "yuki", 10)
        self.assertIs(self.registry.get_lease("gpu"), first)
        self.assertEqual(self.registry.last_token("gpu"), 1)

    def test_exclusive_against_same_agent(self):
        self.register("gpu")
        first = self.registry.acquire("gpu", "ragna", 10)
        with self.assertRaises(ValueError):
            self.registry.acquire("gpu", "ragna", 10)
        self.assertIs(self.registry.get_lease("gpu"), first)
        self.assertEqual(self.registry.last_token("gpu"), 1)

    def test_just_before_expiration_still_active(self):
        self.register("gpu")
        first = self.registry.acquire("gpu", "ragna", 10)
        self.clock.now = 109.999
        self.assertFalse(self.registry.is_expired("gpu"))
        self.assertIs(self.registry.get_lease("gpu"), first)
        with self.assertRaises(ValueError):
            self.registry.acquire("gpu", "yuki", 1)

    def test_exact_expiration_boundary(self):
        self.register("gpu")
        self.registry.acquire("gpu", "ragna", 10)
        self.clock.now = 110.0
        self.assertTrue(self.registry.is_expired("gpu"))
        self.assertIsNone(self.registry.get_lease("gpu"))
        lease = self.registry.acquire("gpu", "yuki", 10)
        self.assertEqual((lease.agent_id, lease.token, lease.expires_at),
                         ("yuki", 2, 120.0))

    def test_after_expiration_new_agent(self):
        self.register("gpu")
        self.registry.acquire("gpu", "ragna", 10)
        self.clock.advance(11)
        self.assertTrue(self.registry.is_expired("gpu"))
        self.assertEqual(self.registry.acquire("gpu", "yuki", 3).token, 2)

    def test_expiration_allows_same_agent_again(self):
        self.register("gpu")
        self.registry.acquire("gpu", "ragna", 1)
        self.clock.advance(1)
        self.assertEqual(self.registry.acquire("gpu", "ragna", 2).token, 2)

    def test_fencing_monotonic_across_fifty_acquisitions(self):
        self.register("gpu")
        for expected in range(1, 51):
            lease = self.registry.acquire("gpu", f"agent-{expected % 3}", 1)
            self.assertEqual(lease.token, expected)
            self.assertEqual(self.registry.last_token("gpu"), expected)
            self.clock.advance(1)
        self.assertIsNone(self.registry.get_lease("gpu"))
        self.assertEqual(self.registry.last_token("gpu"), 50)

    def test_fencing_independent_per_resource(self):
        self.register("a", "b")
        self.assertEqual(self.registry.acquire("a", "x", 1).token, 1)
        self.clock.advance(1)
        self.assertEqual(self.registry.acquire("a", "y", 1).token, 2)
        self.assertEqual(self.registry.acquire("b", "z", 5).token, 1)
        self.assertEqual((self.registry.last_token("a"), self.registry.last_token("b")), (2, 1))

    def test_independent_resources_concurrently_active(self):
        self.register("a", "b")
        a = self.registry.acquire("a", "ragna", 5)
        b = self.registry.acquire("b", "yuki", 5)
        self.assertEqual(self.registry.get_lease("a"), a)
        self.assertEqual(self.registry.get_lease("b"), b)

    def test_fractional_ttl(self):
        self.register("gpu")
        self.assertEqual(self.registry.acquire("gpu", "ragna", .25).expires_at, 100.25)
        self.clock.advance(.25)
        self.assertTrue(self.registry.is_expired("gpu"))

    def test_non_numeric_ttl_rejected_without_clock_read(self):
        self.register("gpu")
        for value in (None, True, False, "1", b"1", [], {}, 1 + 2j):
            with self.subTest(value=value), self.assertRaises(TypeError):
                self.registry.acquire("gpu", "ragna", value)
        self.assertEqual((self.registry.last_token("gpu"), self.clock.calls), (0, 0))

    def test_non_positive_or_nonfinite_ttl_rejected(self):
        self.register("gpu")
        for value in (0, -0.0, -1, -1.25, float("nan"), float("inf"),
                      -float("inf"), 10 ** 500):
            with self.subTest(value=str(value)[:50]), self.assertRaises(ValueError):
                self.registry.acquire("gpu", "ragna", value)
        self.assertEqual((self.registry.last_token("gpu"), self.clock.calls), (0, 0))

    def test_ttl_too_small_for_clock_resolution(self):
        self.register("gpu")
        with self.assertRaises(ValueError):
            self.registry.acquire("gpu", "ragna", 1e-300)
        self.assertEqual(self.registry.last_token("gpu"), 0)

    def test_deadline_overflow_atomic(self):
        self.register("gpu")
        self.clock.now = 1e308
        with self.assertRaises(ValueError):
            self.registry.acquire("gpu", "ragna", 1e308)
        self.assertEqual(self.registry.last_token("gpu"), 0)
        self.assertIsNone(self.registry._resources["gpu"]["lease"])

    def test_invalid_agent_ids_atomic(self):
        self.register("gpu")
        for value in (None, True, 0, 2.0, [], {}):
            with self.subTest(value=value), self.assertRaises(TypeError):
                self.registry.acquire("gpu", value, 10)
        for value in ("", "  \t"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.registry.acquire("gpu", value, 10)
        self.assertEqual((self.registry.last_token("gpu"), self.clock.calls), (0, 0))

    def test_unknown_resource_errors(self):
        for operation in (lambda: self.registry.acquire("missing", "ragna", 10),
                          lambda: self.registry.get_lease("missing"),
                          lambda: self.registry.is_expired("missing"),
                          lambda: self.registry.last_token("missing")):
            with self.assertRaises(KeyError):
                operation()
        self.assertEqual(self.registry._resources, {})

    def test_invalid_resource_ids_for_acquire(self):
        self.register("gpu")
        for value in (None, False, 1, [], {}):
            with self.subTest(value=value), self.assertRaises(TypeError):
                self.registry.acquire(value, "ragna", 1)
        for value in ("", " \t"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.registry.acquire(value, "ragna", 1)
        self.assertEqual(self.registry.last_token("gpu"), 0)

    def test_noncallable_clock_rejected(self):
        for value in (False, 1, "clock", [], {}):
            with self.subTest(value=value), self.assertRaises(TypeError):
                LeaseRegistry(value)

    def test_invalid_clock_readings_rejected(self):
        self.register("gpu")
        for value in (None, True, False, "100", [], {}, float("nan"),
                      float("inf"), -float("inf"), 10 ** 500):
            self.clock.now = value
            with self.subTest(value=str(value)[:50]), self.assertRaises((TypeError, ValueError)):
                self.registry.acquire("gpu", "ragna", 10)
        self.assertEqual(self.registry.last_token("gpu"), 0)
        self.assertIsNone(self.registry._resources["gpu"]["lease"])

    def test_clock_exception_atomic(self):
        def broken():
            raise RuntimeError("clock unavailable")
        registry = LeaseRegistry(broken)
        registry.register_resource("gpu")
        with self.assertRaisesRegex(RuntimeError, "clock unavailable"):
            registry.acquire("gpu", "ragna", 10)
        self.assertEqual(registry.last_token("gpu"), 0)
        self.assertIsNone(registry._resources["gpu"]["lease"])

    def test_invalid_reacquisition_preserves_lease(self):
        self.register("gpu")
        first = self.registry.acquire("gpu", "ragna", 10)
        self.clock.advance(1)
        for ttl in (0, -1, float("inf"), 1e308):
            with self.subTest(ttl=ttl), self.assertRaises(ValueError):
                self.registry.acquire("gpu", "yuki", ttl)
            self.assertIs(self.registry.get_lease("gpu"), first)
            self.assertEqual(self.registry.last_token("gpu"), 1)

    def test_invalid_clock_preserves_active_lease(self):
        self.register("gpu")
        first = self.registry.acquire("gpu", "ragna", 10)
        self.clock.now = float("nan")
        with self.assertRaises(ValueError):
            self.registry.acquire("gpu", "yuki", 10)
        self.assertIs(self.registry._resources["gpu"]["lease"], first)
        self.assertEqual(self.registry.last_token("gpu"), 1)

    def test_expiration_inspection_does_not_evict(self):
        self.register("gpu")
        first = self.registry.acquire("gpu", "ragna", 1)
        self.clock.advance(1)
        self.assertTrue(self.registry.is_expired("gpu"))
        self.assertIsNone(self.registry.get_lease("gpu"))
        self.assertIs(self.registry._resources["gpu"]["lease"], first)
        self.assertEqual(self.registry.last_token("gpu"), 1)

    def test_clock_read_once_per_acquire(self):
        self.register("gpu")
        self.registry.acquire("gpu", "ragna", 1)
        self.assertEqual(self.clock.calls, 1)
        self.clock.advance(1)
        self.registry.acquire("gpu", "yuki", 1)
        self.assertEqual(self.clock.calls, 2)

    def test_failed_acquire_does_not_change_other_resources(self):
        self.register("a", "b")
        a = self.registry.acquire("a", "ragna", 10)
        b = self.registry.acquire("b", "yuki", 20)
        with self.assertRaises(ValueError):
            self.registry.acquire("a", "other", 1)
        self.assertEqual((self.registry.get_lease("a"), self.registry.get_lease("b")), (a, b))
        self.assertEqual((self.registry.last_token("a"), self.registry.last_token("b")), (1, 1))

    def test_expired_replacement_preserves_old_snapshot(self):
        self.register("gpu")
        old = self.registry.acquire("gpu", "ragna", 1)
        self.clock.advance(1)
        new = self.registry.acquire("gpu", "yuki", 1)
        self.assertEqual((old.token, new.token), (1, 2))
        self.assertIs(self.registry.get_lease("gpu"), new)
        self.assertFalse(self.registry.is_expired("gpu"))

    def test_default_clock_acquisition(self):
        registry = LeaseRegistry()
        registry.register_resource("gpu")
        lease = registry.acquire("gpu", "ragna", 60)
        self.assertGreater(lease.expires_at, 0)
        self.assertEqual(lease.token, 1)
        self.assertEqual(registry.get_lease("gpu"), lease)

class LeaseLifecycleTests(unittest.TestCase):
    """Renewal/release tests supplement the original 33 regression cases."""

    def setUp(self):
        self.clock = FakeClock()
        self.registry = LeaseRegistry(self.clock)
        self.registry.register_resource("gpu")

    def acquire(self, agent="ragna", ttl=10):
        return self.registry.acquire("gpu", agent, ttl)

    def test_renew_extends_from_previous_deadline(self):
        old = self.acquire()
        self.clock.now = 101
        renewed = self.registry.renew("gpu", "ragna", old.token, 5)
        self.assertEqual(renewed.expires_at, 115)
        self.assertEqual(renewed.token, 1)
        self.assertEqual(renewed.agent_id, "ragna")
        self.assertEqual(old.expires_at, 110)
        self.assertIs(self.registry.get_lease("gpu"), renewed)
        self.assertEqual(self.registry.last_token("gpu"), 1)

    def test_renew_just_before_expiry(self):
        old = self.acquire()
        self.clock.now = 109.999
        renewed = self.registry.renew("gpu", "ragna", old.token, 2)
        self.assertEqual(renewed.expires_at, 112)
        self.clock.now = 110
        self.assertIs(self.registry.get_lease("gpu"), renewed)

    def test_renew_at_exact_expiry_rejected_atomically(self):
        old = self.acquire()
        self.clock.now = 110
        with self.assertRaises(ValueError):
            self.registry.renew("gpu", "ragna", old.token, 2)
        self.assertIs(self.registry._resources["gpu"]["lease"], old)
        self.assertEqual(self.registry.last_token("gpu"), 1)

    def test_renew_after_expiry_rejected(self):
        old = self.acquire()
        self.clock.now = 111
        with self.assertRaises(ValueError):
            self.registry.renew("gpu", "ragna", old.token, 2)
        self.assertEqual(self.registry.acquire("gpu", "yuki", 5).token, 2)

    def test_renew_by_other_agent_rejected(self):
        old = self.acquire()
        with self.assertRaises(ValueError):
            self.registry.renew("gpu", "yuki", old.token, 2)
        self.assertIs(self.registry.get_lease("gpu"), old)

    def test_renew_with_wrong_token_rejected(self):
        old = self.acquire()
        for token in (2, 1000):
            with self.subTest(token=token), self.assertRaises(ValueError):
                self.registry.renew("gpu", "ragna", token, 2)
        self.assertIs(self.registry.get_lease("gpu"), old)

    def test_renew_same_token_multiple_times(self):
        old = self.acquire()
        one = self.registry.renew("gpu", "ragna", old.token, 2)
        two = self.registry.renew("gpu", "ragna", old.token, 3)
        self.assertEqual((one.expires_at, two.expires_at), (112, 115))
        self.assertEqual(self.registry.last_token("gpu"), 1)

    def test_renew_invalid_ttl_rejected_without_clock_read(self):
        old = self.acquire()
        previous_calls = self.clock.calls
        for ttl in (None, True, "2", [], 1 + 2j):
            with self.subTest(ttl=ttl), self.assertRaises(TypeError):
                self.registry.renew("gpu", "ragna", old.token, ttl)
        for ttl in (0, -1, float("nan"), float("inf"), 10 ** 500):
            with self.subTest(ttl=str(ttl)[:40]), self.assertRaises(ValueError):
                self.registry.renew("gpu", "ragna", old.token, ttl)
        self.assertEqual(self.clock.calls, previous_calls)
        self.assertIs(self.registry._resources["gpu"]["lease"], old)
        self.assertEqual(self.registry.last_token("gpu"), 1)

    def test_renew_ttl_too_small_to_extend(self):
        old = self.acquire()
        with self.assertRaises(ValueError):
            self.registry.renew("gpu", "ragna", old.token, 1e-300)
        self.assertIs(self.registry.get_lease("gpu"), old)

    def test_renew_overflow_deadline_atomic(self):
        self.clock.now = 1e308
        old = self.acquire(ttl=1e292)
        with self.assertRaises(ValueError):
            self.registry.renew("gpu", "ragna", old.token, 1e308)
        self.assertIs(self.registry.get_lease("gpu"), old)
        self.assertEqual(self.registry.last_token("gpu"), 1)

    def test_renew_fractional_ttl(self):
        old = self.acquire(ttl=1)
        renewed = self.registry.renew("gpu", "ragna", old.token, .25)
        self.assertEqual(renewed.expires_at, 101.25)

    def test_release_success_and_immediate_reacquire(self):
        old = self.acquire()
        self.assertIsNone(self.registry.release("gpu", "ragna", old.token))
        self.assertIsNone(self.registry.get_lease("gpu"))
        self.assertFalse(self.registry.is_expired("gpu"))
        self.assertEqual(self.registry.last_token("gpu"), 1)
        new = self.acquire("yuki")
        self.assertEqual((new.agent_id, new.token), ("yuki", 2))

    def test_release_same_agent_reacquire_increases_token(self):
        old = self.acquire()
        self.registry.release("gpu", "ragna", old.token)
        self.assertEqual(self.acquire().token, 2)

    def test_release_repeated_rejected(self):
        old = self.acquire()
        self.registry.release("gpu", "ragna", old.token)
        with self.assertRaises(ValueError):
            self.registry.release("gpu", "ragna", old.token)
        self.assertIsNone(self.registry.get_lease("gpu"))
        self.assertEqual(self.registry.last_token("gpu"), 1)

    def test_release_other_agent_rejected(self):
        old = self.acquire()
        with self.assertRaises(ValueError):
            self.registry.release("gpu", "yuki", old.token)
        self.assertIs(self.registry.get_lease("gpu"), old)

    def test_release_wrong_token_rejected(self):
        old = self.acquire()
        with self.assertRaises(ValueError):
            self.registry.release("gpu", "ragna", 2)
        self.assertIs(self.registry.get_lease("gpu"), old)

    def test_release_at_exact_expiration_rejected(self):
        old = self.acquire()
        self.clock.now = 110
        with self.assertRaises(ValueError):
            self.registry.release("gpu", "ragna", old.token)
        self.assertTrue(self.registry.is_expired("gpu"))
        self.assertIs(self.registry._resources["gpu"]["lease"], old)
        self.assertEqual(self.acquire("yuki").token, 2)

    def test_release_after_expiration_rejected(self):
        old = self.acquire()
        self.clock.now = 111
        with self.assertRaises(ValueError):
            self.registry.release("gpu", "ragna", old.token)
        self.assertIs(self.registry._resources["gpu"]["lease"], old)

    def test_stale_token_after_expiration_and_reacquisition(self):
        old = self.acquire()
        self.clock.now = 110
        new = self.acquire("yuki")
        with self.assertRaises(ValueError):
            self.registry.renew("gpu", "ragna", old.token, 2)
        with self.assertRaises(ValueError):
            self.registry.release("gpu", "ragna", old.token)
        self.assertIs(self.registry.get_lease("gpu"), new)
        self.assertEqual(self.registry.last_token("gpu"), 2)

    def test_stale_token_after_release_and_reacquisition(self):
        old = self.acquire()
        self.registry.release("gpu", "ragna", old.token)
        new = self.acquire("ragna")
        with self.assertRaises(ValueError):
            self.registry.release("gpu", "ragna", old.token)
        with self.assertRaises(ValueError):
            self.registry.renew("gpu", "ragna", old.token, 2)
        self.assertIs(self.registry.get_lease("gpu"), new)
        self.assertEqual(new.token, 2)

    def test_invalid_tokens_rejected_without_clock_read(self):
        old = self.acquire()
        before = self.clock.calls
        for token in (None, True, False, 1.0, "1", [], {}):
            with self.subTest(token=token), self.assertRaises(TypeError):
                self.registry.renew("gpu", "ragna", token, 2)
            with self.subTest(token=token), self.assertRaises(TypeError):
                self.registry.release("gpu", "ragna", token)
        for token in (0, -1):
            with self.subTest(token=token), self.assertRaises(ValueError):
                self.registry.renew("gpu", "ragna", token, 2)
            with self.subTest(token=token), self.assertRaises(ValueError):
                self.registry.release("gpu", "ragna", token)
        self.assertEqual(self.clock.calls, before)
        self.assertIs(self.registry._resources["gpu"]["lease"], old)

    def test_invalid_agents_rejected_without_clock_read(self):
        old = self.acquire()
        before = self.clock.calls
        for agent in (None, True, 42, [], {}):
            with self.subTest(agent=agent), self.assertRaises(TypeError):
                self.registry.renew("gpu", agent, old.token, 2)
            with self.subTest(agent=agent), self.assertRaises(TypeError):
                self.registry.release("gpu", agent, old.token)
        for agent in ("", " \t"):
            with self.subTest(agent=agent), self.assertRaises(ValueError):
                self.registry.renew("gpu", agent, old.token, 2)
            with self.subTest(agent=agent), self.assertRaises(ValueError):
                self.registry.release("gpu", agent, old.token)
        self.assertEqual(self.clock.calls, before)
        self.assertIs(self.registry._resources["gpu"]["lease"], old)

    def test_unknown_resource_for_renew_and_release(self):
        old = self.acquire()
        for operation in (lambda: self.registry.renew("unknown", "ragna", old.token, 2),
                          lambda: self.registry.release("unknown", "ragna", old.token)):
            with self.assertRaises(KeyError):
                operation()
        self.assertIs(self.registry.get_lease("gpu"), old)

    def test_invalid_resource_ids_for_renew_and_release(self):
        old = self.acquire()
        for resource in (None, 2, True):
            with self.subTest(resource=resource), self.assertRaises(TypeError):
                self.registry.renew(resource, "ragna", old.token, 2)
            with self.subTest(resource=resource), self.assertRaises(TypeError):
                self.registry.release(resource, "ragna", old.token)
        for resource in ("", " \t"):
            with self.subTest(resource=resource), self.assertRaises(ValueError):
                self.registry.renew(resource, "ragna", old.token, 2)
            with self.subTest(resource=resource), self.assertRaises(ValueError):
                self.registry.release(resource, "ragna", old.token)
        self.assertIs(self.registry.get_lease("gpu"), old)

    def test_no_lease_cannot_renew_or_release(self):
        for operation in (lambda: self.registry.renew("gpu", "ragna", 1, 2),
                          lambda: self.registry.release("gpu", "ragna", 1)):
            with self.assertRaises(ValueError):
                operation()
        self.assertEqual(self.registry.last_token("gpu"), 0)
        self.assertIsNone(self.registry.get_lease("gpu"))

    def test_clock_failure_during_renew_and_release_atomic(self):
        old = self.acquire()
        self.clock.now = float("nan")
        for operation in (lambda: self.registry.renew("gpu", "ragna", old.token, 2),
                          lambda: self.registry.release("gpu", "ragna", old.token)):
            with self.assertRaises(ValueError):
                operation()
        self.assertIs(self.registry._resources["gpu"]["lease"], old)
        self.assertEqual(self.registry.last_token("gpu"), 1)

    def test_clock_read_once_per_successful_renew_and_release(self):
        old = self.acquire()
        before = self.clock.calls
        self.registry.renew("gpu", "ragna", old.token, 2)
        self.assertEqual(self.clock.calls, before + 1)
        self.registry.release("gpu", "ragna", old.token)
        self.assertEqual(self.clock.calls, before + 2)

    def test_renew_does_not_affect_other_resource(self):
        self.registry.register_resource("cpu")
        old = self.acquire()
        other = self.registry.acquire("cpu", "yuki", 10)
        self.registry.renew("gpu", "ragna", old.token, 3)
        self.assertIs(self.registry.get_lease("cpu"), other)
        self.assertEqual(self.registry.last_token("cpu"), 1)

    def test_release_does_not_affect_other_resource(self):
        self.registry.register_resource("cpu")
        old = self.acquire()
        other = self.registry.acquire("cpu", "yuki", 10)
        self.registry.release("gpu", "ragna", old.token)
        self.assertIs(self.registry.get_lease("cpu"), other)
        self.assertEqual(self.registry.last_token("cpu"), 1)

    def test_fencing_across_many_release_cycles(self):
        for expected in range(1, 41):
            lease = self.acquire(agent=f"agent-{expected % 2}")
            self.assertEqual(lease.token, expected)
            self.registry.renew("gpu", lease.agent_id, lease.token, 1)
            self.registry.release("gpu", lease.agent_id, lease.token)
        self.assertEqual(self.registry.last_token("gpu"), 40)
        self.assertEqual(self.acquire("yuki").token, 41)

    def test_renewed_lease_blocks_competitors(self):
        old = self.acquire()
        self.registry.renew("gpu", "ragna", old.token, 10)
        self.clock.now = 110
        with self.assertRaises(ValueError):
            self.acquire("yuki")
        self.clock.now = 120
        self.assertEqual(self.acquire("yuki").token, 2)


if __name__ == "__main__":
    unittest.main()
