"""Bounded asynchronous DAG execution for Python 3.11+."""
import asyncio
import math
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Awaitable, Callable, Mapping

from .graph import Graph
from .runner import Event, Report, Result, Status

Handler = Callable[[Mapping[str, Any]], Awaitable[Any]]


@dataclass(frozen=True, slots=True)
class ExecutionOptions:
    concurrency: int = 4
    timeout: float | None = None
    retry_delay: float = 0.0

    def __post_init__(self):
        if type(self.concurrency) is not int or self.concurrency < 1:
            raise ValueError("concurrency must be a positive integer")
        for name, value, allow_zero in (
            ("timeout", self.timeout, False),
            ("retry_delay", self.retry_delay, True),
        ):
            if name == "timeout" and value is None:
                continue
            if (type(value) not in (int, float) or not math.isfinite(value)
                    or value < 0 or (not allow_zero and value == 0)):
                raise ValueError(f"Invalid {name}")


async def execute_async(
    graph: Graph,
    handlers: Mapping[str, Handler],
    options: ExecutionOptions = ExecutionOptions(),
) -> Report:
    """Run ready tasks concurrently; cancellation propagates to active handlers.

    Timeouts are per attempt and cooperative. Retries may repeat side effects.
    Events are ordered by observation, not deterministic across concurrent runs.
    """
    handlers = dict(handlers)
    if set(handlers) != set(graph.order):
        raise ValueError("Handler names must match graph exactly")
    if any(not callable(handler) for handler in handlers.values()):
        raise ValueError("Handlers must be callable")
    results: dict[str, Result] = {}
    events: list[Event] = []
    pending = set(graph.order)
    active: dict[asyncio.Task, str] = {}

    async def run_one(name: str) -> Result:
        task = graph[name]
        inputs = MappingProxyType({
            dep: results[dep].value for dep in task.dependencies
        })
        for attempt in range(1, task.retries + 2):
            events.append(Event(name, attempt, "started"))
            try:
                async with asyncio.timeout(options.timeout):
                    value = await handlers[name](inputs)
            except Exception as exc:
                events.append(Event(name, attempt, "failed"))
                if attempt > task.retries:
                    return Result(Status.FAILED, attempt,
                                  error=f"{type(exc).__name__}: {exc}")
                if options.retry_delay:
                    await asyncio.sleep(options.retry_delay)
            else:
                events.append(Event(name, attempt, "succeeded"))
                return Result(Status.SUCCESS, attempt, value=value)
        raise AssertionError("Unreachable retry state")

    try:
        while pending or active:
            for name in graph.order:
                if name not in pending:
                    continue
                deps = graph[name].dependencies
                if not all(dep in results for dep in deps):
                    continue
                blocked = tuple(dep for dep in deps
                                if results[dep].status != Status.SUCCESS)
                if blocked:
                    pending.remove(name)
                    results[name] = Result(Status.BLOCKED, 0, blocked_by=blocked)
                    events.append(Event(name, 0, "blocked"))
                elif len(active) < options.concurrency:
                    pending.remove(name)
                    active[asyncio.create_task(run_one(name), name=name)] = name
            if active:
                done, _ = await asyncio.wait(
                    active, return_when=asyncio.FIRST_COMPLETED
                )
                for future in sorted(done, key=lambda f: active[f]):
                    name = active.pop(future)
                    results[name] = future.result()
            elif pending:
                raise RuntimeError("Scheduler cannot make progress")
    finally:
        for future in active:
            future.cancel()
        if active:
            await asyncio.gather(*active, return_exceptions=True)
    return Report(
        MappingProxyType({name: results[name] for name in graph.order}),
        tuple(events),
    )
