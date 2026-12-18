"""Sequential executor with retries and failure propagation."""
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Any, Callable, Mapping
from .graph import Graph


class Status(str, Enum):
    SUCCESS = "success"
    FAILED = "failed"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class Result:
    status: Status
    attempts: int
    value: Any = None
    error: str | None = None
    blocked_by: tuple[str, ...] = ()


@dataclass(frozen=True)
class Event:
    task: str
    attempt: int
    kind: str


@dataclass(frozen=True)
class Report:
    results: Mapping[str, Result]
    events: tuple[Event, ...]

    @property
    def ok(self):
        return all(r.status == Status.SUCCESS for r in self.results.values())


def execute(graph: Graph, handlers: Mapping[str, Callable]) -> Report:
    handlers = dict(handlers)
    unexpected = handlers.keys() - set(graph.order)
    if unexpected:
        raise ValueError(f"Unexpected handlers: {sorted(map(repr, unexpected))}")
    missing = set(graph.order) - handlers.keys()
    if missing:
        raise ValueError(f"Missing handlers: {sorted(missing)}")
    if any(not callable(handlers[name]) for name in graph.order):
        raise ValueError("Handlers must be callable")
    results = {}
    events = []
    for name in graph.order:
        task = graph[name]
        blocked = tuple(dep for dep in task.dependencies
                        if results[dep].status != Status.SUCCESS)
        if blocked:
            results[name] = Result(Status.BLOCKED, 0, blocked_by=blocked)
            events.append(Event(name, 0, "blocked"))
            continue
        inputs = MappingProxyType({dep: results[dep].value
                                   for dep in task.dependencies})
        for attempt in range(1, task.retries + 2):
            events.append(Event(name, attempt, "started"))
            try:
                value = handlers[name](inputs)
            except Exception as exc:
                events.append(Event(name, attempt, "failed"))
                results[name] = Result(Status.FAILED, attempt,
                                       error=f"{type(exc).__name__}: {exc}")
            else:
                results[name] = Result(Status.SUCCESS, attempt, value=value)
                events.append(Event(name, attempt, "succeeded"))
                break
    return Report(MappingProxyType(results), tuple(events))
