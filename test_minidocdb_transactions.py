"""Stage 4 regression tests for transaction staging and crash-safe file replacement."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from minidocdb import MiniDocDB


class MiniDocDBTransactionTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.path = Path(self.tempdir.name) / "records.json"
        self.db = MiniDocDB(self.path)

    def temp_files(self):
        return list(self.path.parent.glob("." + self.path.name + ".*.tmp"))

    def test_inactive_commit_and_rollback_raise(self):
        with self.assertRaisesRegex(RuntimeError, "no active"):
            self.db.commit()
        with self.assertRaisesRegex(RuntimeError, "no active"):
            self.db.rollback()
        self.assertFalse(self.path.exists())

    def test_nested_begin_rejected_without_losing_transaction(self):
        self.db.begin()
        self.db.insert({"x": 1})
        with self.assertRaisesRegex(RuntimeError, "already active"):
            self.db.begin()
        self.assertEqual(self.db.find({"x": 1}), [{"x": 1}])
        self.db.rollback()
        self.assertEqual(self.db.all(), [])

    def test_commit_persists_staged_crud(self):
        first = self.db.insert({"name": "old"})
        second = self.db.insert({"name": "delete"})
        before = self.path.read_bytes()
        self.db.begin()
        self.assertTrue(self.db.update(first, {"name": "new"}))
        self.assertTrue(self.db.delete(second))
        third = self.db.insert({"name": "third"})
        self.assertEqual(third, 3)
        self.assertEqual(self.db.all(), [{"name": "new"}, {"name": "third"}])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(MiniDocDB(self.path).get(first), {"name": "old"})
        self.assertEqual(MiniDocDB(self.path).get(second), {"name": "delete"})
        self.assertIsNone(MiniDocDB(self.path).get(third))
        self.db.commit()
        reopened = MiniDocDB(self.path)
        self.assertEqual(reopened.all(), [{"name": "new"}, {"name": "third"}])
        self.assertIsNone(reopened.get(second))
        self.assertEqual(reopened.insert({"name": "fourth"}), 4)

    def test_commit_on_new_database_creates_file_only_at_commit(self):
        self.db.begin()
        self.assertEqual(self.db.insert({"x": 1}), 1)
        self.assertFalse(self.path.exists())
        self.db.commit()
        self.assertTrue(self.path.is_file())
        self.assertEqual(MiniDocDB(self.path).get(1), {"x": 1})

    def test_rollback_new_database_restores_unused_id(self):
        self.db.begin()
        self.assertEqual(self.db.insert({"x": 1}), 1)
        self.db.rollback()
        self.assertFalse(self.path.exists())
        self.assertEqual(self.db.all(), [])
        self.assertEqual(self.db.insert({"x": 2}), 1)

    def test_rollback_restores_document_id_order_and_indexes(self):
        self.db.create_index("team")
        first = self.db.insert({"team": "a", "name": "first"})
        second = self.db.insert({"team": "b", "name": "second"})
        baseline = self.path.read_bytes()
        self.db.begin()
        self.assertTrue(self.db.update(first, {"team": "b", "name": "updated"}))
        self.assertTrue(self.db.delete(second))
        third = self.db.insert({"team": "b", "name": "third"})
        self.assertEqual(third, 3)
        self.db.create_index("name")
        self.db.drop_index("team")
        self.assertEqual(self.db.list_indexes(), ["name"])
        self.db.rollback()
        self.assertEqual(self.path.read_bytes(), baseline)
        self.assertEqual(self.db.list_indexes(), ["team"])
        self.assertEqual(self.db.get(first), {"team": "a", "name": "first"})
        self.assertEqual(self.db.get(second), {"team": "b", "name": "second"})
        self.assertEqual(self.db.find({"team": "b"}), [self.db.get(second)])
        self.assertEqual(self.db.all(), [self.db.get(first), self.db.get(second)])
        self.assertEqual(self.db.insert({"team": "a", "name": "third"}), 3)
        self.assertEqual([d["name"] for d in self.db.find({"team": "a"})],
                         ["first", "third"])

    def test_rollback_restores_index_definitions_from_empty_store(self):
        self.db.begin()
        self.db.create_index("new")
        self.db.insert({"new": 1})
        self.assertEqual(self.db.list_indexes(), ["new"])
        self.assertFalse(self.path.exists())
        self.db.rollback()
        self.assertEqual(self.db.list_indexes(), [])
        self.assertEqual(self.db.find({"new": 1}), [])
        self.assertFalse(self.path.exists())

    def test_staged_index_changes_visible_but_not_persisted(self):
        self.db.create_index("old")
        self.db.insert({"old": "x", "new": "y"})
        self.db.begin()
        self.db.drop_index("old")
        self.db.create_index("new")
        self.db.insert({"new": "y"})
        self.assertEqual(self.db.list_indexes(), ["new"])
        self.assertEqual(len(self.db.find({"new": "y"})), 2)
        self.assertEqual(MiniDocDB(self.path).list_indexes(), ["old"])
        self.assertEqual(len(MiniDocDB(self.path).find({"new": "y"})), 1)
        self.db.commit()
        reopened = MiniDocDB(self.path)
        self.assertEqual(reopened.list_indexes(), ["new"])
        self.assertEqual(len(reopened.find({"new": "y"})), 2)

    def test_staged_queries_and_search_see_current_data(self):
        self.db.insert({"name": "old", "score": 1})
        self.db.begin()
        self.db.update(1, {"name": "new", "score": 2})
        self.db.insert({"name": "another", "score": 3})
        self.assertEqual([d["name"] for d in self.db.find(sort_by="score", descending=True)],
                         ["another", "new"])
        self.assertEqual(self.db.search("NEW"), [{"name": "new", "score": 2}])
        self.assertEqual(MiniDocDB(self.path).search("new"), [])
        self.db.rollback()
        self.assertEqual(self.db.search("new"), [])
        self.assertEqual(self.db.find(), [{"name": "old", "score": 1}])

    def test_deferred_writes_never_call_persist_until_commit(self):
        self.db.create_index("group")
        self.db.insert({"group": "x"})
        self.db.begin()
        with patch.object(self.db, "_persist", side_effect=AssertionError("unexpected disk write")):
            self.db.insert({"group": "y"})
            self.db.update(1, {"group": "z"})
            self.db.delete(2)
            self.db.create_index("extra")
            self.db.drop_index("group")
            self.assertEqual(self.db.find({"group": "z"}), [{"group": "z"}])
        self.db.rollback()
        self.assertEqual(self.db.list_indexes(), ["group"])
        self.assertEqual(self.db.find({"group": "x"}), [{"group": "x"}])

    def test_commit_with_no_mutations_is_allowed(self):
        self.db.insert({"x": 1})
        self.db.begin()
        self.db.commit()
        self.assertEqual(MiniDocDB(self.path).get(1), {"x": 1})
        with self.assertRaises(RuntimeError):
            self.db.rollback()

    def test_sequential_transactions_and_autocommit(self):
        self.db.begin()
        self.db.insert({"v": 1})
        self.db.commit()
        self.db.begin()
        self.db.update(1, {"v": 2})
        self.db.rollback()
        self.assertEqual(self.db.get(1), {"v": 1})
        self.db.update(1, {"v": 3})
        self.assertEqual(MiniDocDB(self.path).get(1), {"v": 3})
        self.db.begin()
        self.db.delete(1)
        self.db.commit()
        self.assertEqual(MiniDocDB(self.path).all(), [])

    def test_failed_commit_replace_retains_staged_state_and_snapshot(self):
        self.db.create_index("value")
        self.db.insert({"value": "old"})
        original = self.path.read_bytes()
        self.db.begin()
        self.db.update(1, {"value": "new"})
        self.db.insert({"value": "new"})
        with patch("minidocdb.os.replace", side_effect=OSError("replace failed")):
            with self.assertRaisesRegex(OSError, "replace failed"):
                self.db.commit()
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(self.db.find({"value": "new"}),
                         [{"value": "new"}, {"value": "new"}])
        self.assertEqual(self.temp_files(), [])
        with self.assertRaisesRegex(RuntimeError, "already active"):
            self.db.begin()
        self.db.rollback()
        self.assertEqual(self.db.find({"value": "old"}), [{"value": "old"}])
        self.assertEqual(self.db.find({"value": "new"}), [])
        self.assertEqual(self.db.list_indexes(), ["value"])
        self.assertEqual(self.db.insert({"value": "third"}), 2)

    def test_failed_commit_can_be_retried(self):
        self.db.insert({"x": 1})
        self.db.begin()
        self.db.update(1, {"x": 2})
        with patch("minidocdb.os.replace", side_effect=OSError("transient")):
            with self.assertRaises(OSError):
                self.db.commit()
        self.assertEqual(MiniDocDB(self.path).get(1), {"x": 1})
        self.db.commit()
        self.assertEqual(MiniDocDB(self.path).get(1), {"x": 2})
        with self.assertRaises(RuntimeError):
            self.db.commit()

    def test_failed_commit_fsync_keeps_old_file(self):
        self.db.insert({"x": 1})
        before = self.path.read_bytes()
        self.db.begin()
        self.db.insert({"x": 2})
        with patch("minidocdb.os.fsync", side_effect=OSError("fsync failed")):
            with self.assertRaisesRegex(OSError, "fsync failed"):
                self.db.commit()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.temp_files(), [])
        self.db.rollback()
        self.assertEqual(self.db.all(), [{"x": 1}])

    def test_failed_commit_json_dump_keeps_old_file(self):
        self.db.insert({"x": 1})
        before = self.path.read_bytes()
        self.db.begin()
        self.db.insert({"x": 2})
        with patch("minidocdb.json.dump", side_effect=OSError("disk full")):
            with self.assertRaisesRegex(OSError, "disk full"):
                self.db.commit()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.temp_files(), [])
        self.db.rollback()
        self.assertEqual(self.db.all(), [{"x": 1}])

    def test_failed_commit_mkstemp_retains_transaction(self):
        self.db.insert({"x": 1})
        before = self.path.read_bytes()
        self.db.begin()
        self.db.insert({"x": 2})
        with patch("minidocdb.tempfile.mkstemp", side_effect=PermissionError("no space")):
            with self.assertRaises(PermissionError):
                self.db.commit()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.db.all(), [{"x": 1}, {"x": 2}])
        self.db.rollback()
        self.assertEqual(self.db.all(), [{"x": 1}])

    def test_failed_autocommit_insert_keeps_file_and_id(self):
        self.db.create_index("x")
        self.db.insert({"x": "a"})
        before = self.path.read_bytes()
        with patch("minidocdb.os.replace", side_effect=OSError("fail")):
            with self.assertRaises(OSError):
                self.db.insert({"x": "b"})
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.temp_files(), [])
        self.assertEqual(self.db.find({"x": "b"}), [])
        self.assertEqual(self.db.insert({"x": "b"}), 2)

    def test_failed_autocommit_update_delete_and_index_changes(self):
        self.db.create_index("x")
        self.db.insert({"x": "a"})
        before = self.path.read_bytes()
        with patch("minidocdb.os.replace", side_effect=OSError("fail")):
            with self.assertRaises(OSError):
                self.db.update(1, {"x": "b"})
            with self.assertRaises(OSError):
                self.db.delete(1)
            with self.assertRaises(OSError):
                self.db.create_index("y")
            with self.assertRaises(OSError):
                self.db.drop_index("x")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.temp_files(), [])
        self.assertEqual(self.db.get(1), {"x": "a"})
        self.assertEqual(self.db.find({"x": "a"}), [{"x": "a"}])
        self.assertEqual(self.db.list_indexes(), ["x"])

    def test_failed_initial_write_leaves_no_partial_file(self):
        with patch("minidocdb.os.replace", side_effect=OSError("fail")):
            with self.assertRaises(OSError):
                self.db.insert({"a": 1})
        self.assertFalse(self.path.exists())
        self.assertEqual(self.temp_files(), [])
        self.assertEqual(self.db.all(), [])
        self.assertEqual(self.db.insert({"a": 1}), 1)

    def test_atomic_replacement_fsyncs_before_replace(self):
        self.db.insert({"value": "old"})
        original = self.path.read_bytes()
        real_replace = os.replace
        real_fsync = os.fsync
        events = []

        def fsync_spy(fd):
            events.append("fsync")
            return real_fsync(fd)

        def replace_spy(src, dst):
            events.append("replace")
            self.assertTrue(Path(src).is_file())
            self.assertEqual(Path(src).parent, self.path.parent)
            self.assertEqual(Path(dst), self.path)
            self.assertEqual(self.path.read_bytes(), original)
            return real_replace(src, dst)

        with patch("minidocdb.os.fsync", side_effect=fsync_spy), \
             patch("minidocdb.os.replace", side_effect=replace_spy):
            self.db.update(1, {"value": "new"})
        self.assertLess(events.index("fsync"), events.index("replace"))
        self.assertEqual(MiniDocDB(self.path).get(1), {"value": "new"})
        self.assertEqual(self.temp_files(), [])

    def test_atomic_write_replaces_existing_file_not_truncates(self):
        self.db.insert({"value": "old"})
        before = self.path.read_bytes()
        self.db.update(1, {"value": "new"})
        after = self.path.read_bytes()
        self.assertNotEqual(before, after)
        self.assertEqual(json.loads(after)["documents"]["1"], {"value": "new"})
        self.assertEqual(self.temp_files(), [])

    def test_interrupted_temp_file_is_ignored_when_reopening(self):
        self.db.insert({"safe": True})
        before = self.path.read_bytes()
        orphan = self.path.parent / ("." + self.path.name + ".abandoned.tmp")
        orphan.write_text('{"version":1,"documents":', encoding="utf-8")
        reopened = MiniDocDB(self.path)
        self.assertEqual(reopened.all(), [{"safe": True}])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertTrue(orphan.exists())

    def test_corrupt_primary_file_never_recovered_from_untrusted_temp(self):
        raw = '{"version":1,"documents":'
        self.path.write_text(raw, encoding="utf-8")
        orphan = self.path.parent / ("." + self.path.name + ".abandoned.tmp")
        orphan.write_text('{"version":1,"next_id":1,"documents":{}}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "invalid MiniDocDB storage file"):
            MiniDocDB(self.path)
        self.assertEqual(self.path.read_text(encoding="utf-8"), raw)
        self.assertTrue(orphan.exists())

    def test_invalid_document_inside_transaction_does_not_break_commit(self):
        self.db.begin()
        self.db.insert({"valid": True})
        with self.assertRaises(TypeError):
            self.db.insert({"bad": object()})
        with self.assertRaises(TypeError):
            self.db.update(1, {"bad": {1: "bad"}})
        self.db.commit()
        self.assertEqual(MiniDocDB(self.path).all(), [{"valid": True}])

    def test_invalid_transaction_does_not_mutate_file(self):
        self.db.insert({"x": 1})
        original = self.path.read_bytes()
        self.db.begin()
        with self.assertRaises(TypeError):
            self.db.delete(True)
        with self.assertRaises(ValueError):
            self.db.create_index("")
        self.assertEqual(self.path.read_bytes(), original)
        self.db.rollback()
        self.assertEqual(self.path.read_bytes(), original)

    def test_missing_mutations_inside_transaction_return_false(self):
        self.db.begin()
        self.assertFalse(self.db.delete(100))
        self.assertFalse(self.db.update(100, {"x": 1}))
        self.assertFalse(self.db.drop_index("missing"))
        self.db.commit()
        self.assertEqual(self.db.all(), [])
        self.assertEqual(self.db.list_indexes(), [])

    def test_returned_documents_detached_during_transaction(self):
        self.db.begin()
        source = {"nested": {"items": [1]}}
        doc_id = self.db.insert(source)
        source["nested"]["items"].append(2)
        found = self.db.find({"nested": {"items": [1]}})
        found[0]["nested"]["items"].append(3)
        self.assertEqual(self.db.get(doc_id), {"nested": {"items": [1]}})
        self.db.commit()
        self.assertEqual(MiniDocDB(self.path).get(doc_id), {"nested": {"items": [1]}})

    def test_commit_persists_index_rebuild_for_mixed_keys(self):
        self.db.begin()
        self.db.create_index("value")
        self.db.insert({"value": True})
        self.db.insert({"value": 1})
        self.db.insert({"value": [1, 2]})
        self.db.commit()
        reopened = MiniDocDB(self.path)
        self.assertEqual(len(reopened.find({"value": True})), 1)
        self.assertEqual(len(reopened.find({"value": 1})), 1)
        self.assertEqual(len(reopened.find({"value": [1, 2]})), 1)
        self.assertEqual(reopened.list_indexes(), ["value"])

    def test_rollback_then_begin_again_and_commit(self):
        self.db.begin()
        self.db.insert({"x": 1})
        self.db.rollback()
        self.db.begin()
        self.db.insert({"x": 2})
        self.db.commit()
        self.assertEqual(MiniDocDB(self.path).get(1), {"x": 2})

    def test_commit_then_new_transaction_rollback_preserves_commit(self):
        self.db.begin()
        self.db.insert({"x": 1})
        self.db.commit()
        self.db.begin()
        self.db.update(1, {"x": 2})
        self.db.rollback()
        self.assertEqual(self.db.get(1), {"x": 1})
        self.assertEqual(MiniDocDB(self.path).get(1), {"x": 1})

    def test_read_only_queries_never_write_to_disk(self):
        self.db.insert({"name": "Alice"})
        before = self.path.read_bytes()
        self.db.begin()
        self.assertEqual(self.db.all(), [{"name": "Alice"}])
        self.assertEqual(self.db.get(1), {"name": "Alice"})
        self.assertEqual(self.db.find({"name": "Alice"}), [{"name": "Alice"}])
        self.assertEqual(self.db.search("ali"), [{"name": "Alice"}])
        self.assertEqual(self.path.read_bytes(), before)
        self.db.rollback()
        self.assertEqual(self.path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
