# GitHub Workspace

## MiniDocDB — Storage Engine (stage 1 of 4)

`minidocdb` is a standard-library-only Python package providing a small, persistent JSON document store. Stage 1 implements CRUD and file-backed storage. Stage 2 adds a Query Engine, stage 3 adds persistent equality-index definitions, and stage 4 adds transactions and atomic file replacement. Concurrent-writer locking and cross-process isolation are not supported.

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
- `insert(document) -> int` stores a JSON-compatible dictionary and returns a positive integer ID. Outside a transaction the file is updated immediately; inside a transaction the write is deferred until `commit()`. Committed IDs are not reused after deletion, including across restarts. An ID allocated only in a rolled-back transaction may be allocated again.
- `get(id) -> dict | None` returns a detached copy, or `None` if the ID is absent.
- `update(id, document) -> bool` replaces the *entire* document; returns `False` for a missing ID. Persistence follows the current transaction/autocommit mode.
- `delete(id) -> bool` removes the document; returns `False` for a missing ID. Persistence follows the current transaction/autocommit mode.
- `all() -> list[dict]` returns detached copies in insertion order. Document IDs are not injected into document content.

Documents must be dictionaries with **string keys** and recursively JSON-compatible values (`null`/`None`, booleans, integers, finite floats, strings, lists and dictionaries). Unsupported values and invalid IDs are rejected explicitly. Cyclic documents and non-finite numbers are rejected. Neither input mutation nor mutation of returned documents changes stored records.

Outside a transaction, each successful mutation atomically replaces the JSON file with `version`, `next_id`, `documents` and `indexes` metadata. Inside a transaction, changes remain in memory until `commit()`. Reopening the path restores committed records, index definitions and the next unused ID. Use one writer at a time: there is no locking or cross-process transaction isolation. See the stage 4 section for crash-safety guarantees and limitations.

### Tests

From the repository root:

```sh
python -m unittest discover -v
```

`test_minidocdb.py` covers CRUD, full replacement, persistence, stable IDs, detached copies, invalid inputs and preservation of malformed storage files. `test_minidocdb_query.py` covers filtering, sorting, pagination, searching, validation and query/CRUD compatibility. `test_minidocdb_index.py` covers index lifecycle, persistence, CRUD consistency, scalar/complex values, result equivalence and performance of indexed filtering. `test_minidocdb_transactions.py` covers transactions, commit/rollback, atomic writes, simulated failures and recovery scenarios.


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

**Limitations:** Queries without a suitable equality index scan records in memory. Stage 3 provides equality indexes for selected top-level fields. Stage 4 provides transactions and atomic replacement, but concurrent writers and cross-process isolation are not supported.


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

Candidate results are restored to original insertion order **before** the existing stable sort and pagination steps. An index can reduce equality checks for selective scalar filters, but is not a full-text, range, or sorting index. The index structures live in process memory, and maintaining them adds memory and write overhead. Index definitions and lookup tables participate in stage 4 transactions: they are visible in the active instance before commit and restored on rollback. Persistence uses atomic replacement; concurrent-writer safety remains unsupported.


## MiniDocDB — Transactions and Recovery (stage 4 of 4)

### Transaction API

- `begin() -> None`: starts one transaction for this `MiniDocDB` instance. A second `begin()` before completion raises `RuntimeError` (nested transactions are unsupported).
- `commit() -> None`: writes all staged document and index changes together to the JSON file using atomic replacement. A successful commit ends the transaction. If a write fails **before replacement**, the transaction remains active: its changes are still visible to the current instance, and the caller may retry `commit()` or invoke `rollback()`.
- `rollback() -> None`: discards all staged changes and restores the original documents, next ID, insertion order, index definitions and index lookup tables. Rolled-back new IDs can be allocated again. `commit()` and `rollback()` without an active transaction raise `RuntimeError`.
- Within a transaction, `insert()`, `update()`, `delete()`, `create_index()` and `drop_index()` modify the current instance immediately **without writing to disk**. `get()`, `all()`, `find()` and `search()` see staged changes and return detached copies. Another instance reopening the same file sees only the last committed state until commit. Outside a transaction, mutations continue to autocommit.

```python
from minidocdb import MiniDocDB

db = MiniDocDB("records.json")
db.create_index("team")

# Commit documents and index changes together:
db.begin()
record_id = db.insert({"name": "Ada", "team": "math"})
db.create_index("name")
assert db.find({"team": "math"}) == [{"name": "Ada", "team": "math"}]
db.commit()  # Both document and index definitions are now persisted.

# Undo a full replacement, deletion and index change:
db.begin()
db.update(record_id, {"name": "changed"})
db.drop_index("team")
db.rollback()
assert db.get(record_id) == {"name": "Ada", "team": "math"}
assert db.list_indexes() == ["team", "name"]

# Failed commit before replacement leaves the transaction open:
db.begin()
db.insert({"name": "Grace", "team": "code"})
try:
    db.commit()
except OSError:
    db.rollback()  # Or retry db.commit() after addressing the failure.
```

### Atomic file replacement and recovery guarantees

1. Every persistence operation (autocommit or `commit()`) serializes the **complete** database into a uniquely named temporary file in the **same directory** as the target JSON file. The temporary file is flushed and `os.fsync()` is called before `os.replace()` atomically swaps the pathname. On POSIX, the containing directory is also synced on a best-effort basis after replacement.
2. If serialization, flushing, `fsync` or replacement fails **before** the replacement succeeds, the previous committed JSON file remains unchanged. Ordinary failures clean up the temporary file; an unsuccessful `commit()` retains the in-memory transaction and its rollback snapshot. Autocommit mutations update in-memory records/indexes only after persistence succeeds.
3. After a process crash **before** replacement, the previous committed JSON remains authoritative. A hard crash can leave an orphan file named like `.records.json.<random>.tmp`; reopening ignores these files and loads the last committed primary JSON. Orphan files may be inspected and removed manually. The database does **not** treat an uncommitted temporary file as recovered data.
4. If the primary JSON is corrupt or has incompatible metadata, opening raises `ValueError` **without overwriting the file or silently substituting a temporary file**. Recovery from corruption of the primary file requires an external backup; there is no write-ahead log, redundant copy or automatic media-corruption repair.

**Limitations:** The atomic-replacement guarantee depends on the operating system and filesystem providing atomic same-directory `os.replace`. `fsync` of the parent directory is best-effort where supported; durability after sudden power loss depends on the filesystem and storage hardware. A failure reported *after* an externally completed replacement cannot generally be rolled back on disk. The implementation has no file locks, multi-process coordination, transaction nesting, savepoints, automatic context-manager commit/rollback, or protection against concurrent writers. Keep backups for important data; this library is not a substitute for a production transactional database.
