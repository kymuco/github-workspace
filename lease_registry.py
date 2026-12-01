"""Exclusive, time-bounded resource leases with per-resource fencing tokens.

This stage provides registration, acquisition, renewal, release, expiration,
read-only inspection, and JSON persistence. Distributed coordination is not
provided.

Clock values and persisted expiration timestamps are absolute seconds on the
same clock scale. The default clock is time.time (Unix seconds). Injected clocks
must use a compatible epoch and units before and after restoration: monotonic
clocks with process-specific origins cannot safely be restored across runs.
Clock rollback can prolong leases; this is not a distributed lock service.
"""

from dataclasses import dataclass
import json
import math
import time


@dataclass(frozen=True)
class Lease:
    """Immutable snapshot of an acquired or renewed resource lease.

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
    increases that resource's fencing token; renewal keeps the same token,
    and release never resets the counter. Failures never advance the counter.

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

    @staticmethod
    def _validate_token(token):
        if isinstance(token, bool) or not isinstance(token, int):
            raise TypeError("fencing token must be a positive integer")
        if token <= 0:
            raise ValueError("fencing token must be a positive integer")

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

    def _authorized_lease(self, resource_id, agent_id, token):
        """Validate credentials and expiry without modifying registry state."""
        record = self._resource(resource_id)
        self._validate_id(agent_id, "agent ID")
        self._validate_token(token)
        lease = record["lease"]
        # Invalid credentials must not become valid even if the clock moves.
        if lease is None or lease.agent_id != agent_id or lease.token != token:
            raise ValueError("no lease held by agent with this fencing token")
        now = self._now()
        if now >= lease.expires_at:
            raise ValueError("lease has expired")
        return record, lease, now

    def renew(self, resource_id, agent_id, token, ttl):
        """Extend an active lease by ``ttl`` seconds beyond its deadline.

        The same agent and exact positive fencing token are required. The
        lease must still be active at the clock reading. Returns a new frozen
        Lease with unchanged token and strictly later ``expires_at``; old
        snapshots are not mutated. Invalid or expired requests raise and do
        not change state. TTL is validated before reading the clock.
        """
        # Check static arguments before any clock read or state mutation.
        record = self._resource(resource_id)
        self._validate_id(agent_id, "agent ID")
        self._validate_token(token)
        seconds = self._validate_ttl(ttl)
        record, current, _ = self._authorized_lease(resource_id, agent_id, token)
        expires_at = current.expires_at + seconds
        if not math.isfinite(expires_at) or expires_at <= current.expires_at:
            raise ValueError("ttl produces an invalid or unrepresentable deadline")
        renewed = Lease(resource_id, agent_id, token, expires_at)
        record["lease"] = renewed
        return renewed

    def release(self, resource_id, agent_id, token):
        """Release an active lease held by the exact owner and fencing token.

        Returns None. Expired, already released, foreign, and stale requests
        raise ValueError without mutation. The last issued token is retained,
        so the next acquisition always receives a larger token.
        """
        record, _, _ = self._authorized_lease(resource_id, agent_id, token)
        record["lease"] = None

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

        A never-acquired or explicitly released resource is not considered
        expired. This read-only check preserves the fencing counter.
        """
        record = self._resource(resource_id)
        lease = record["lease"]
        return lease is not None and self._now() >= lease.expires_at

    def last_token(self, resource_id):
        """Return the highest token issued for this resource (0 if none)."""
        return self._resource(resource_id)["last_token"]

    def to_json(self):
        """Return deterministic, versioned JSON for the complete registry.

        Format v1: {"version":1,"resources":[{"id":str,"last_token":int,
        "lease":null|{"agent_id":str,"token":int,"expires_at":number}}, ...]}.
        The resources array retains registration order. A released resource
        has lease=null but retains its last_token; an expired lease is kept.
        No clock is read, and absolute expiry timestamps are not rebased.
        """
        resources = []
        for resource_id, record in self._resources.items():
            lease = record["lease"]
            lease_data = None if lease is None else {
                "agent_id": lease.agent_id,
                "token": lease.token,
                "expires_at": lease.expires_at,
            }
            resources.append({
                "id": resource_id,
                "last_token": record["last_token"],
                "lease": lease_data,
            })
        return json.dumps(
            {"version": 1, "resources": resources},
            ensure_ascii=True, separators=(",", ":"), allow_nan=False,
        )

    @classmethod
    def from_json(cls, data, clock=None):
        """Build a new registry from strictly validated version-1 JSON.

        Raises TypeError for non-string input and TypeError for a noncallable
        clock. Raises ValueError (including JSONDecodeError) for malformed,
        duplicate-key, unsupported, or internally inconsistent data.
        Restoration never reads the clock or drops expired lease snapshots.
        The caller must provide a clock with the same absolute time basis as
        the clock that originally issued the leases.
        """
        if not isinstance(data, str):
            raise TypeError("JSON data must be a string")

        def unique_object(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError(f"duplicate JSON key: {key!r}")
                result[key] = value
            return result

        def invalid_constant(value):
            raise ValueError(f"non-finite JSON constant: {value}")

        parsed = json.loads(
            data, object_pairs_hook=unique_object,
            parse_constant=invalid_constant,
        )
        if not isinstance(parsed, dict) or set(parsed) != {"version", "resources"}:
            raise ValueError("JSON root must contain exactly version and resources")
        if type(parsed["version"]) is not int or parsed["version"] != 1:
            raise ValueError("unsupported JSON version")
        items = parsed["resources"]
        if not isinstance(items, list):
            raise ValueError("resources must be an array")

        registry = cls(clock=clock)
        restored = {}
        for entry in items:
            if not isinstance(entry, dict) or set(entry) != {
                "id", "last_token", "lease"
            }:
                raise ValueError("each resource requires id, last_token, lease")
            resource_id = entry["id"]
            cls._validate_id(resource_id, "resource ID")
            if resource_id in restored:
                raise ValueError(f"duplicate resource ID: {resource_id!r}")
            last_token = entry["last_token"]
            if type(last_token) is not int or last_token < 0:
                raise ValueError("last_token must be a nonnegative integer")
            lease_data = entry["lease"]
            lease = None
            if lease_data is not None:
                if not isinstance(lease_data, dict) or set(lease_data) != {
                    "agent_id", "token", "expires_at"
                }:
                    raise ValueError("lease requires agent_id, token, expires_at")
                agent_id = lease_data["agent_id"]
                cls._validate_id(agent_id, "agent ID")
                token = lease_data["token"]
                if type(token) is not int or token <= 0 or token != last_token:
                    raise ValueError("lease token must equal positive last_token")
                deadline = lease_data["expires_at"]
                if isinstance(deadline, bool) or not isinstance(deadline, (int, float)):
                    raise ValueError("expires_at must be a finite number")
                try:
                    deadline = float(deadline)
                except OverflowError as exc:
                    raise ValueError("expires_at must be finite") from exc
                if not math.isfinite(deadline):
                    raise ValueError("expires_at must be finite")
                lease = Lease(resource_id, agent_id, token, deadline)
            restored[resource_id] = {"last_token": last_token, "lease": lease}
        registry._resources = restored
        return registry

    def load_json(self, data):
        """Atomically replace this registry from validated JSON.

        Retains the existing injected clock. On any validation failure the
        existing resource records, leases, and counters remain unchanged.
        """
        candidate = type(self).from_json(data, clock=self._clock)
        self._resources = candidate._resources
