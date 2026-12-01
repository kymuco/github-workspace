"""Exclusive, time-bounded resource leases with per-resource fencing tokens.

This stage provides registration, acquisition, expiration, and read-only
inspection. Renewal, release, JSON persistence, and distributed coordination
are intentionally reserved for later stages.

Clock values and expiration timestamps use seconds on the same clock scale.
The default clock is time.time (Unix seconds); tests can inject a callable.
"""

from dataclasses import dataclass
import math
import time


@dataclass(frozen=True)
class Lease:
    """Immutable snapshot of an acquired resource lease.

    ``token`` is a positive, monotonically increasing fencing token scoped to
    ``resource_id``. ``expires_at`` is exclusive: the lease is expired when
    the clock reads ``now >= expires_at``.
    """

    resource_id: str
    agent_id: str
    token: int
    expires_at: float


class LeaseRegistry:
    """Sequential, in-memory registry of exclusive resource leases.

    Resource and agent IDs are nonblank, case-sensitive strings. A resource
    can have at most one unexpired lease. Expired leases may be replaced by
    any agent, including their former owner. Each successful acquisition
    increases that resource's fencing token; failures never advance it.

    The registry is not thread-safe or a distributed lock service.
    """

    def __init__(self, clock=None):
        if clock is None:
            clock = time.time
        if not callable(clock):
            raise TypeError("clock must be callable")
        self._clock = clock
        # resource_id -> {"last_token": int, "lease": Lease | None}
        self._resources = {}

    @staticmethod
    def _validate_id(value, label):
        if not isinstance(value, str):
            raise TypeError(f"{label} must be a string")
        if not value.strip():
            raise ValueError(f"{label} must not be blank")

    @staticmethod
    def _validate_ttl(ttl):
        if isinstance(ttl, bool) or not isinstance(ttl, (int, float)):
            raise TypeError("ttl must be a positive finite number of seconds")
        try:
            value = float(ttl)
        except OverflowError as exc:
            raise ValueError("ttl must be finite") from exc
        if not math.isfinite(value) or value <= 0:
            raise ValueError("ttl must be positive and finite")
        return value

    def _now(self):
        value = self._clock()
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError("clock must return a finite number")
        try:
            now = float(value)
        except OverflowError as exc:
            raise ValueError("clock must return a finite number") from exc
        if not math.isfinite(now):
            raise ValueError("clock must return a finite number")
        return now

    def _resource(self, resource_id):
        self._validate_id(resource_id, "resource ID")
        try:
            return self._resources[resource_id]
        except KeyError:
            raise KeyError(f"unknown resource: {resource_id!r}") from None

    def register_resource(self, resource_id):
        """Register a unique resource without acquiring it; return None.

        Raises TypeError/ValueError for invalid IDs and ValueError for an
        existing resource. Failed registration leaves the registry unchanged.
        """
        self._validate_id(resource_id, "resource ID")
        if resource_id in self._resources:
            raise ValueError(f"resource already registered: {resource_id!r}")
        self._resources[resource_id] = {"last_token": 0, "lease": None}

    def acquire(self, resource_id, agent_id, ttl):
        """Exclusively acquire a resource for a strictly positive finite TTL.

        Returns a frozen Lease containing the new fencing token and deadline.
        Raises KeyError for an unknown resource; TypeError/ValueError for bad
        IDs, TTL, or clock; ValueError if an unexpired lease exists, even when
        held by the same agent. A lease is expired at now == expires_at.
        Every validation precedes mutation; rejected acquisitions do not
        modify the lease or its fencing counter.
        """
        record = self._resource(resource_id)
        self._validate_id(agent_id, "agent ID")
        seconds = self._validate_ttl(ttl)
        now = self._now()
        expires_at = now + seconds
        if not math.isfinite(expires_at) or expires_at <= now:
            raise ValueError("ttl produces an invalid or unrepresentable deadline")
        previous = record["lease"]
        if previous is not None and now < previous.expires_at:
            raise ValueError(f"resource is already leased: {resource_id!r}")
        token = record["last_token"] + 1
        lease = Lease(resource_id, agent_id, token, expires_at)
        record["last_token"] = token
        record["lease"] = lease
        return lease

    def get_lease(self, resource_id):
        """Return the active immutable Lease, or None if absent/expired.

        Inspection does not erase expired leases or reset fencing counters.
        The clock is read only when a lease has previously been acquired.
        """
        record = self._resource(resource_id)
        lease = record["lease"]
        if lease is None:
            return None
        return lease if self._now() < lease.expires_at else None

    def is_expired(self, resource_id):
        """Return True iff the most recent lease exists and has expired.

        A never-acquired resource is not considered expired. This read-only
        check preserves the historical lease and fencing counter.
        """
        record = self._resource(resource_id)
        lease = record["lease"]
        return lease is not None and self._now() >= lease.expires_at

    def last_token(self, resource_id):
        """Return the highest token issued for this resource (0 if none)."""
        return self._resource(resource_id)["last_token"]
