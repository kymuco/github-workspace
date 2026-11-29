# GitHub Workspace

## MiniDocDB — Storage Engine (stage 1 of 4)

`minidocdb` is a standard-library-only Python package providing a small, persistent JSON document store. This stage implements CRUD and file-backed storage. It does **not** implement queries, indexes, transactions, concurrency control, or crash-safe atomic replacement; those are reserved for later stages.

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

`test_minidocdb.py` covers CRUD, full replacement, persistence, stable IDs, detached copies, invalid inputs and preservation of malformed storage files.
