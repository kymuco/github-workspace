"""Dependency graph core for tasks, using only the Python standard library.

Task IDs are nonblank strings. Registration order is the deterministic tie
breaker for topological sorting and readiness. State transitions and JSON
persistence are intentionally deferred to later development stages.
"""

from heapq import heappop, heappush


class DependencyEngine:
    """A directed acyclic graph of tasks and their prerequisites.

    ``add_dependency(task_id, depends_on)`` means *task_id* cannot become
    ready until *depends_on* is completed. Invalid changes leave the graph
    untouched. Tasks start in the ``pending`` state; the state map is reserved
    for a future lifecycle API.
    """

    STATES = frozenset({"pending", "running", "completed", "failed"})

    def __init__(self):
        self._dependencies = {}  # task ID -> set of prerequisite task IDs
        self._states = {}  # task ID -> state; transitions come in stage 2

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
        duplicate edges or edges that would create a cycle.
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

        ``completed`` is an optional iterable of registered task IDs, useful
        before the state-transition API is introduced. A task supplied in
        ``completed`` is not returned as ready. Once lifecycle transitions are
        supported, internally completed tasks are also taken into account.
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
        return [
            task_id for task_id, prerequisites in self._dependencies.items()
            if self._states[task_id] == "pending"
            and task_id not in completed_ids
            and prerequisites.issubset(completed_ids)
        ]
