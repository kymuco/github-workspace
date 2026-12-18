"""Validated deterministic dependency graph."""
from dataclasses import dataclass
from heapq import heapify, heappop, heappush
from typing import Iterable


@dataclass(frozen=True)
class Task:
    name: str
    dependencies: tuple[str, ...] = ()
    retries: int = 0

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Task name must be nonempty")
        if type(self.retries) is not int or self.retries < 0:
            raise ValueError("Retries must be a nonnegative integer")
        if not isinstance(self.dependencies, tuple):
            raise ValueError("Dependencies must be a tuple")
        if any(not isinstance(d, str) or not d.strip() for d in self.dependencies):
            raise ValueError("Invalid dependency name")
        if len(set(self.dependencies)) != len(self.dependencies):
            raise ValueError("Duplicate dependency")


class Graph:
    def __init__(self, tasks: Iterable[Task]):
        self._tasks = {}
        for task in tasks:
            if not isinstance(task, Task):
                raise ValueError("Graph entries must be Task instances")
            if task.name in self._tasks:
                raise ValueError(f"Duplicate task: {task.name}")
            self._tasks[task.name] = task
        self._order = self._sort()

    def _sort(self):
        children = {name: [] for name in self._tasks}
        degree = {}
        for name, task in self._tasks.items():
            degree[name] = len(task.dependencies)
            for dep in task.dependencies:
                if dep not in children:
                    raise ValueError(f"Unknown dependency: {dep}")
                children[dep].append(name)
        ready = [name for name, count in degree.items() if count == 0]
        heapify(ready)
        order = []
        while ready:
            name = heappop(ready)
            order.append(name)
            for child in children[name]:
                degree[child] -= 1
                if degree[child] == 0:
                    heappush(ready, child)
        if len(order) != len(self._tasks):
            raise ValueError("Dependency cycle detected")
        return tuple(order)

    @property
    def order(self):
        return self._order

    def __getitem__(self, name):
        return self._tasks[name]
