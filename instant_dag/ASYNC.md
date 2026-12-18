# Async integration

Python 3.11+, standard library only.

```python
import asyncio
from instant_dag import Graph, Task
from instant_dag.async_runner import execute_async, ExecutionOptions

async def load(_):
    return 21

async def transform(inputs):
    return inputs["load"] * 2

async def main():
    graph = Graph([Task("load"), Task("transform", ("load",), retries=1)])
    report = await execute_async(
        graph, {"load": load, "transform": transform},
        ExecutionOptions(concurrency=4, timeout=10, retry_delay=0.1),
    )
    assert report.ok
    print(report.results["transform"].value)

asyncio.run(main())
```

Run tests from the repository root:

    python -m unittest instant_dag.test_engine instant_dag.test_async_runner -v

Handlers must be trusted async callables and cooperate with cancellation.
Timeouts are per attempt, not hard process deadlines. Blocking synchronous
work must be isolated by the caller. Retry delays occupy a concurrency slot.
Dependency values are shared by reference; treat them as immutable.
The report mapping has deterministic graph order, while event ordering
reflects actual concurrent execution. No persistence, distributed execution,
sandboxing, exactly-once side effects or hard resource limits are promised.
