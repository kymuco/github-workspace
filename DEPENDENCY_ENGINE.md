# Autonomous Dependency Engine

A small, synchronous task-dependency graph and lifecycle library implemented in
**dependency_engine.py** with the Python standard library. The public entry point
is **DependencyEngine**. It models prerequisites, determines which tasks can run,
tracks outcomes, and persists validated snapshots as JSON. It does **not** execute
tasks or coordinate distributed workers.

## Task IDs and dependency graph

- Each task has a unique, case-sensitive, nonblank string ID. Leading/trailing
  whitespace is preserved; an ID containing only whitespace is rejected.
- Register tasks before adding their dependencies. All tasks start as **pending**.
- **add_dependency(task_id, depends_on)** means that *task_id* requires
  *depends_on* to be **completed** before it can run.
- A dependency must reference two existing, different tasks. Duplicate edges and
  edges creating direct or transitive cycles are rejected without mutating the
  graph. Dependencies may be added only while the dependent task is **pending**.
- Registration order determines deterministic tie-breaking. It is not a
  priority system and is not necessarily lexicographic order.

## Public API

| Call | Meaning and return value | Errors |
| --- | --- | --- |
| **DependencyEngine()** | Construct an empty graph. | — |
| **register_task(task_id)** | Add a pending task; returns None. | TypeError for a non-string ID; ValueError for blank or duplicate IDs. |
| **add_dependency(task_id, depends_on)** | Add a prerequisite; returns None. | TypeError/ValueError for malformed IDs; KeyError for unknown IDs; ValueError for self-links, duplicate edges, cycles, or a non-pending dependent task. |
| **topological_sort()** | Return a list of all task IDs, prerequisites first, with registration-order tie-breaking. | RuntimeError if an internally corrupted graph contains a cycle; public graph mutations prevent this normally. |
| **ready_tasks(completed=None)** | Return pending, unblocked tasks whose prerequisites are completed, in registration order. | TypeError for an invalid iterable or non-string ID; ValueError for blank IDs; KeyError for unknown IDs. |
| **get_state(task_id)** | Return the task's state string. | TypeError/ValueError for malformed IDs; KeyError for unknown IDs. |
| **set_state(task_id, new_state)** | Validate and apply one lifecycle transition; returns None. | TypeError for non-string states; ValueError for unknown states, forbidden transitions or premature starts; ID validation and lookup errors as above. |
| **blocked_tasks()** | Return pending tasks with a failed direct/transitive prerequisite, in registration order. | — for a valid graph. |
| **to_json()** | Return a compact, deterministic version-1 JSON string. | — for a valid graph. |
| **DependencyEngine.from_json(payload)** | Construct a new graph from a validated JSON string. | TypeError for non-string input; ValueError for invalid JSON or schema/graph/state data. |
| **load_json(payload)** | Atomically replace the receiver's graph with a validated snapshot; returns self. | Same input errors as from_json(); no mutation on validation failure. |

**ready_tasks(completed=...)** is a compatibility query override: it accepts an
iterable of additional *registered* IDs treated as completed **only for that
query**. It does not change their actual states and cannot authorize a subsequent
**set_state(..., "running")**. Failed ancestors continue to block pending
descendants even when included in the override. A string or bytes value is not
a valid completed-ID iterable.

## Topology, readiness, and failure propagation

**topological_sort()** includes every task regardless of lifecycle state. It
always places prerequisites before dependents. Among currently eligible tasks,
the earliest registered task is emitted first.

**ready_tasks()** includes only pending tasks for which **all** direct
prerequisites are completed and which are not blocked by a failed ancestor.
A task with no prerequisites is ready while pending. Running, completed, failed
and blocked pending tasks are not ready.

**blocked_tasks()** does not introduce another lifecycle state. A task remains
pending but is reported as blocked if a direct or transitive prerequisite failed.
The failed task itself is not in the blocked list. Independent branches can
continue, and completing a prerequisite can make its pending dependents ready.

## Lifecycle transitions

| Current state | Requested state | Allowed? |
| --- | --- | --- |
| pending | running | Yes, **only if** the task is in ready_tasks() without overrides. |
| running | completed | Yes. |
| running | failed | Yes. |
| pending | completed or failed | No: running cannot be skipped. |
| running | pending or running | No. |
| completed or failed | Any state, including itself | No: terminal states are immutable. |

An invalid transition raises an exception before changing any state. Failed
tasks cannot be retried or reset in this version. Dependencies of a task that
has already started cannot be edited. A completed task is not the same as a
pending task merely listed in the completed query override.

## JSON snapshot format (version 1)

The serialization has exactly two root fields, **version** and **tasks**.
The version is the integer 1 (not the boolean true or the string "1").
The tasks array follows registration order. Each entry has exactly **id**,
**dependencies**, and **state**. Dependency arrays are ordered by task
registration, independent of the order edges were originally added.

~~~json
{
  "version": 1,
  "tasks": [
    {"id": "fetch", "dependencies": [], "state": "completed"},
    {"id": "build", "dependencies": ["fetch"], "state": "failed"},
    {"id": "notify", "dependencies": ["build"], "state": "pending"}
  ]
}
~~~

**to_json()** emits the same logical shape without extra whitespace and
preserves Unicode IDs. **from_json()** accepts ordinary JSON whitespace and
validates the entire snapshot before returning a new instance. Forward
references in dependency arrays are permitted if their IDs appear somewhere
in the tasks array.

Validation rejects:

- malformed JSON, duplicate JSON object keys, NaN/Infinity, wrong or
  unsupported versions, extra/missing fields, and wrong field types;
- invalid, blank or duplicate task IDs; invalid, duplicate, self-referential
  or unknown dependency IDs; cycles;
- states outside **pending/running/completed/failed**;
- any **running**, **completed** or **failed** task whose direct prerequisites
  are not all **completed**. Pending tasks may depend on unfinished or failed
  prerequisites.

The validator checks snapshot consistency, not a historical event log of
every transition. No code from JSON is evaluated. **load_json()** parses and
validates into a separate graph first, so failed loads preserve the original
graph and states.

For disk persistence, save the returned string with UTF-8 encoding and pass
the file's contents to **from_json()** later. The engine does not automatically
write files, synchronize snapshots, or provide crash-safe transactions.

## Executable example

Run this from the directory containing **dependency_engine.py**. The example
demonstrates successful completion, an independent branch, a failed task,
transitive blocking, and JSON round-trip:

~~~python
from dependency_engine import DependencyEngine

engine = DependencyEngine()
for task_id in ("fetch", "build", "notify", "archive", "report"):
    engine.register_task(task_id)

engine.add_dependency("build", "fetch")
engine.add_dependency("notify", "build")
engine.add_dependency("archive", "notify")
engine.add_dependency("report", "fetch")

assert engine.topological_sort() == ["fetch", "build", "notify", "archive", "report"]
assert engine.ready_tasks() == ["fetch"]

engine.set_state("fetch", "running")
engine.set_state("fetch", "completed")
assert engine.ready_tasks() == ["build", "report"]

engine.set_state("build", "running")
engine.set_state("build", "failed")
assert engine.blocked_tasks() == ["notify", "archive"]
assert engine.ready_tasks() == ["report"]

# A blocked task cannot start, even though its state is still pending.
try:
    engine.set_state("notify", "running")
except ValueError:
    pass
else:
    raise AssertionError("blocked task was incorrectly started")

snapshot = engine.to_json()
restored = DependencyEngine.from_json(snapshot)
assert restored.to_json() == snapshot
assert restored.topological_sort() == engine.topological_sort()
assert restored.blocked_tasks() == ["notify", "archive"]
assert restored.ready_tasks() == ["report"]

restored.set_state("report", "running")
restored.set_state("report", "completed")
assert restored.ready_tasks() == []

# Existing instances can also be replaced atomically:
other = DependencyEngine()
other.register_task("temporary")
other.load_json(snapshot)
assert other.to_json() == snapshot
~~~

## Testing

From the directory containing the module and tests:

~~~sh
python -m unittest discover -v
~~~

The regression suite in **test_dependency_engine.py** covers empty and
branching graphs, invalid edges and cycles, deterministic ordering, state
transitions, direct/transitive failure blocking, JSON round-trips, malformed
snapshots, and atomic rejection. Keep this suite unchanged when extending
the implementation unless a separately authorized change requires it.

## Limitations and extension points

- This is an **in-memory graph/state model**, not a task executor, scheduler,
  queue, process supervisor, or distributed consensus protocol.
- There is no worker ownership, leases, heartbeats, timeouts, retries,
  cancellation, priority, resource scheduling, or automatic recovery.
- State updates and JSON snapshots have no thread/process synchronization,
  durable database transactions, or inter-agent conflict resolution.
- Completed and failed states are terminal; there is no reset/retry API.
- JSON snapshots store only IDs, dependencies, registration order and states:
  no executable payloads, results, timestamps, credentials or audit trail.
- Public methods assume callers do not directly mutate private
  **_dependencies** or **_states** dictionaries. Malformed internal state is
  not a supported extension mechanism.
- For distributed use, build a separate durable event store and concurrency
  controller around the validated graph; do not treat a JSON snapshot as a
  lock or a transactional work-claim record.
