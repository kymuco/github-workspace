"""Dependency graph core for tasks, using only the Python standard library.

Task IDs are nonblank strings. Registration order is the deterministic tie
breaker for topological sorting and readiness. Lifecycle states are pending, running, completed, and failed. JSON
persistence uses a validated, versioned JSON document.
"""

import json
from heapq import heappop, heappush


class DependencyEngine:
    """A directed acyclic graph of tasks and their prerequisites.

    ``add_dependency(task_id, depends_on)`` means *task_id* cannot become
    ready until *depends_on* is completed. Invalid changes leave the graph
    untouched. Tasks start in ``pending``. The only legal transitions are
    ``pending -> running`` (if all dependencies are completed) and
    ``running -> completed`` or ``running -> failed``. Terminal states never
    change. A failed task blocks all pending transitive dependents without
    introducing a fifth state.
    """

    STATES = frozenset({"pending", "running", "completed", "failed"})

    def __init__(self):
        self._dependencies = {}  # task ID -> set of prerequisite task IDs
        self._states = {}  # task ID -> one of STATES

    @staticmethod
    def _validate_id(task_id):
        if not isinstance(task_id, str):
            raise TypeError("task ID must be a string")
        if not task_id.strip():
            raise ValueError("task ID must not be empty or whitespace-only")

    def register_task(self, task_id):
        """Register a unique task in the initial ``pending`` state.

        Raises TypeError/ValueError for invalid IDs, or ValueError for an
        already registered ID.
        """
        self._validate_id(task_id)
        if task_id in self._dependencies:
            raise ValueError(f"task already registered: {task_id!r}")
        self._dependencies[task_id] = set()
        self._states[task_id] = "pending"

    def _can_reach(self, start, target):
        """Check whether *start* transitively depends on *target*."""
        pending = [start]
        visited = set()
        while pending:
            current = pending.pop()
            if current == target:
                return True
            if current not in visited:
                visited.add(current)
                pending.extend(self._dependencies[current])
        return False

    def add_dependency(self, task_id, depends_on):
        """Add a prerequisite, rejecting missing IDs, duplicates and cycles.

        Raises KeyError for unknown tasks and ValueError for self-links,
        duplicate edges, cycles, or modifying an already-started task.
        Dependencies may be added only while the dependent task is pending;
        this prevents invalidating the prerequisites of running/finished work.
        """
        self._validate_id(task_id)
        self._validate_id(depends_on)
        if task_id not in self._dependencies:
            raise KeyError(f"unknown task: {task_id!r}")
        if depends_on not in self._dependencies:
            raise KeyError(f"unknown task: {depends_on!r}")
        if task_id == depends_on:
            raise ValueError("a task cannot depend on itself")
        if depends_on in self._dependencies[task_id]:
            raise ValueError("dependency already exists")
        if self._states[task_id] != "pending":
            raise ValueError("cannot change dependencies of a non-pending task")
        if self._can_reach(depends_on, task_id):
            raise ValueError("dependency would create a cycle")
        self._dependencies[task_id].add(depends_on)

    def topological_sort(self):
        """Return prerequisite-first IDs with registration-order tie breaks."""
        ids = list(self._dependencies)
        position = {task_id: index for index, task_id in enumerate(ids)}
        remaining = {task_id: len(deps) for task_id, deps in self._dependencies.items()}
        dependents = {task_id: [] for task_id in ids}
        for task_id, deps in self._dependencies.items():
            for prerequisite in deps:
                dependents[prerequisite].append(task_id)

        heap = []
        for task_id in ids:
            if remaining[task_id] == 0:
                heappush(heap, position[task_id])

        result = []
        while heap:
            task_id = ids[heappop(heap)]
            result.append(task_id)
            for dependent in dependents[task_id]:
                remaining[dependent] -= 1
                if remaining[dependent] == 0:
                    heappush(heap, position[dependent])
        if len(result) != len(ids):
            raise RuntimeError("dependency graph contains a cycle")
        return result

    def ready_tasks(self, completed=None):
        """Return pending tasks whose prerequisites are all completed.

        Internally completed tasks are always recognized. For compatibility
        with the stage-1 API, ``completed`` may also provide an iterable of
        additional registered IDs treated as completed *for this query only*.
        It does not mutate states or authorize ``set_state`` transitions.
        Failed ancestors still block their descendants even if explicitly
        included in ``completed``. Results follow task registration order.
        """
        completed_ids = {
            task_id for task_id, state in self._states.items()
            if state == "completed"
        }
        if completed is not None:
            if isinstance(completed, (str, bytes)):
                raise TypeError("completed must be an iterable of task IDs")
            try:
                iterator = iter(completed)
            except TypeError as exc:
                raise TypeError("completed must be an iterable of task IDs") from exc
            for task_id in iterator:
                self._validate_id(task_id)
                if task_id not in self._dependencies:
                    raise KeyError(f"unknown completed task: {task_id!r}")
                completed_ids.add(task_id)
        blocked = set(self.blocked_tasks())
        return [
            task_id for task_id, prerequisites in self._dependencies.items()
            if self._states[task_id] == "pending"
            and task_id not in completed_ids
            and task_id not in blocked
            and prerequisites.issubset(completed_ids)
        ]

    def get_state(self, task_id):
        """Return a task's lifecycle state; raise KeyError for unknown IDs."""
        self._validate_id(task_id)
        if task_id not in self._states:
            raise KeyError(f"unknown task: {task_id!r}")
        return self._states[task_id]

    def set_state(self, task_id, new_state):
        """Perform one validated lifecycle transition, or raise ValueError.

        Allowed: pending -> running only if ready; running -> completed/failed.
        Repeated transitions, skipping running, reverting to pending, and all
        changes from completed/failed are forbidden. The state is changed only
        after every validation succeeds. No external ``completed`` overrides
        from ``ready_tasks`` are considered when starting a task.
        """
        current = self.get_state(task_id)
        if not isinstance(new_state, str):
            raise TypeError("state must be a string")
        if new_state not in self.STATES:
            raise ValueError(f"unknown task state: {new_state!r}")
        if current == "pending" and new_state == "running":
            if task_id not in self.ready_tasks():
                raise ValueError("task is not ready to run")
        elif current == "running" and new_state in {"completed", "failed"}:
            pass
        else:
            raise ValueError(f"invalid state transition: {current} -> {new_state}")
        self._states[task_id] = new_state

    def blocked_tasks(self):
        """Return pending tasks blocked by any failed direct/transitive dependency.

        Failure propagates through pending descendants without changing their
        state; failed tasks themselves are terminal, not blocked. The returned
        list is deterministic in registration order, not topological order.
        """
        blocked = set()
        for task_id in self.topological_sort():
            if self._states[task_id] != "pending":
                continue
            if any(self._states[dep] == "failed" or dep in blocked
                   for dep in self._dependencies[task_id]):
                blocked.add(task_id)
        return [task_id for task_id in self._dependencies if task_id in blocked]

    def to_json(self):
        """Serialize to compact, deterministic, version-1 JSON.

        The document is {"version": 1, "tasks": [{"id": ..., "dependencies":
        [...], "state": ...}, ...]}. Task order is registration order and each
        dependency list follows that same order, not hash-set iteration order.
        No Python objects or executable code are serialized.
        """
        ids = list(self._dependencies)
        tasks = [
            {
                "id": task_id,
                "dependencies": [dep for dep in ids
                                 if dep in self._dependencies[task_id]],
                "state": self._states[task_id],
            }
            for task_id in ids
        ]
        return json.dumps({"version": 1, "tasks": tasks},
                          ensure_ascii=False, allow_nan=False,
                          separators=(",", ":"))

    @classmethod
    def from_json(cls, payload):
        """Construct a fully validated graph from version-1 JSON.

        Reject malformed JSON, duplicate object keys, unsupported versions,
        invalid IDs/states/edges, cycles, and impossible lifecycle snapshots.
        A running/completed/failed task must have all prerequisites completed.
        Pending tasks may depend on unfinished or failed tasks. Parsing never
        executes code and does not modify an existing engine.

        Raises TypeError for non-string payloads, ValueError for invalid JSON
        or schema content.
        """
        if not isinstance(payload, str):
            raise TypeError("JSON payload must be a string")

        def unique_keys(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError(f"duplicate JSON object key: {key!r}")
                result[key] = value
            return result

        def invalid_constant(value):
            raise ValueError(f"non-standard JSON constant: {value}")

        data = json.loads(payload, object_pairs_hook=unique_keys,
                          parse_constant=invalid_constant)
        if type(data) is not dict or set(data) != {"version", "tasks"}:
            raise ValueError("JSON root must contain exactly version and tasks")
        if type(data["version"]) is not int or data["version"] != 1:
            raise ValueError("unsupported dependency graph JSON version")
        if type(data["tasks"]) is not list:
            raise ValueError("tasks must be a list")

        candidate = cls()
        entries = data["tasks"]
        for entry in entries:
            if type(entry) is not dict or set(entry) != {"id", "dependencies", "state"}:
                raise ValueError("task must contain exactly id, dependencies, state")
            task_id = entry["id"]
            if type(task_id) is not str or not task_id.strip():
                raise ValueError("task ID must be a nonblank string")
            if type(entry["dependencies"]) is not list:
                raise ValueError("dependencies must be a list")
            deps = entry["dependencies"]
            if any(type(dep) is not str or not dep.strip() for dep in deps):
                raise ValueError("dependency IDs must be nonblank strings")
            if len(deps) != len(set(deps)):
                raise ValueError("duplicate dependency ID")
            if type(entry["state"]) is not str or entry["state"] not in cls.STATES:
                raise ValueError("invalid task state")
            if task_id in candidate._dependencies:
                raise ValueError("duplicate task ID")
            candidate.register_task(task_id)

        # Register all IDs before edges so forward references are legal.
        for entry in entries:
            for prerequisite in entry["dependencies"]:
                try:
                    candidate.add_dependency(entry["id"], prerequisite)
                except (KeyError, ValueError) as exc:
                    raise ValueError("invalid task dependency") from exc

        for entry in entries:
            candidate._states[entry["id"]] = entry["state"]
        for task_id, prerequisites in candidate._dependencies.items():
            if candidate._states[task_id] != "pending" and any(
                    candidate._states[dep] != "completed" for dep in prerequisites):
                raise ValueError("non-pending task has unfinished dependency")
        return candidate

    def load_json(self, payload):
        """Replace this graph atomically with a validated JSON snapshot.

        On any error, both the current graph and its lifecycle states remain
        untouched. Returns self for convenience.
        """
        candidate = type(self).from_json(payload)
        self._dependencies = candidate._dependencies
        self._states = candidate._states
        return self
