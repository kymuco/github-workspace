"""Stage 3 regression tests for persistent, consistent equality indexes."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import minidocdb
from minidocdb import MiniDocDB


class MiniDocDBIndexTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.path = Path(self.tempdir.name) / "db.json"
        self.db = MiniDocDB(self.path)

    def test_create_list_and_drop_index(self):
        self.assertEqual(self.db.list_indexes(), [])
        self.assertTrue(self.db.create_index("category"))
        self.assertEqual(self.db.list_indexes(), ["category"])
        self.assertFalse(self.db.create_index("category"))
        self.assertTrue(self.db.create_index("score"))
        self.assertEqual(self.db.list_indexes(), ["category", "score"])
        self.assertTrue(self.db.drop_index("category"))
        self.assertEqual(self.db.list_indexes(), ["score"])
        self.assertFalse(self.db.drop_index("category"))
        self.assertTrue(self.db.drop_index("score"))
        self.assertEqual(self.db.list_indexes(), [])

    def test_empty_index_persists_across_reopen(self):
        self.assertTrue(self.db.create_index("name"))
        self.assertEqual(self.db.find({"name": "x"}), [])
        self.assertEqual(MiniDocDB(self.path).list_indexes(), ["name"])
        self.assertTrue(self.db.drop_index("name"))
        self.assertEqual(MiniDocDB(self.path).list_indexes(), [])

    def test_list_indexes_returns_detached_list(self):
        self.db.create_index("a")
        names = self.db.list_indexes()
        names.append("b")
        names.clear()
        self.assertEqual(self.db.list_indexes(), ["a"])

    def test_duplicate_index_changes_nothing_on_disk(self):
        self.db.create_index("x")
        before = self.path.read_bytes()
        self.assertFalse(self.db.create_index("x"))
        self.assertFalse(self.db.drop_index("missing"))
        self.assertEqual(self.path.read_bytes(), before)

    def test_index_field_validation(self):
        for value in (None, 0, True, [], {}, ("name",)):
            with self.subTest(value=value):
                with self.assertRaises(TypeError):
                    self.db.create_index(value)
                with self.assertRaises(TypeError):
                    self.db.drop_index(value)
        with self.assertRaises(ValueError):
            self.db.create_index("")
        with self.assertRaises(ValueError):
            self.db.drop_index("")
        self.assertFalse(self.path.exists())

    def test_index_matches_duplicate_values_in_insertion_order(self):
        for name, value in (("a", "x"), ("b", "y"), ("c", "x"), ("d", "x")):
            self.db.insert({"name": name, "value": value})
        expected = self.db.find({"value": "x"})
        self.db.create_index("value")
        self.assertEqual(self.db.find({"value": "x"}), expected)
        self.assertEqual([d["name"] for d in expected], ["a", "c", "d"])

    def test_missing_fields_do_not_match_null(self):
        self.db.insert({"name": "missing"})
        self.db.insert({"name": "null", "value": None})
        self.db.create_index("value")
        self.assertEqual(self.db.find({"value": None}), [{"name": "null", "value": None}])
        self.assertEqual(self.db.find({"value": "missing"}), [])

    def test_numeric_bool_and_string_index_keys_are_distinct(self):
        for value in (True, 1, 1.0, False, 0, 0.0, "1", None):
            self.db.insert({"value": value})
        baseline = {repr(value): self.db.find({"value": value})
                    for value in (True, 1, 1.0, False, 0, 0.0, "1", None)}
        self.db.create_index("value")
        for value in (True, 1, 1.0, False, 0, 0.0, "1", None):
            with self.subTest(value=value):
                self.assertEqual(self.db.find({"value": value}), baseline[repr(value)])
        self.assertEqual(len(self.db.find({"value": True})), 1)
        self.assertEqual(len(self.db.find({"value": 1})), 2)
        self.assertEqual(len(self.db.find({"value": 0})), 2)
        self.assertEqual(len(self.db.find({"value": "1"})), 1)

    def test_large_integer_and_float_do_not_false_match(self):
        big = 2**70 + 1
        self.db.insert({"value": big})
        self.db.insert({"value": float(big)})
        baseline = self.db.find({"value": big})
        self.db.create_index("value")
        self.assertEqual(self.db.find({"value": big}), baseline)
        self.assertEqual(len(self.db.find({"value": big})), 1)

    def test_complex_values_use_scan_fallback_without_false_results(self):
        documents = [
            {"value": [1, {"active": True}]},
            {"value": [1.0, {"active": 1}]},
            {"value": {"b": 2, "a": [3, None]}},
            {"value": {"a": [3.0, None], "b": 2.0}},
            {"value": []},
            {"value": {}},
        ]
        for document in documents:
            self.db.insert(document)
        values = [document["value"] for document in documents]
        baseline = [self.db.find({"value": value}) for value in values]
        self.db.create_index("value")
        for value, expected in zip(values, baseline):
            with self.subTest(value=value):
                self.assertEqual(self.db.find({"value": value}), expected)
        self.assertEqual(self.db.find({"value": [1, {"active": False}]}), [])

    def test_index_and_unindexed_filters_intersect_correctly(self):
        for item in (
            {"category": "a", "score": 2, "meta": [1]},
            {"category": "a", "score": 3, "meta": [2]},
            {"category": "b", "score": 2, "meta": [1]},
            {"category": "a", "score": 2, "meta": [2]},
        ):
            self.db.insert(item)
        queries = [
            {"category": "a", "score": 2},
            {"category": "a", "meta": [1]},
            {"category": "a", "score": 2, "meta": [2]},
            {"category": "b", "score": 3},
            {"score": 2, "meta": [1]},
            {"category": "missing", "score": 2},
        ]
        baseline = [self.db.find(query) for query in queries]
        self.db.create_index("category")
        self.db.create_index("score")
        for query, expected in zip(queries, baseline):
            with self.subTest(query=query):
                self.assertEqual(self.db.find(query), expected)

    def test_index_preserves_sort_pagination_and_stable_ties(self):
        for doc in (
            {"team": "x", "score": 2, "name": "a"},
            {"team": "x", "score": 1, "name": "b"},
            {"team": "y", "score": 10, "name": "c"},
            {"team": "x", "score": 2, "name": "d"},
            {"team": "x", "name": "missing"},
        ):
            self.db.insert(doc)
        options = dict(filters={"team": "x"}, sort_by="score", descending=True,
                       offset=1, limit=3)
        baseline = self.db.find(**options)
        self.db.create_index("team")
        self.assertEqual(self.db.find(**options), baseline)
        self.assertEqual([doc["name"] for doc in baseline], ["d", "b", "missing"])

    def test_index_insert_update_delete_and_replace_field(self):
        self.db.create_index("group")
        first = self.db.insert({"group": "a", "name": "first"})
        second = self.db.insert({"group": "a", "name": "second"})
        self.assertEqual(len(self.db.find({"group": "a"})), 2)
        self.assertTrue(self.db.update(first, {"group": "b", "name": "first"}))
        self.assertEqual(self.db.find({"group": "a"}), [self.db.get(second)])
        self.assertEqual(self.db.find({"group": "b"}), [self.db.get(first)])
        self.assertTrue(self.db.update(first, {"name": "no-group"}))
        self.assertEqual(self.db.find({"group": "b"}), [])
        self.assertTrue(self.db.delete(second))
        self.assertEqual(self.db.find({"group": "a"}), [])
        self.assertEqual(self.db.all(), [{"name": "no-group"}])

    def test_update_adds_previously_missing_index_field(self):
        doc_id = self.db.insert({"name": "first"})
        self.db.create_index("value")
        self.assertTrue(self.db.update(doc_id, {"value": 0}))
        self.assertEqual(self.db.find({"value": 0}), [{"value": 0}])

    def test_update_changes_complex_and_scalar_index_keys(self):
        doc_id = self.db.insert({"value": [1]})
        self.db.create_index("value")
        self.assertTrue(self.db.update(doc_id, {"value": "a"}))
        self.assertEqual(self.db.find({"value": [1]}), [])
        self.assertEqual(self.db.find({"value": "a"}), [{"value": "a"}])
        self.assertTrue(self.db.update(doc_id, {"value": {"nested": 1}}))
        self.assertEqual(self.db.find({"value": "a"}), [])
        self.assertEqual(self.db.find({"value": {"nested": 1}}),
                         [{"value": {"nested": 1}}])

    def test_reopen_rebuilds_index_and_tracks_new_changes(self):
        self.db.create_index("value")
        self.db.create_index("other")
        first = self.db.insert({"value": "x"})
        second = self.db.insert({"value": "x"})
        reopened = MiniDocDB(self.path)
        self.assertEqual(reopened.list_indexes(), ["value", "other"])
        self.assertEqual(len(reopened.find({"value": "x"})), 2)
        self.assertTrue(reopened.update(first, {"value": "y"}))
        self.assertTrue(reopened.delete(second))
        self.assertEqual(reopened.find({"value": "x"}), [])
        self.assertEqual(MiniDocDB(self.path).find({"value": "y"}), [{"value": "y"}])

    def test_old_storage_file_without_indexes_is_compatible(self):
        legacy = {"version": 1, "next_id": 3,
                  "documents": {"1": {"category": "a"}, "2": {"category": "b"}}}
        self.path.write_text(json.dumps(legacy), encoding="utf-8")
        reopened = MiniDocDB(self.path)
        self.assertEqual(reopened.list_indexes(), [])
        self.assertTrue(reopened.create_index("category"))
        self.assertEqual(MiniDocDB(self.path).find({"category": "a"}),
                         [{"category": "a"}])

    def test_indexes_are_saved_as_metadata(self):
        self.db.create_index("value")
        self.db.create_index("other")
        self.db.insert({"value": 3})
        state = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(state["indexes"], ["value", "other"])
        self.assertEqual(state["version"], 1)
        self.assertEqual(state["documents"], {"1": {"value": 3}})

    def test_invalid_index_metadata_rejected_without_overwrite(self):
        invalid = (None, "value", {}, [""], [3], [True], ["x", "x"], ["x", None])
        for index_fields in invalid:
            raw = json.dumps({"version": 1, "next_id": 1, "documents": {},
                              "indexes": index_fields})
            with self.subTest(index_fields=index_fields):
                self.path.write_text(raw, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "invalid MiniDocDB storage file"):
                    MiniDocDB(self.path)
                self.assertEqual(self.path.read_text(encoding="utf-8"), raw)

    def test_failed_insert_keeps_index_consistent(self):
        self.db.create_index("value")
        self.db.insert({"value": "a"})
        with patch.object(self.db, "_save", side_effect=OSError("simulated write failure")):
            with self.assertRaises(OSError):
                self.db.insert({"value": "b"})
        self.assertEqual(self.db.find({"value": "b"}), [])
        self.assertEqual(self.db.find({"value": "a"}), [{"value": "a"}])
        self.assertEqual(self.db.insert({"value": "b"}), 2)

    def test_failed_update_and_delete_keep_index_consistent(self):
        self.db.create_index("value")
        doc_id = self.db.insert({"value": "old"})
        with patch.object(self.db, "_save", side_effect=OSError("simulated write failure")):
            with self.assertRaises(OSError):
                self.db.update(doc_id, {"value": "new"})
            with self.assertRaises(OSError):
                self.db.delete(doc_id)
        self.assertEqual(self.db.find({"value": "old"}), [{"value": "old"}])
        self.assertEqual(self.db.find({"value": "new"}), [])
        self.assertEqual(self.db.get(doc_id), {"value": "old"})

    def test_failed_create_and_drop_keep_definitions_consistent(self):
        self.db.create_index("value")
        with patch.object(self.db, "_save", side_effect=OSError("simulated write failure")):
            with self.assertRaises(OSError):
                self.db.create_index("new")
            with self.assertRaises(OSError):
                self.db.drop_index("value")
        self.assertEqual(self.db.list_indexes(), ["value"])
        self.assertEqual(MiniDocDB(self.path).list_indexes(), ["value"])

    def test_index_really_reduces_equality_checks(self):
        for i in range(100):
            self.db.insert({"value": i, "name": str(i)})
        original = minidocdb._json_values_equal
        with patch("minidocdb._json_values_equal", wraps=original) as comparisons:
            self.assertEqual(self.db.find({"value": 70}), [{"value": 70, "name": "70"}])
            self.assertGreaterEqual(comparisons.call_count, 100)
        self.db.create_index("value")
        with patch("minidocdb._json_values_equal", wraps=original) as comparisons:
            self.assertEqual(self.db.find({"value": 70}), [{"value": 70, "name": "70"}])
            self.assertLess(comparisons.call_count, 5)

    def test_drop_index_restores_scan_with_identical_results(self):
        for i in range(8):
            self.db.insert({"group": i % 2, "rank": i})
        baseline = self.db.find({"group": 1}, sort_by="rank", descending=True)
        self.db.create_index("group")
        self.assertEqual(self.db.find({"group": 1}, sort_by="rank", descending=True), baseline)
        self.db.drop_index("group")
        self.assertEqual(self.db.find({"group": 1}, sort_by="rank", descending=True), baseline)

    def test_search_and_all_unaffected_by_index(self):
        self.db.insert({"title": "Alpha", "nested": {"x": [1]}})
        self.db.insert({"title": "Beta"})
        baseline_all = self.db.all()
        baseline_search = self.db.search("A")
        self.db.create_index("title")
        self.assertEqual(self.db.all(), baseline_all)
        self.assertEqual(self.db.search("A"), baseline_search)
        result = self.db.find({"title": "Alpha"})
        result[0]["nested"]["x"].append(2)
        self.assertEqual(self.db.get(1), baseline_all[0])

    def test_external_storage_order_is_preserved_when_indexed(self):
        state = {"version": 1, "next_id": 4,
                 "documents": {"3": {"value": "x", "name": "third"},
                               "1": {"value": "x", "name": "first"},
                               "2": {"value": "x", "name": "second"}},
                 "indexes": ["value"]}
        self.path.write_text(json.dumps(state), encoding="utf-8")
        reopened = MiniDocDB(self.path)
        self.assertEqual([d["name"] for d in reopened.find({"value": "x"})],
                         ["third", "first", "second"])

    def test_index_after_delete_and_reinsert_has_no_stale_ids(self):
        self.db.create_index("value")
        first = self.db.insert({"value": "x"})
        self.assertTrue(self.db.delete(first))
        second = self.db.insert({"value": "x"})
        self.assertNotEqual(first, second)
        self.assertEqual(self.db.find({"value": "x"}), [{"value": "x"}])
        self.assertEqual(MiniDocDB(self.path).find({"value": "x"}), [{"value": "x"}])

    def test_queries_with_no_filters_still_return_all_documents(self):
        self.db.insert({"a": 1})
        self.db.insert({"a": 2})
        self.db.create_index("a")
        self.assertEqual(self.db.find(), self.db.all())
        self.assertEqual(self.db.find({}), self.db.all())


if __name__ == "__main__":
    unittest.main()
