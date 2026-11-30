import sqlite3
import tempfile
import unittest
from pathlib import Path

from database.db_manager import Database


class ReleaseMaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db_path = self.root / "library.db"
        self.db = Database(self.db_path)

    def tearDown(self):
        self.temp.cleanup()

    def test_integrity_report_is_clean_for_new_database(self):
        report = self.db.integrity_report()
        self.assertEqual(report["integrity"], ["ok"])
        self.assertEqual(report["foreign_key_issues"], [])
        self.assertEqual(report["counts"]["documents"], 0)

    def test_integrity_report_flags_missing_pdf_source(self):
        did = self.db.add_document({"title": "Văn bản thử nghiệm"}, self.root / "missing.pdf", ["Nội dung trang"])
        report = self.db.integrity_report()
        self.assertEqual(len(report["missing_sources"]), 1)
        self.assertEqual(report["missing_sources"][0]["id"], did)

    def test_backup_contains_consistent_database_snapshot(self):
        source_pdf = self.root / "source.pdf"
        source_pdf.write_bytes(b"dummy source marker")
        self.db.add_document({"title": "Văn bản thử nghiệm", "number": "01/2026"}, source_pdf, ["Nội dung trang 1"])
        backup = self.db.backup_to(self.root / "backup.db")
        self.assertTrue(backup.is_file())
        con = sqlite3.connect(str(backup))
        try:
            self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(con.execute("SELECT COUNT(*) FROM documents").fetchone()[0], 1)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM pages").fetchone()[0], 1)
        finally:
            con.close()

    def test_backup_refuses_to_overwrite_existing_file(self):
        target = self.root / "existing.db"
        target.write_bytes(b"keep this file")
        with self.assertRaises(FileExistsError):
            self.db.backup_to(target)
        self.assertEqual(target.read_bytes(), b"keep this file")

    def test_backup_cannot_overwrite_live_database(self):
        with self.assertRaises(ValueError):
            self.db.backup_to(self.db_path)

    def test_search_index_can_be_rebuilt_without_touching_source_text(self):
        did = self.db.add_document({"title": "Văn bản thử nghiệm"}, "source.pdf", ["đèn đỏ"])
        self.db.insert_units(did, [{
            "chapter": "", "article": "Điều 1", "clause": "", "point": "",
            "heading": "Tín hiệu", "content": "Đèn đỏ là tín hiệu cấm đi.",
            "page": 1, "end_page": 1, "unit_type": "article", "topics": [],
        }])
        before = self.db.get_unit(1)["content"]
        result = self.db.rebuild_search_index()
        after = self.db.get_unit(1)["content"]
        self.assertEqual(before, after)
        if result["available"]:
            self.assertEqual(result["units"], 1)
            self.assertEqual(result["pages"], 1)
            self.assertTrue(self.db.search_advanced("den do"))

    def test_find_document_by_normalized_path(self):
        source = self.root / "source.pdf"
        source.write_bytes(b"source")
        did = self.db.add_document({"title": "Văn bản thử nghiệm"}, source, ["Nội dung"])
        result = self.db.find_document_by_path(source.parent / "." / source.name)
        self.assertEqual(result["id"], did)

    def test_removing_document_from_library_keeps_pdf_file(self):
        source = self.root / "keep-source.pdf"
        source.write_bytes(b"keep this source")
        did = self.db.add_document({"title": "Văn bản cần gỡ"}, source, ["Nội dung"])
        topic_id = self.db.topics()[0]["id"]
        self.db.insert_units(did, [{
            "chapter": "", "article": "Điều 1", "clause": "", "point": "",
            "heading": "", "content": "Nội dung", "page": 1, "topics": [topic_id],
        }])

        self.assertEqual(self.db.delete_document(did), 1)
        self.assertTrue(source.is_file())
        self.assertEqual(self.db.counts()["documents"], 0)
        self.assertEqual(self.db.counts()["pages"], 0)
        self.assertEqual(self.db.counts()["units"], 0)
        with self.db.session() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM unit_topics").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
