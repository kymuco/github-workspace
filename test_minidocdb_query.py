"""Query Engine tests for MiniDocDB stage 2; storage tests remain unchanged."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from minidocdb import MiniDocDB


class MiniDocDBQueryTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.path = Path(self.tempdir.name) / "records.json"
        self.db = MiniDocDB(self.path)

    def populate(self):
        self.db.insert({"name": "Ada", "group": "math", "score": 10, "note": "Logic"})
        self.db.insert({"name": "Grace", "group": "code", "score": 5, "note": "Compiler"})
        self.db.insert({"name": "Alan", "group": "math", "score": 10, "note": "Computing"})
        self.db.insert({"name": "Edsger", "group": "code", "score": 2})

    def test_empty_database_and_no_file_creation(self):
        self.assertEqual(self.db.find(), [])
        self.assertEqual(self.db.find(filters={}), [])
        self.assertEqual(self.db.find(sort_by="score"), [])
        self.assertEqual(self.db.search("any"), [])
        self.assertFalse(self.path.exists())

    def test_find_default_and_empty_filters_keep_insertion_order(self):
        self.populate()
        self.assertEqual(self.db.find(), self.db.all())
        self.assertEqual(self.db.find({}), self.db.all())

    def test_find_one_and_multiple_equality_filters(self):
        self.populate()
        self.assertEqual([d["name"] for d in self.db.find({"group": "math"})],
                         ["Ada", "Alan"])
        self.assertEqual(self.db.find({"group": "math", "score": 10}),
                         [self.db.get(1), self.db.get(3)])
        self.assertEqual(self.db.find({"group": "code", "score": 10}), [])

    def test_missing_filter_field_does_not_match_null(self):
        self.db.insert({"name": "missing"})
        self.db.insert({"name": "null", "value": None})
        self.assertEqual(self.db.find({"value": None}), [{"name": "null", "value": None}])
        self.assertEqual(self.db.find({"unknown": None}), [])

    def test_boolean_is_not_equal_to_integer(self):
        self.db.insert({"flag": True})
        self.db.insert({"flag": 1})
        self.db.insert({"flag": 1.0})
        self.assertEqual(self.db.find({"flag": True}), [{"flag": True}])
        self.assertEqual(self.db.find({"flag": 1}), [{"flag": 1}, {"flag": 1.0}])

    def test_nested_equality_and_json_semantics(self):
        self.db.insert({"profile": {"active": True, "tags": [1, "x"]}})
        self.db.insert({"profile": {"active": 1, "tags": [1, "x"]}})
        self.assertEqual(self.db.find({"profile": {"active": True, "tags": [1, "x"]}}),
                         [{"profile": {"active": True, "tags": [1, "x"]}}])

    def test_filter_input_copied_and_not_modified(self):
        self.db.insert({"meta": {"tags": [1]}})
        filters = {"meta": {"tags": [1]}}
        self.assertEqual(len(self.db.find(filters)), 1)
        self.assertEqual(filters, {"meta": {"tags": [1]}})

    def test_sort_ascending_and_descending(self):
        self.populate()
        self.assertEqual([d["name"] for d in self.db.find(sort_by="score")],
                         ["Edsger", "Grace", "Ada", "Alan"])
        self.assertEqual([d["name"] for d in self.db.find(sort_by="score", descending=True)],
                         ["Ada", "Alan", "Grace", "Edsger"])

    def test_sort_is_stable_for_equal_values(self):
        self.db.insert({"rank": 1, "name": "first"})
        self.db.insert({"rank": 1, "name": "second"})
        self.db.insert({"rank": 1, "name": "third"})
        for descending in (False, True):
            self.assertEqual([d["name"] for d in self.db.find(sort_by="rank", descending=descending)],
                             ["first", "second", "third"])

    def test_missing_sort_fields_are_last_both_directions(self):
        self.db.insert({"name": "missing-first"})
        self.db.insert({"name": "b", "score": 2})
        self.db.insert({"name": "missing-second"})
        self.db.insert({"name": "a", "score": 1})
        self.assertEqual([d["name"] for d in self.db.find(sort_by="score")],
                         ["a", "b", "missing-first", "missing-second"])
        self.assertEqual([d["name"] for d in self.db.find(sort_by="score", descending=True)],
                         ["b", "a", "missing-first", "missing-second"])

    def test_sort_numeric_int_and_float(self):
        self.db.insert({"value": 1.5})
        self.db.insert({"value": -2})
        self.db.insert({"value": 1})
        self.assertEqual([d["value"] for d in self.db.find(sort_by="value")], [-2, 1, 1.5])

    def test_sort_strings_and_booleans(self):
        self.db.insert({"name": "z", "enabled": True})
        self.db.insert({"name": "a", "enabled": False})
        self.assertEqual([d["name"] for d in self.db.find(sort_by="name")], ["a", "z"])
        self.assertEqual([d["name"] for d in self.db.find(sort_by="enabled")], ["a", "z"])

    def test_mixed_sort_types_raise_type_error(self):
        self.db.insert({"value": 1})
        self.db.insert({"value": "2"})
        with self.assertRaisesRegex(TypeError, "mixed"):
            self.db.find(sort_by="value")
        with self.assertRaisesRegex(TypeError, "mixed"):
            self.db.find(sort_by="value", descending=True)

    def test_mixed_boolean_numeric_sort_rejected(self):
        self.db.insert({"value": True})
        self.db.insert({"value": 1})
        with self.assertRaises(TypeError):
            self.db.find(sort_by="value")

    def test_unsupported_sort_values_rejected(self):
        for index, value in enumerate((None, [], {})):
            with self.subTest(value=value):
                db = MiniDocDB(Path(self.tempdir.name) / ("sort_case_" + str(index) + ".json"))
                db.insert({"value": value})
                with self.assertRaises(TypeError):
                    db.find(sort_by="value")

    def test_sort_only_missing_fields_preserves_order(self):
        self.db.insert({"a": 1})
        self.db.insert({"a": 2})
        self.assertEqual(self.db.find(sort_by="missing", descending=True), self.db.all())

    def test_offset_and_limit(self):
        self.populate()
        self.assertEqual([d["name"] for d in self.db.find(offset=1, limit=2)],
                         ["Grace", "Alan"])
        self.assertEqual(self.db.find(limit=0), [])
        self.assertEqual(self.db.find(offset=99), [])
        self.assertEqual([d["name"] for d in self.db.find(offset=3)], ["Edsger"])

    def test_combined_filter_sort_descending_and_pagination(self):
        self.db.insert({"group": "a", "score": 3})
        self.db.insert({"group": "b", "score": 100})
        self.db.insert({"group": "a", "score": 1})
        self.db.insert({"group": "a", "score": 2})
        self.db.insert({"group": "a", "score": 4})
        self.assertEqual(self.db.find({"group": "a"}, sort_by="score",
                                      descending=True, limit=2, offset=1),
                         [{"group": "a", "score": 3}, {"group": "a", "score": 2}])

    def test_find_invalid_filters(self):
        for filters in ([], 3, "x", {1: "a"}, {"x": object()}):
            with self.subTest(filters=repr(filters)), self.assertRaises(TypeError):
                self.db.find(filters)
        with self.assertRaises(ValueError):
            self.db.find({"x": float("nan")})

    def test_find_invalid_sort_options(self):
        for invalid in (3, [], True):
            with self.subTest(value=invalid), self.assertRaises(TypeError):
                self.db.find(sort_by=invalid)
        with self.assertRaises(ValueError):
            self.db.find(sort_by="")
        for invalid in (0, "true", None):
            with self.subTest(value=invalid), self.assertRaises(TypeError):
                self.db.find(descending=invalid)

    def test_find_invalid_pagination(self):
        for invalid in (True, 1.0, "1"):
            with self.subTest(value=invalid):
                with self.assertRaises(TypeError):
                    self.db.find(limit=invalid)
                with self.assertRaises(TypeError):
                    self.db.find(offset=invalid)
        for invalid in (-1, -5):
            with self.subTest(value=invalid):
                with self.assertRaises(ValueError):
                    self.db.find(limit=invalid)
                with self.assertRaises(ValueError):
                    self.db.find(offset=invalid)

    def test_search_default_all_top_level_string_fields(self):
        self.populate()
        self.assertEqual([d["name"] for d in self.db.search("CO")], ["Grace", "Alan", "Edsger"])
        self.assertEqual([d["name"] for d in self.db.search("ADA")], ["Ada"])
        self.assertEqual(self.db.search("nonexistent"), [])

    def test_search_selected_fields(self):
        self.populate()
        self.assertEqual([d["name"] for d in self.db.search("math", fields=["group"])],
                         ["Ada", "Alan"])
        self.assertEqual(self.db.search("math", fields=["name"]), [])
        self.assertEqual(self.db.search("math", fields=["unknown"]), [])
        self.assertEqual([d["name"] for d in self.db.search("logic", fields=("note",))],
                         ["Ada"])

    def test_search_ignores_nested_and_nonstring_values(self):
        self.db.insert({"title": "one", "nested": {"description": "secret"}, "value": 123})
        self.db.insert({"title": "two", "tags": ["secret"]})
        self.assertEqual(self.db.search("secret"), [])
        self.assertEqual(self.db.search("123"), [])
        self.assertEqual(self.db.search("one", fields=["nested", "title"]),
                         [{"title": "one", "nested": {"description": "secret"}, "value": 123}])

    def test_search_unicode_casefold(self):
        self.db.insert({"title": "Straße"})
        self.db.insert({"title": "STRASSE"})
        self.assertEqual(len(self.db.search("strasse")), 2)

    def test_search_empty_fields_matches_none(self):
        self.db.insert({"title": "hello"})
        self.assertEqual(self.db.search("hello", fields=[]), [])
        self.assertEqual(len(self.db.search("hello", fields=["title", "title"])), 1)

    def test_search_invalid_text(self):
        for invalid in (None, 0, True, [], {}):
            with self.subTest(value=invalid), self.assertRaises(TypeError):
                self.db.search(invalid)
        with self.assertRaises(ValueError):
            self.db.search("")

    def test_search_invalid_fields(self):
        for invalid in ("name", {"name"}, 1, True, {"name": 1}):
            with self.subTest(value=invalid), self.assertRaises(TypeError):
                self.db.search("x", fields=invalid)
        for invalid in (["ok", 1], [None], [True]):
            with self.subTest(value=invalid), self.assertRaises(TypeError):
                self.db.search("x", fields=invalid)
        with self.assertRaises(ValueError):
            self.db.search("x", fields=[""])

    def test_queries_return_detached_copies(self):
        self.db.insert({"title": "find me", "nested": {"items": [1]}})
        found = self.db.find({"title": "find me"})
        found[0]["nested"]["items"].append(2)
        found[0]["title"] = "changed"
        searched = self.db.search("find")
        searched[0]["nested"]["items"].clear()
        self.assertEqual(self.db.get(1), {"title": "find me", "nested": {"items": [1]}})

    def test_queries_do_not_change_file(self):
        self.populate()
        before = self.path.read_bytes()
        self.db.find({"group": "math"}, sort_by="score", limit=1)
        self.db.search("ada")
        self.assertEqual(self.path.read_bytes(), before)

    def test_query_results_follow_crud_and_reopen(self):
        first = self.db.insert({"name": "old", "score": 2})
        second = self.db.insert({"name": "remove", "score": 1})
        self.assertTrue(self.db.update(first, {"name": "new", "score": 3}))
        self.assertTrue(self.db.delete(second))
        reopened = MiniDocDB(self.path)
        self.assertEqual(reopened.find({"score": 3}), [{"name": "new", "score": 3}])
        self.assertEqual(reopened.search("new"), [{"name": "new", "score": 3}])
        self.assertEqual(reopened.all(), [{"name": "new", "score": 3}])
        self.assertEqual(reopened.insert({"name": "last"}), 3)

    def test_query_order_after_update_and_delete(self):
        self.populate()
        self.assertTrue(self.db.update(2, {"name": "Grace-new", "group": "code", "score": 5}))
        self.assertTrue(self.db.delete(3))
        self.db.insert({"name": "New", "group": "code", "score": 0})
        self.assertEqual([d["name"] for d in self.db.find()],
                         ["Ada", "Grace-new", "Edsger", "New"])
        self.assertEqual([d["name"] for d in self.db.search("new")], ["Grace-new", "New"])


if __name__ == "__main__":
    unittest.main()
