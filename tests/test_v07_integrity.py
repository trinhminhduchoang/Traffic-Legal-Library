import sqlite3
import tempfile
import unittest
from pathlib import Path

from core.topic_classifier import classify_units
from database.db_manager import Database


class ContextClassificationTests(unittest.TestCase):
    def setUp(self):
        self.topics = [
            {"id": 1, "name": "Red-light violations"},
            {"id": 2, "name": "Wrong-way driving"},
            {"id": 3, "name": "Traffic signals and signs"},
        ]

    def test_article_context_is_inherited_by_point(self):
        units = [
            {"unit_type": "article", "article": "Điều 11", "heading": "Chấp hành báo hiệu đường bộ",
             "content": "Điều 11. Chấp hành báo hiệu đường bộ"},
            {"unit_type": "clause", "article": "Điều 11", "clause": "4", "heading": "",
             "content": "4. Tín hiệu đèn giao thông có ba màu; người tham gia giao thông phải chấp hành:"},
            {"unit_type": "point", "article": "Điều 11", "clause": "4", "point": "c", "heading": "",
             "content": "c) Tín hiệu đèn màu đỏ là cấm đi."},
        ]
        classified = classify_units(units, self.topics)
        self.assertIn(1, classified[2]["topics"])
        self.assertEqual(classified[2]["classification_context"], "parent_context")
        self.assertEqual(classified[2]["legal_role"], "Prohibition")
        self.assertEqual(classified[2]["legal_role_source"], "direct")

    def test_context_is_not_duplicated_from_article_heading(self):
        units = [
            {"unit_type": "article", "article": "Điều 1", "heading": "Quy tắc chung",
             "content": "Điều 1. Quy tắc chung"},
            {"unit_type": "clause", "article": "Điều 1", "clause": "1", "content": "1. Người tham gia giao thông phải chấp hành."},
        ]
        classified = classify_units(units, self.topics)
        self.assertEqual(classified[1]["classification_context_text"], "Điều 1. Quy tắc chung")

    def test_real_wrong_way_phrase_is_detected(self):
        units = [{"content": "Người điều khiển xe đi ngược chiều trên đường một chiều.", "unit_type": "article"}]
        result = classify_units(units, self.topics)
        self.assertIn(2, result[0]["topics"])

    def test_oncoming_vehicle_avoidance_is_not_wrong_way(self):
        units = [{"content": "Người lái xe phải giảm tốc độ khi tránh xe đi ngược chiều.", "unit_type": "article"}]
        result = classify_units(units, self.topics)
        self.assertNotIn(2, result[0]["topics"])

    def test_yielding_to_oncoming_vehicle_is_not_wrong_way(self):
        examples = [
            "Khi chuyển hướng, người lái xe phải nhường đường cho xe đi ngược chiều.",
            "Hai xe đi ngược chiều tránh nhau, người điều khiển phương tiện phải giảm tốc độ.",
            "Phải nhường đường cho xe đi ngược chiều tại nơi đường hẹp.",
            "Không gây cản trở người, phương tiện đi ngược chiều khi qua cầu phao.",
        ]
        for content in examples:
            with self.subTest(content=content):
                result = classify_units([{"content": content, "unit_type": "article"}], self.topics)
                self.assertNotIn(2, result[0]["topics"])


class VerificationIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.temp.name) / "library.db")
        self.document_id = self.db.add_document({"title": "Văn bản thử nghiệm", "number": "01/2026"},
                                                "source.pdf", ["Nội dung PDF trang 1"])
        self.topic_id = next(row["id"] for row in self.db.topics() if row["name"] == "Red-light violations")
        self.db.insert_units(self.document_id, [{
            "chapter": "Chương I", "article": "Điều 1", "clause": "1", "point": "a",
            "heading": "Quy tắc", "content": "Tín hiệu đèn màu đỏ là cấm đi.",
            "page": 1, "unit_type": "point", "topics": [self.topic_id],
            "amendment_notes": [{"reference": "8", "text": "Khoản này được sửa đổi, bổ sung theo văn bản X."}],
        }])
        self.unit_id = self.db.topic_review_items("pending")[0]["unit_id"]

    def tearDown(self):
        self.temp.cleanup()

    def test_rejected_link_is_excluded_from_topic_results(self):
        self.assertEqual(len(self.db.topic_units(self.topic_id)), 1)
        self.db.set_topic_review(self.unit_id, self.topic_id, "rejected", "Không phù hợp chủ đề")
        self.assertEqual(len(self.db.topic_units(self.topic_id)), 0)
        self.assertEqual(self.db.topic_review_items("rejected")[0]["reviewer_note"], "Không phù hợp chủ đề")

    def test_verified_link_keeps_audit_metadata(self):
        self.db.set_topic_review(self.unit_id, self.topic_id, "verified", "Đã đối chiếu trang 1")
        item = self.db.topic_review_items("verified")[0]
        self.assertEqual(item["status"], "verified")
        self.assertEqual(item["reviewer_note"], "Đã đối chiếu trang 1")
        self.assertTrue(item["reviewed_at"])

    def test_manual_link_is_verified(self):
        another_topic = next(row["id"] for row in self.db.topics() if row["name"] == "Traffic signals and signs")
        self.db.add_verified_topic_link(self.unit_id, another_topic, "Người dùng đã đối chiếu")
        item = next(row for row in self.db.topic_review_items("verified") if row["topic_id"] == another_topic)
        self.assertEqual(item["source"], "manual")

    def test_amendment_record_starts_pending_and_needs_source(self):
        item = self.db.amendment_review_items("pending")[0]
        self.assertEqual(item["note_text"], "Khoản này được sửa đổi, bổ sung theo văn bản X.")
        with self.assertRaises(ValueError):
            self.db.set_amendment_review(item["id"], "verified", "")
        self.db.set_amendment_review(item["id"], "verified", "Luật X, khoản 2 Điều 3")
        self.assertEqual(self.db.amendment_review_items("verified")[0]["source_reference"], "Luật X, khoản 2 Điều 3")

    def test_amendment_effective_date_is_validated(self):
        item = self.db.amendment_review_items("pending")[0]
        with self.assertRaises(ValueError):
            self.db.set_amendment_review(item["id"], "pending", effective_date="01/07/2026")

    def test_document_status_requires_source(self):
        with self.assertRaises(ValueError):
            self.db.set_document_legal_status(self.document_id, "in_force", "")
        self.db.set_document_legal_status(self.document_id, "in_force", "CSDL văn bản pháp luật, văn bản X", "2026-11-20")
        doc = self.db.document_review_items()[0]
        self.assertEqual(doc["legal_status"], "in_force")
        self.assertEqual(doc["status_source"], "CSDL văn bản pháp luật, văn bản X")

    def test_document_review_date_is_validated(self):
        with self.assertRaises(ValueError):
            self.db.set_document_legal_status(self.document_id, "unknown", "", "20-11-2026")

    def test_unlinked_amendment_note_is_preserved(self):
        count = self.db.insert_unlinked_amendment_notes(self.document_id, [
            {"reference": "99", "text": "Điều này được bãi bỏ theo văn bản Y."}
        ])
        self.assertEqual(count, 1)
        items = self.db.amendment_review_items("pending")
        self.assertTrue(any(row["footnote_reference"] == "99" and row["article"] is None for row in items))


class MigrationSafetyTests(unittest.TestCase):
    def test_v061_database_migrates_without_marking_old_links_verified(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "v061.db"
            con = sqlite3.connect(path)
            con.executescript("""
                CREATE TABLE documents(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT NOT NULL,document_number TEXT DEFAULT '',issuing_body TEXT DEFAULT '',issue_date TEXT DEFAULT '',effective_date TEXT DEFAULT '',pdf_path TEXT NOT NULL,imported_at TEXT DEFAULT CURRENT_TIMESTAMP,status TEXT DEFAULT 'active');
                CREATE TABLE pages(id INTEGER PRIMARY KEY AUTOINCREMENT,document_id INTEGER NOT NULL REFERENCES documents(id),page_number INTEGER NOT NULL,content TEXT NOT NULL DEFAULT '',UNIQUE(document_id,page_number));
                CREATE TABLE legal_units(id INTEGER PRIMARY KEY AUTOINCREMENT,document_id INTEGER NOT NULL REFERENCES documents(id),chapter TEXT DEFAULT '',article TEXT DEFAULT '',clause TEXT DEFAULT '',point TEXT DEFAULT '',heading TEXT DEFAULT '',content TEXT NOT NULL,start_page INTEGER DEFAULT 1,end_page INTEGER DEFAULT 1,unit_type TEXT DEFAULT 'article',footnote_refs TEXT DEFAULT '[]',amendment_notes TEXT DEFAULT '[]',amendment_status TEXT DEFAULT 'none',legal_role TEXT DEFAULT 'General rule / review');
                CREATE TABLE topics(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT UNIQUE NOT NULL,description TEXT DEFAULT '');
                CREATE TABLE unit_topics(legal_unit_id INTEGER NOT NULL REFERENCES legal_units(id),topic_id INTEGER NOT NULL REFERENCES topics(id),source TEXT DEFAULT 'automatic',PRIMARY KEY(legal_unit_id,topic_id));
                INSERT INTO documents(title,pdf_path) VALUES('Văn bản cũ','x.pdf');
                INSERT INTO legal_units(document_id,article,content) VALUES(1,'Điều 1','Nội dung');
                INSERT INTO topics(name,description) VALUES('Red-light violations','');
                INSERT INTO unit_topics(legal_unit_id,topic_id,source) VALUES(1,1,'automatic');
            """)
            con.commit()
            con.close()
            db = Database(path)
            pending = db.topic_review_items("pending")
            self.assertEqual(len(pending), 1)
            self.assertEqual(pending[0]["status"], "suggested")
            self.assertEqual(db.documents()[0]["legal_status"], "unknown")
            self.assertEqual(len(db.amendment_review_items("all")), 0)


if __name__ == "__main__":
    unittest.main()
