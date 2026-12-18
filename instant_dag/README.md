# Instant DAG experiment

A dependency-free Python 3.10+ sequential task engine. Graph validation happens
before execution; lexicographic tie-breaking makes ordering deterministic.
Failed tasks retry up to their configured limit, descendants are blocked,
and unrelated tasks continue. Reports include an ordered attempt event log.

Run from the repository root:

    python -m unittest instant_dag.test_engine -v

Handlers receive a read-only mapping of direct dependency outputs. Values
themselves are not deep-frozen. Handlers are trusted Python callables; this
is not a sandbox. Retries can repeat side effects, so use idempotent handlers.
No concurrency, persistence, timeout or cancellation is implemented.
