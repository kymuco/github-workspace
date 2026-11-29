"""A minimal, persistent JSON document store with no external dependencies."""

import json
import math
import os
import tempfile


_FORMAT_VERSION = 1


def _clone_document(document):
    """Validate strict JSON compatibility and return an independent copy."""
    if type(document) is not dict:
        raise TypeError("document must be a dictionary")

    active = set()

    def check(value):
        if type(value) in (str, int, bool, type(None)):
            return
        if type(value) is float:
            if not math.isfinite(value):
                raise ValueError("document numbers must be finite")
            return
        if type(value) not in (dict, list):
            raise TypeError("document contains a non-JSON-compatible value")
        identity = id(value)
        if identity in active:
            raise ValueError("document contains a circular reference")
        active.add(identity)
        try:
            if type(value) is dict:
                for key, item in value.items():
                    if type(key) is not str:
                        raise TypeError("document keys must be strings")
                    check(item)
            else:
                for item in value:
                    check(item)
        finally:
            active.remove(identity)

    try:
        check(document)
        return json.loads(json.dumps(document, allow_nan=False))
    except RecursionError as exc:
        raise ValueError("document nesting is too deep") from exc


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError("non-finite JSON number: " + value)


def _json_values_equal(left, right):
    """JSON equality: booleans differ from numbers; nested values are compared."""
    if type(left) in (int, float) and type(right) in (int, float):
        return left == right
    if type(left) is not type(right):
        return False
    if type(left) is dict:
        return (left.keys() == right.keys()
                and all(_json_values_equal(left[key], right[key]) for key in left))
    if type(left) is list:
        return (len(left) == len(right)
                and all(_json_values_equal(a, b) for a, b in zip(left, right)))
    return left == right


def _index_key(value):
    """Hashable scalar equality key; complex JSON values use scan fallback.

    The numeric tag deliberately makes 1 and 1.0 equivalent, but keeps
    booleans distinct from numbers, matching _json_values_equal.
    """
    if value is None:
        return ("null",)
    if type(value) is bool:
        return ("boolean", value)
    if type(value) in (int, float):
        return ("number", value)
    if type(value) is str:
        return ("string", value)
    return None


class MiniDocDB:
    """Store JSON-compatible dictionaries under persistent positive integer IDs.

    Outside a transaction, every mutation atomically persists the database.
    Transactions stage changes in memory until commit(); rollback() restores
    the pre-transaction state. Queries return detached copies. Concurrent
    writers and cross-process transaction isolation are not supported.
    """

    def __init__(self, path):
        try:
            path = os.fspath(path)
        except TypeError as exc:
            raise TypeError("path must be a filesystem path") from exc
        if type(path) is not str:
            raise TypeError("path must be a text filesystem path")
        if not path:
            raise ValueError("path must not be empty")
        self.path = path
        self._documents = {}
        self._next_id = 1
        self._index_fields = []
        self._indexes = {}
        self._document_order = {}
        self._next_order = 0
        self._transaction_snapshot = None
        try:
            with open(path, "r", encoding="utf-8") as file:
                state = json.load(file, object_pairs_hook=_unique_keys,
                                  parse_constant=_reject_constant)
        except FileNotFoundError:
            return
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise ValueError("invalid MiniDocDB storage file") from exc

        try:
            if (type(state) is not dict or
                    set(state) not in ({"version", "next_id", "documents"},
                                       {"version", "next_id", "documents", "indexes"})):
                raise ValueError("unexpected storage structure")
            fields = state.get("indexes", [])
            if (type(fields) is not list or
                    any(type(field) is not str or not field for field in fields) or
                    len(set(fields)) != len(fields)):
                raise ValueError("invalid index definitions")
            if type(state["version"]) is not int or state["version"] != _FORMAT_VERSION:
                raise ValueError("unsupported storage version")
            next_id = state["next_id"]
            if type(next_id) is not int or next_id < 1:
                raise ValueError("invalid next ID")
            records = state["documents"]
            if type(records) is not dict:
                raise ValueError("invalid documents mapping")
            loaded = {}
            for key, document in records.items():
                if not key.isdecimal() or str(int(key)) != key:
                    raise ValueError("invalid document ID")
                doc_id = int(key)
                if doc_id < 1 or doc_id >= next_id:
                    raise ValueError("document ID outside allocated range")
                loaded[doc_id] = _clone_document(document)
        except (ValueError, TypeError, RecursionError) as exc:
            raise ValueError("invalid MiniDocDB storage file") from exc
        self._documents = loaded
        self._next_id = next_id
        self._index_fields = fields
        self._indexes = {field: self._build_index(field, loaded) for field in fields}
        self._document_order = {doc_id: position for position, doc_id in enumerate(loaded)}
        self._next_order = len(loaded)

    @staticmethod
    def _validate_id(doc_id):
        if type(doc_id) is not int:
            raise TypeError("document ID must be an integer")
        if doc_id < 1:
            raise ValueError("document ID must be positive")

    def begin(self):
        """Begin a transaction; nested transactions are not supported."""
        if self._transaction_snapshot is not None:
            raise RuntimeError("a transaction is already active")
        # Document values are already detached from callers and never mutated
        # in place by the public API. Snapshot the mapping and rebuild index
        # buckets on rollback, rather than aliasing mutable bucket sets.
        self._transaction_snapshot = (
            dict(self._documents), self._next_id, list(self._index_fields),
            dict(self._document_order), self._next_order,
        )

    def commit(self):
        """Atomically persist staged changes; retain transaction on failure."""
        if self._transaction_snapshot is None:
            raise RuntimeError("no active transaction")
        # A failed write before os.replace leaves the original file intact.
        # Keep both staged data and the snapshot so rollback or retry works.
        self._persist(self._documents, self._next_id, self._index_fields)
        self._transaction_snapshot = None

    def rollback(self):
        """Discard all staged document, ID, order and index changes."""
        if self._transaction_snapshot is None:
            raise RuntimeError("no active transaction")
        records, next_id, fields, order, next_order = self._transaction_snapshot
        self._documents = records
        self._next_id = next_id
        self._index_fields = fields
        self._indexes = {field: self._build_index(field, records) for field in fields}
        self._document_order = order
        self._next_order = next_order
        self._transaction_snapshot = None

    def _save(self, records, next_id, index_fields=None):
        """Autocommit outside a transaction; defer persistence inside one."""
        if self._transaction_snapshot is not None:
            return
        self._persist(records, next_id, index_fields)

    def _persist(self, records, next_id, index_fields=None):
        """Write and fsync a sibling temporary file, then atomically replace.

        All failures before replacement leave the old database untouched.
        The temporary file is removed on ordinary errors. An unexpected
        process termination may leave an ignored temporary file alongside
        the last committed database.
        """
        if index_fields is None:
            index_fields = self._index_fields
        state = {
            "version": _FORMAT_VERSION,
            "next_id": next_id,
            "documents": {str(doc_id): document for doc_id, document in records.items()},
            "indexes": list(index_fields),
        }
        directory = os.path.dirname(os.path.abspath(self.path))
        fd, temp_path = tempfile.mkstemp(
            prefix="." + os.path.basename(self.path) + ".",
            suffix=".tmp", dir=directory,
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                fd = -1  # fdopen now owns the descriptor
                json.dump(state, file, ensure_ascii=False, allow_nan=False, indent=2)
                file.write("\n")
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp_path, self.path)
        finally:
            if fd != -1:
                os.close(fd)
            try:
                os.unlink(temp_path)
            except FileNotFoundError:
                pass

        # On POSIX, syncing the directory helps make the new name durable.
        # Replacement has already succeeded, so do not report a failed
        # transaction after this point: a rollback cannot undo that replace.
        if os.name == "posix":
            try:
                dir_fd = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            except OSError:
                pass
            else:
                try:
                    os.fsync(dir_fd)
                except OSError:
                    pass  # best effort; not a post-replace commit failure
                finally:
                    try:
                        os.close(dir_fd)
                    except OSError:
                        pass  # replacement already committed

    @staticmethod
    def _build_index(field, records):
        buckets = {}
        for doc_id, document in records.items():
            if field in document:
                key = _index_key(document[field])
                if key is not None:
                    buckets.setdefault(key, set()).add(doc_id)
        return buckets

    def _index_add(self, doc_id, document):
        for field, buckets in self._indexes.items():
            if field in document:
                key = _index_key(document[field])
                if key is not None:
                    buckets.setdefault(key, set()).add(doc_id)

    def _index_remove(self, doc_id, document):
        for field, buckets in self._indexes.items():
            if field in document:
                key = _index_key(document[field])
                if key is not None:
                    bucket = buckets[key]
                    bucket.remove(doc_id)
                    if not bucket:
                        del buckets[key]

    @staticmethod
    def _validate_index_field(field):
        if type(field) is not str:
            raise TypeError("index field must be a string")
        if not field:
            raise ValueError("index field must not be empty")

    def create_index(self, field):
        """Persist an equality index definition; return False if it exists."""
        self._validate_index_field(field)
        if field in self._indexes:
            return False
        buckets = self._build_index(field, self._documents)
        fields = [*self._index_fields, field]
        self._save(self._documents, self._next_id, fields)
        self._index_fields = fields
        self._indexes[field] = buckets
        return True

    def drop_index(self, field):
        """Remove an equality index definition; return False if absent."""
        self._validate_index_field(field)
        if field not in self._indexes:
            return False
        fields = [name for name in self._index_fields if name != field]
        self._save(self._documents, self._next_id, fields)
        self._index_fields = fields
        del self._indexes[field]
        return True

    def list_indexes(self):
        """Return a detached list of indexed top-level field names."""
        return list(self._index_fields)

    def insert(self, document):
        """Insert a document, persist it and return a never-reused integer ID."""
        copy = _clone_document(document)
        doc_id = self._next_id
        records = dict(self._documents)
        records[doc_id] = copy
        self._save(records, doc_id + 1)
        self._documents = records
        self._next_id = doc_id + 1
        self._document_order[doc_id] = self._next_order
        self._next_order += 1
        self._index_add(doc_id, copy)
        return doc_id

    def get(self, doc_id):
        """Return an independent document copy, or None for a missing ID."""
        self._validate_id(doc_id)
        document = self._documents.get(doc_id)
        return None if document is None else _clone_document(document)

    def update(self, doc_id, document):
        """Replace an existing document completely; return False if absent."""
        self._validate_id(doc_id)
        copy = _clone_document(document)
        if doc_id not in self._documents:
            return False
        records = dict(self._documents)
        records[doc_id] = copy
        self._save(records, self._next_id)
        self._index_remove(doc_id, self._documents[doc_id])
        self._index_add(doc_id, copy)
        self._documents = records
        return True

    def delete(self, doc_id):
        """Remove a document and persist; return False if absent."""
        self._validate_id(doc_id)
        if doc_id not in self._documents:
            return False
        records = dict(self._documents)
        del records[doc_id]
        self._save(records, self._next_id)
        self._index_remove(doc_id, self._documents[doc_id])
        del self._document_order[doc_id]
        self._documents = records
        return True

    def all(self):
        """Return independent copies of all documents in insertion order."""
        return [_clone_document(doc) for doc in self._documents.values()]

    def find(self, filters=None, sort_by=None, descending=False, limit=None, offset=0):
        """Filter by top-level equality, stably sort, then paginate documents.

        Missing filter fields never match. Missing sort fields appear last in
        either direction. Present sort values must all be comparable and have
        the same kind: number, string or boolean. Queries return deep copies.
        """
        if filters is not None:
            filters = _clone_document(filters)
        if sort_by is not None:
            if type(sort_by) is not str:
                raise TypeError("sort_by must be a field name string or None")
            if not sort_by:
                raise ValueError("sort_by must not be empty")
        if type(descending) is not bool:
            raise TypeError("descending must be a boolean")
        if type(offset) is not int:
            raise TypeError("offset must be an integer")
        if offset < 0:
            raise ValueError("offset must be nonnegative")
        if limit is not None:
            if type(limit) is not int:
                raise TypeError("limit must be an integer or None")
            if limit < 0:
                raise ValueError("limit must be nonnegative")

        # Intersect applicable scalar equality indexes. Unsupported JSON
        # values (lists and objects) fall back to a scan; all candidates are
        # still checked with the original equality semantics below.
        candidate_ids = None
        if filters:
            for field, value in filters.items():
                if field in self._indexes:
                    key = _index_key(value)
                    if key is not None:
                        bucket = self._indexes[field].get(key, set())
                        if candidate_ids is None:
                            candidate_ids = set(bucket)
                        else:
                            candidate_ids.intersection_update(bucket)
                        if not candidate_ids:
                            break
        if candidate_ids is None:
            candidates = self._documents.values()
        else:
            # Only visit matching candidates; preserve the exact original
            # insertion order, even for externally reordered storage files.
            candidates = (self._documents[doc_id] for doc_id in
                          sorted(candidate_ids, key=self._document_order.__getitem__))
        documents = [document for document in candidates
                     if filters is None or all(
                         field in document and _json_values_equal(document[field], value)
                         for field, value in filters.items())]
        if sort_by is not None:
            present = [doc for doc in documents if sort_by in doc]
            missing = [doc for doc in documents if sort_by not in doc]

            def kind(value):
                if type(value) in (int, float):
                    return "number"
                if type(value) is str:
                    return "string"
                if type(value) is bool:
                    return "boolean"
                raise TypeError("sort values must be numbers, strings or booleans")

            if present:
                expected = kind(present[0][sort_by])
                if any(kind(doc[sort_by]) != expected for doc in present[1:]):
                    raise TypeError("mixed sort value types are not supported")
                present.sort(key=lambda doc: doc[sort_by], reverse=descending)
            documents = present + missing

        selected = documents[offset:] if limit is None else documents[offset:offset + limit]
        return [_clone_document(doc) for doc in selected]

    def search(self, text, fields=None):
        """Case-insensitive substring search over top-level string fields.

        fields=None scans all string-valued fields; [] scans none. Results
        retain insertion order and are detached from stored documents.
        """
        if type(text) is not str:
            raise TypeError("search text must be a string")
        if not text:
            raise ValueError("search text must not be empty")
        if fields is not None:
            if type(fields) not in (list, tuple):
                raise TypeError("fields must be a list or tuple of field names")
            for field in fields:
                if type(field) is not str:
                    raise TypeError("search field names must be strings")
                if not field:
                    raise ValueError("search field names must not be empty")

        needle = text.casefold()
        matches = []
        for document in self._documents.values():
            values = (document.values() if fields is None
                      else (document.get(field) for field in fields))
            if any(type(value) is str and needle in value.casefold()
                   for value in values):
                matches.append(_clone_document(document))
        return matches
