"""Regression tests for MiniDocDB stage 1: JSON storage and CRUD."""

import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from minidocdb import MiniDocDB


class MiniDocDBTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.path = Path(self.tempdir.name) / "store.json"
        self.db = MiniDocDB(self.path)

    def test_empty_database_does_not_create_file(self):
        self.assertEqual(self.db.all(), [])
        self.assertFalse(self.path.exists())

    def test_insert_get_and_all(self):
        first = self.db.insert({"name": "first", "tags": ["x"]})
        second = self.db.insert({"name": "second"})
        self.assertEqual((first, second), (1, 2))
        self.assertEqual(self.db.get(first), {"name": "first", "tags": ["x"]})
        self.assertEqual(self.db.all(), [{"name": "first", "tags": ["x"]}, {"name": "second"}])
        self.assertTrue(self.path.is_file())

    def test_update_replaces_not_merges(self):
        doc_id = self.db.insert({"old": 1, "keep": True})
        self.assertTrue(self.db.update(doc_id, {"new": [2, 3]}))
        self.assertEqual(self.db.get(doc_id), {"new": [2, 3]})

    def test_delete_and_missing_operations(self):
        first = self.db.insert({"a": 1})
        second = self.db.insert({"b": 2})
        self.assertTrue(self.db.delete(first))
        self.assertIsNone(self.db.get(first))
        self.assertFalse(self.db.delete(first))
        self.assertFalse(self.db.update(first, {"new": True}))
        self.assertFalse(self.db.delete(100))
        self.assertIsNone(self.db.get(100))
        self.assertEqual(self.db.get(second), {"b": 2})

    def test_reopen_persists_crud(self):
        first = self.db.insert({"text": "Привет", "nested": {"x": [1, None, False]}})
        second = self.db.insert({"remove": True})
        self.assertTrue(self.db.update(first, {"text": "изменено"}))
        self.assertTrue(self.db.delete(second))
        reopened = MiniDocDB(self.path)
        self.assertEqual(reopened.get(first), {"text": "изменено"})
        self.assertIsNone(reopened.get(second))
        self.assertEqual(reopened.all(), [{"text": "изменено"}])
        self.assertEqual(reopened.insert({"third": True}), 3)
        self.assertEqual(MiniDocDB(self.path).get(3), {"third": True})

    def test_ids_never_reused_across_restarts(self):
        self.assertEqual(self.db.insert({}), 1)
        self.assertTrue(self.db.delete(1))
        self.assertEqual(MiniDocDB(self.path).insert({}), 2)
        self.assertEqual(MiniDocDB(self.path).insert({}), 3)

    def test_returns_are_detached_from_internal_state(self):
        source = {"nested": {"list": [1, {"deep": "original"}]}}
        doc_id = self.db.insert(source)
        source["nested"]["list"][1]["deep"] = "mutated input"
        self.assertEqual(self.db.get(doc_id)["nested"]["list"][1]["deep"], "original")
        fetched = self.db.get(doc_id)
        fetched["nested"]["list"].append(99)
        all_docs = self.db.all()
        all_docs[0]["nested"]["list"].clear()
        self.assertEqual(self.db.get(doc_id), {"nested": {"list": [1, {"deep": "original"}]}})
        self.assertEqual(MiniDocDB(self.path).get(doc_id), self.db.get(doc_id))

    def test_update_input_detached(self):
        doc_id = self.db.insert({"a": 1})
        replacement = {"b": [1, 2]}
        self.assertTrue(self.db.update(doc_id, replacement))
        replacement["b"].append(3)
        self.assertEqual(self.db.get(doc_id), {"b": [1, 2]})

    def test_invalid_document_types(self):
        for invalid in (None, [], "text", 3, True, (1, 2)):
            with self.subTest(value=invalid), self.assertRaises(TypeError):
                self.db.insert(invalid)
        self.assertEqual(self.db.all(), [])
        self.assertFalse(self.path.exists())

    def test_invalid_nested_json_values(self):
        for invalid in ({"x": object()}, {"x": {1, 2}}, {"x": (1, 2)},
                        {"x": {1: "bad"}}, {1: "bad"}):
            with self.subTest(value=str(invalid)), self.assertRaises(TypeError):
                self.db.insert(invalid)
        self.assertFalse(self.path.exists())

    def test_nonfinite_numbers_rejected(self):
        for number in (math.nan, math.inf, -math.inf):
            with self.subTest(number=number), self.assertRaises(ValueError):
                self.db.insert({"number": number})
        self.assertFalse(self.path.exists())

    def test_cyclic_documents_rejected(self):
        nested = []
        nested.append(nested)
        with self.assertRaisesRegex(ValueError, "circular"):
            self.db.insert({"cyclic": nested})
        doc = {}
        doc["self"] = doc
        with self.assertRaisesRegex(ValueError, "circular"):
            self.db.insert(doc)
        self.assertFalse(self.path.exists())

    def test_invalid_id_types(self):
        self.db.insert({"a": 1})
        for invalid in (True, False, 1.0, "1", None, [1]):
            with self.subTest(id=invalid):
                with self.assertRaises(TypeError):
                    self.db.get(invalid)
                with self.assertRaises(TypeError):
                    self.db.update(invalid, {})
                with self.assertRaises(TypeError):
                    self.db.delete(invalid)

    def test_nonpositive_ids_rejected(self):
        for invalid in (0, -1, -10):
            with self.subTest(id=invalid):
                with self.assertRaises(ValueError):
                    self.db.get(invalid)
                with self.assertRaises(ValueError):
                    self.db.update(invalid, {})
                with self.assertRaises(ValueError):
                    self.db.delete(invalid)

    def test_update_validates_document_even_for_missing_id(self):
        with self.assertRaises(TypeError):
            self.db.update(99, ["bad"])
        self.assertFalse(self.path.exists())

    def test_corrupt_json_file_preserved(self):
        raw = '{"version": 1, "next_id": 2, "documents": {'
        self.path.write_text(raw, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "invalid MiniDocDB storage file"):
            MiniDocDB(self.path)
        self.assertEqual(self.path.read_text(encoding="utf-8"), raw)

    def test_invalid_storage_schema_preserved(self):
        for raw in ('[]', '{}', '{"version": 99, "next_id": 1, "documents": {}}',
                    '{"version": 1, "next_id": 1, "documents": {"1": {}}}',
                    '{"version": 1, "next_id": true, "documents": {}}',
                    '{"version": 1, "next_id": 2, "documents": {"01": {}}}'):
            with self.subTest(raw=raw):
                self.path.write_text(raw, encoding="utf-8")
                with self.assertRaises(ValueError):
                    MiniDocDB(self.path)
                self.assertEqual(self.path.read_text(encoding="utf-8"), raw)

    def test_duplicate_json_keys_rejected(self):
        raw = '{"version":1,"version":1,"next_id":1,"documents":{}}'
        self.path.write_text(raw, encoding="utf-8")
        with self.assertRaises(ValueError):
            MiniDocDB(self.path)
        self.assertEqual(self.path.read_text(encoding="utf-8"), raw)

    def test_nonfinite_json_file_rejected(self):
        raw = '{"version":1,"next_id":2,"documents":{"1":{"a":NaN}}}'
        self.path.write_text(raw, encoding="utf-8")
        with self.assertRaises(ValueError):
            MiniDocDB(self.path)
        self.assertEqual(self.path.read_text(encoding="utf-8"), raw)

    def test_json_file_is_readable(self):
        self.db.insert({"a": [1, 2, 3]})
        state = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(state["version"], 1)
        self.assertEqual(state["next_id"], 2)
        self.assertEqual(state["documents"], {"1": {"a": [1, 2, 3]}})

    def test_path_validation(self):
        for invalid in (None, 1, b"bytes"):
            with self.subTest(path=invalid), self.assertRaises(TypeError):
                MiniDocDB(invalid)
        with self.assertRaises(ValueError):
            MiniDocDB("")

    def test_no_file_change_for_missing_mutations(self):
        self.db.insert({"a": 1})
        before = self.path.read_bytes()
        self.assertFalse(self.db.delete(100))
        self.assertFalse(self.db.update(100, {"b": 2}))
        self.assertEqual(self.path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
