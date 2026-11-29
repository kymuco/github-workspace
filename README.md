# GitHub Workspace

## MiniDocDB — Storage Engine (stage 1 of 4)

`minidocdb` is a standard-library-only Python package providing a small, persistent JSON document store. Stage 1 implements CRUD and file-backed storage. Stage 2 adds a Query Engine and stage 3 adds persistent equality-index definitions. Transactions, concurrency control and crash-safe atomic replacement remain future work.

### API

```python
from minidocdb import MiniDocDB

db = MiniDocDB("records.json")
record_id = db.insert({"name": "Ada", "tags": ["math"]})  # positive integer
print(db.get(record_id))                  # {'name': 'Ada', 'tags': ['math']}
print(db.all())                           # list of document dictionaries
print(db.update(record_id, {"name": "Ada Lovelace"}))  # True, full replacement
print(db.delete(record_id))               # True
print(db.get(record_id))                  # None
```

- `MiniDocDB(path)` accepts a string or `os.PathLike` path to a UTF-8 JSON file. A missing file starts an empty store; an existing valid file is loaded. A malformed or incompatible file raises `ValueError` **without rewriting it**.
- `insert(document) -> int` stores a JSON-compatible dictionary, immediately writes the file and returns a unique positive integer ID. IDs are not reused after deletion, including across restarts.
- `get(id) -> dict | None` returns a detached copy, or `None` if the ID is absent.
- `update(id, document) -> bool` replaces the *entire* document and persists it; returns `False` for a missing ID.
- `delete(id) -> bool` removes the document and persists it; returns `False` for a missing ID.
- `all() -> list[dict]` returns detached copies in insertion order. Document IDs are not injected into document content.

Documents must be dictionaries with **string keys** and recursively JSON-compatible values (`null`/`None`, booleans, integers, finite floats, strings, lists and dictionaries). Unsupported values and invalid IDs are rejected explicitly. Cyclic documents and non-finite numbers are rejected. Neither input mutation nor mutation of returned documents changes stored records.

Each successful mutation rewrites the JSON file with `version`, `next_id` and `documents` metadata. Reopening the same path restores records and the next unused ID. Use one writer at a time: this stage has no locking, transaction isolation, atomic file replacement or recovery from interrupted writes. Do not rely on it for crash-safe production storage yet.

### Tests

From the repository root:

```sh
python -m unittest discover -v
```

`test_minidocdb.py` covers CRUD, full replacement, persistence, stable IDs, detached copies, invalid inputs and preservation of malformed storage files. `test_minidocdb_query.py` covers filtering, sorting, pagination, searching, validation and query/CRUD compatibility. `test_minidocdb_index.py` covers index lifecycle, persistence, CRUD consistency, scalar/complex values, result equivalence and performance of indexed filtering.


## MiniDocDB — Query Engine (stage 2 of 4)

Both query methods operate on **top-level document fields**, read from the in-memory store without writing to disk, and return **independent deep copies** in deterministic order. Neither method returns document IDs or changes the Storage Engine API.

### `find(filters=None, sort_by=None, descending=False, limit=None, offset=0) -> list[dict]`

- `filters`: `None` or a JSON-compatible dictionary of field/value equality conditions (logical **AND**). `{}` selects all records. Missing fields **never match**, including when filtering for `None`. Nested JSON objects and lists can be compared by value; booleans are distinct from numbers (`True` is not equal to `1`), while integer and float numbers compare numerically (`1 == 1.0`).
- `sort_by`: `None` retains insertion order, otherwise a **nonempty top-level field name**. Values for that field must be all numeric (integers/floats), all strings, or all booleans; mixing kinds or sorting `None`, lists, or dictionaries raises `TypeError`. Sorting is **stable** for ties. Records **missing the sort field appear last**, both ascending and descending, retaining their relative insertion order. String sorting is case-sensitive.
- `descending`: a boolean (`False` by default). `limit`: `None` (unlimited) or a nonnegative integer. `offset`: a nonnegative integer (`0` by default). `limit=0` returns an empty list. Booleans are not accepted as integers for pagination.
- Processing order: **filter → sort → offset → limit**. Invalid argument types raise `TypeError`; negative limits/offsets, empty sort names and non-finite filter numbers raise `ValueError`. Validation also occurs on an empty database.

### `search(text, fields=None) -> list[dict]`

- `text` is a **nonempty string**; matches are case-insensitive Unicode substrings using `str.casefold()`.
- `fields=None` scans **all top-level string-valued fields**. Supply a list or tuple of nonempty field-name strings to restrict the scan; `fields=[]` matches nothing. Missing fields and non-string values are ignored. Nested objects/lists are **not** searched recursively.
- Results are in insertion order. Duplicate matching fields do not duplicate records. Invalid types raise `TypeError`; empty text or field names raise `ValueError`.

### Examples

```python
from minidocdb import MiniDocDB

db = MiniDocDB("records.json")
db.insert({"name": "Ada", "team": "math", "score": 10})
db.insert({"name": "Grace", "team": "code", "score": 20})
db.insert({"name": "Alan", "team": "math", "score": 15})

# Equality filtering + descending sorting + pagination:
print(db.find({"team": "math"}, sort_by="score", descending=True,
              limit=1, offset=0))  # [{'name': 'Alan', 'team': 'math', 'score': 15}]

# Case-insensitive substring search, optionally scoped to fields:
print(db.search("ADA", fields=["name"]))  # [{'name': 'Ada', 'team': 'math', 'score': 10}]
```

**Limitations:** Queries without a suitable equality index scan records in memory. Stage 3 adds equality indexes for selected top-level fields; stage 4 adds transactions and recovery. Concurrent writers and crash-safe atomic replacement are not supported yet.


## MiniDocDB — Index Engine (stage 3 of 4)

Indexes are **optional equality accelerators** for `find(filters=...)`. They do not alter the existing Storage or Query API, document content, matching semantics, insertion order, stable sorting or pagination. `search()` remains a substring scan and is not accelerated by equality indexes.

### Index API

```python
from minidocdb import MiniDocDB

db = MiniDocDB("records.json")
db.insert({"team": "math", "score": 10})
db.insert({"team": "code", "score": 20})
db.insert({"team": "math", "score": 15})

print(db.create_index("team"))  # True; False if already indexed
print(db.create_index("score"))  # True
print(db.list_indexes())         # ['team', 'score']
print(db.find({"team": "math"}, sort_by="score", descending=True, limit=1))
# [{'team': 'math', 'score': 15}]
print(db.drop_index("score"))    # True; False if not indexed
```

- `create_index(field) -> bool` builds and persists an index on a **nonempty top-level field name**. Repeating an existing definition returns `False` without rewriting the file.
- `drop_index(field) -> bool` removes a definition and persists the change; absent indexes return `False` without writing.
- `list_indexes() -> list[str]` returns a detached list of indexed fields in creation order.
- `field` must be a nonempty string (`TypeError` for other types; `ValueError` for empty strings).

Index definitions are saved in the same JSON storage file as the documents, under `indexes`. The original version-1 files without that field remain readable. The internal lookup tables are **rebuilt when opening** the database; they are kept consistent after successful `insert()`, full-replacement `update()` and `delete()` operations. Missing fields are never treated as `null`.

Indexes hash **scalar JSON values**: strings, booleans, numbers and `null`/`None`. Numeric `1` and `1.0` compare equal; booleans remain distinct from numbers. Multiple indexed filters are intersected, then every candidate is checked with the original Query Engine equality rules. Filters on lists or objects use the normal scan fallback, even when their field has an index; this avoids incorrect matches for unhashable or nested values. Other indexed scalar conditions may still narrow those scans. Duplicate values are supported.

Candidate results are restored to original insertion order **before** the existing stable sort and pagination steps. An index can reduce equality checks for selective scalar filters, but is not a full-text, range, or sorting index. The index structures live in process memory, and maintaining them adds memory and write overhead. This stage still rewrites the storage file on successful mutations and does **not** provide transactions, concurrent-writer safety, atomic replacement or crash recovery; those are planned for stage 4.
