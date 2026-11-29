"""Dependency graph core for tasks, using only the Python standard library.

Task IDs are nonblank strings. Registration order is the deterministic tie
breaker for topological sorting and readiness. Lifecycle states are pending, running, completed, and failed. JSON
persistence is intentionally deferred to a later development stage.
"""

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
