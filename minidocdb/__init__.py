"""A minimal, persistent JSON document store with no external dependencies."""

import json
import math
import os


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


class MiniDocDB:
    """Store JSON-compatible dictionaries under persistent positive integer IDs.

    Every successful mutation writes the entire database to *path*. Queries
    return detached copies. This initial stage does not provide transactions,
    atomic file replacement, concurrent writers, queries or indexes.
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
        try:
            with open(path, "r", encoding="utf-8") as file:
                state = json.load(file, object_pairs_hook=_unique_keys,
                                  parse_constant=_reject_constant)
        except FileNotFoundError:
            return
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise ValueError("invalid MiniDocDB storage file") from exc

        try:
            if type(state) is not dict or set(state) != {"version", "next_id", "documents"}:
                raise ValueError("unexpected storage structure")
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

    @staticmethod
    def _validate_id(doc_id):
        if type(doc_id) is not int:
            raise TypeError("document ID must be an integer")
        if doc_id < 1:
            raise ValueError("document ID must be positive")

    def _save(self, records, next_id):
        state = {
            "version": _FORMAT_VERSION,
            "next_id": next_id,
            "documents": {str(doc_id): document for doc_id, document in records.items()},
        }
        with open(self.path, "w", encoding="utf-8") as file:
            json.dump(state, file, ensure_ascii=False, allow_nan=False, indent=2)
            file.write("\n")

    def insert(self, document):
        """Insert a document, persist it and return a never-reused integer ID."""
        copy = _clone_document(document)
        doc_id = self._next_id
        records = dict(self._documents)
        records[doc_id] = copy
        self._save(records, doc_id + 1)
        self._documents = records
        self._next_id = doc_id + 1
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
        self._documents = records
        return True

    def all(self):
        """Return independent copies of all documents in insertion order."""
        return [_clone_document(doc) for doc in self._documents.values()]
