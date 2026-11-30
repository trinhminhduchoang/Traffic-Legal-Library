import tempfile
import unittest
from pathlib import Path
from database.db_manager import Database
from core.topic_classifier import classify_units

class VerificationTests(unittest.TestCase):
    def test_plain_language_role_descriptions_are_clearly_labeled(self):
        from gui.main_window import MainWindow

        self.assertIn("không được thực hiện", MainWindow.role_plain_vi("Prohibition"))
        self.assertIn("nguyên văn", MainWindow.role_plain_vi("General rule / review"))
        self.assertIn("chiều lưu thông", MainWindow.topic_description_vi("Wrong-way driving"))

    def test_verified_plain_language_summary_requires_source_and_reviewer(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Database(Path(folder) / "summaries.db")
            did = db.add_document({"title": "Văn bản thử"}, "summary.pdf", ["Nội dung"])
            db.insert_units(did, [{
                "chapter": "", "article": "Điều 11", "clause": "4", "point": "c",
                "heading": "", "content": "Nội dung quy định cấm", "page": 1,
                "unit_type": "point",
            }])
            unit_id = db.document_units(did)[0]["id"]
            with self.assertRaises(ValueError):
                db.set_legal_summary(unit_id, "Người lái xe không được đi qua đèn đỏ.", "verified")
            db.set_legal_summary(
                unit_id,
                "Người lái xe không được đi qua đèn đỏ.",
                "verified",
                "Nghị định 168/2024/NĐ-CP, Điều 11",
                "Ban biên tập",
                "Đã đối chiếu nguyên văn",
            )
            summary = db.legal_summary(unit_id)
            self.assertEqual(summary["status"], "verified")
            self.assertEqual(summary["reviewer_name"], "Ban biên tập")
            self.assertIn("Điều 11", summary["source_reference"])

    def test_child_inherits_article_context(self):
        topics = [{"id": 1, "name": "Red-light violations"}]
        units = [
            {"unit_type": "article", "chapter": "CHƯƠNG II", "article": "Điều 11", "clause": "", "heading": "Chấp hành báo hiệu đường bộ", "content": "Tín hiệu đèn màu đỏ là cấm đi."},
            {"unit_type": "clause", "chapter": "CHƯƠNG II", "article": "Điều 11", "clause": "4", "heading": "", "content": "Người tham gia giao thông phải chấp hành."},
            {"unit_type": "point", "chapter": "CHƯƠNG II", "article": "Điều 11", "clause": "4", "point": "c", "heading": "", "content": "Không được đi khi có tín hiệu này."},
        ]
        result = classify_units(units, topics)
        self.assertEqual(result[2]["topics"], [1])
        self.assertEqual(result[2]["classification_context"], "parent_context")

    def test_review_status_is_persisted(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Database(Path(folder) / "review.db")
            did = db.add_document({"title": "Văn bản thử"}, "sample.pdf", ["Nội dung"] )
            db.insert_units(did, [{"chapter":"", "article":"Điều 1", "clause":"", "point":"", "heading":"", "content":"Quy định", "page":1, "topics":[1]}])
            pending = db.topic_review_items("pending")
            self.assertEqual(len(pending), 1)
            self.assertEqual(db.set_topic_review(pending[0]["unit_id"], pending[0]["topic_id"], "verified", "Đã đối chiếu"), 1)
            self.assertEqual(len(db.topic_review_items("pending")), 0)
            verified = db.topic_review_items("verified")
            self.assertEqual(len(verified), 1)
            self.assertEqual(verified[0]["reviewer_note"], "Đã đối chiếu")

    def test_amendment_candidates_require_source_reference(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Database(Path(folder) / "amendments.db")
            did = db.add_document({"title": "Văn bản thử"}, "sample.pdf", ["Nội dung"])
            db.insert_units(did, [{"chapter":"", "article":"Điều 1", "clause":"", "point":"", "heading":"", "content":"Quy định", "page":1, "amendment_notes":[{"text":"Khoản này được sửa đổi, bổ sung."}]}])
            pending = db.amendment_review_items("pending")
            self.assertEqual(len(pending), 1)
            self.assertEqual(pending[0]["note_text"], "Khoản này được sửa đổi, bổ sung.")
            with self.assertRaises(ValueError):
                db.set_amendment_review(pending[0]["id"], "unknown")
            db.set_amendment_review(pending[0]["id"], "verified", "Luật số X, Điều Y")
            self.assertEqual(len(db.amendment_review_items("verified")), 1)
            self.assertEqual(len(db.amendment_review_items("pending")), 0)

    def test_provision_amendment_suggestion_and_verification(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Database(Path(folder) / "provision-amendments.db")
            target_id = db.add_document(
                {"title": "Nghị định 168/2024/NĐ-CP", "number": "168/2024/NĐ-CP"},
                "target.pdf",
                ["Nghị định 168/2024/NĐ-CP"],
            )
            db.insert_units(target_id, [{
                "chapter": "", "article": "Điều 5", "clause": "2", "point": "",
                "heading": "", "content": "Quy định mục tiêu", "page": 1,
                "unit_type": "clause",
            }])

            source_id = db.add_document(
                {"title": "Nghị định 238/2025/NĐ-CP", "number": "238/2025/NĐ-CP"},
                "source.pdf",
                ["Nghị định 238/2025/NĐ-CP\n168/2024/NĐ-CP"],
            )
            db.insert_units(source_id, [{
                "chapter": "", "article": "Điều 1", "clause": "", "point": "",
                "heading": "Sửa đổi, bổ sung Khoản 2 Điều 5",
                "content": "Điều 1. Sửa đổi, bổ sung Khoản 2 Điều 5",
                "page": 1, "unit_type": "article",
            }])

            inserted = db.suggest_provision_amendments(source_id)
            self.assertEqual(inserted, 1)
            pending = db.provision_amendment_items("pending")
            self.assertEqual(len(pending), 1)
            with self.assertRaises(ValueError):
                db.set_provision_amendment(pending[0]["id"], "verified")
            db.set_provision_amendment(
                pending[0]["id"], "verified",
                "238/2025/NĐ-CP, Điều 1", "2025-10-01", "Đã đối chiếu",
            )
            verified = db.provision_amendment_items("verified")
            self.assertEqual(len(verified), 1)
            self.assertEqual(verified[0]["effective_date"], "2025-10-01")
            self.assertEqual(verified[0]["reviewer_note"], "Đã đối chiếu")

    def test_provision_suggestions_include_clause_and_point_headings(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Database(Path(folder) / "nested-amendments.db")
            target_id = db.add_document(
                {"title": "Nghị định 168/2024/NĐ-CP", "number": "168/2024/NĐ-CP"},
                "target.pdf",
                ["Nghị định 168/2024/NĐ-CP"],
            )
            db.insert_units(target_id, [
                {
                    "chapter": "", "article": "Điều 32", "clause": "", "point": "",
                    "heading": "", "content": "Nội dung điều", "page": 1,
                    "unit_type": "article",
                },
                {
                    "chapter": "", "article": "Điều 32", "clause": "17", "point": "d",
                    "heading": "", "content": "Điểm bị bãi bỏ", "page": 1,
                    "unit_type": "point",
                },
            ])
            source_id = db.add_document(
                {"title": "Nghị định 238/2026/NĐ-CP", "number": "238/2026/NĐ-CP"},
                "source.pdf",
                ["Nghị định 238/2026/NĐ-CP\n168/2024/NĐ-CP"],
            )
            db.insert_units(source_id, [{
                "chapter": "", "article": "Điều 19", "clause": "17", "point": "",
                "heading": "", "content": "17. Bãi bỏ điểm d, điểm đ khoản 17 Điều 32.",
                "page": 1, "unit_type": "clause",
            }])

            inserted = db.suggest_provision_amendments(source_id)
            self.assertEqual(inserted, 1)
            item = db.provision_amendment_items("pending")[0]
            self.assertEqual(item["target_article"], "Điều 32")
            self.assertEqual(item["target_clause"], "17")
            self.assertEqual(item["target_point"], "d")
            self.assertEqual(item["action"], "repeals")

    def test_document_update_detection_and_verified_history(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Database(Path(folder) / "update-history.db")
            target_id = db.add_document(
                {"title": "Nghị định 168/2024/NĐ-CP", "number": "168/2024/NĐ-CP"},
                "target-update.pdf",
                ["Nghị định 168/2024/NĐ-CP"],
            )
            db.insert_units(target_id, [{
                "chapter": "", "article": "Điều 32", "clause": "17", "point": "d",
                "heading": "", "content": "Điểm quy định cũ", "page": 1,
                "unit_type": "point",
            }])
            source_id = db.add_document(
                {"title": "Nghị định 238/2026/NĐ-CP", "number": "238/2026/NĐ-CP"},
                "source-update.pdf",
                ["Nghị định 238/2026/NĐ-CP\n168/2024/NĐ-CP"],
            )
            db.insert_units(source_id, [{
                "chapter": "", "article": "Điều 19", "clause": "", "point": "",
                "heading": "", "content": "Điều 19. Bãi bỏ điểm d khoản 17 Điều 32.",
                "page": 1, "unit_type": "article",
            }])
            db.suggest_provision_amendments(source_id)

            report = db.detect_document_updates(source_id)
            self.assertEqual(report["target_count"], 1)
            self.assertEqual(report["link_count"], 1)
            self.assertEqual(report["targets"][0]["target_document_number"], "168/2024/NĐ-CP")

            item = db.provision_amendment_items("pending")[0]
            db.set_provision_amendment(
                item["id"], "verified",
                "238/2026/NĐ-CP", "2026-08-15", "Đã rà soát",
            )
            history = db.document_update_history(source_id)
            self.assertEqual(len(history), 1)
            self.assertEqual(history[0]["verified"], 1)
            updated_document = db.documents()
            target = next(document for document in updated_document if document["id"] == target_id)
            self.assertEqual(target["legal_status"], "partially_amended")
            self.assertEqual(target["status_source"], "238/2026/NĐ-CP")

    def test_recent_search_history_and_saved_results(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Database(Path(folder) / "history.db")
            db.add_search_history("đi ngược chiều", "all")
            db.add_search_history("nồng độ cồn", "phrase")
            recent = db.recent_searches(10)
            self.assertEqual(recent[0]["query"], "nồng độ cồn")
            self.assertEqual(len(recent), 2)

            did = db.add_document(
                {"title": "Văn bản thử", "number": "1/2026/NĐ-CP"},
                "saved.pdf",
                ["Nội dung thử"],
            )
            db.insert_units(did, [{
                "chapter": "", "article": "Điều 5", "clause": "2", "point": "",
                "heading": "", "content": "Nội dung quy định", "page": 1,
                "unit_type": "clause",
            }])
            unit = db.document_units(did)[0]
            row = {
                "document_id": did,
                "entity_id": unit["id"],
                "entity_type": "unit",
                "page_number": 1,
                "excerpt": "Nội dung quy định",
                "content": "Nội dung quy định",
            }
            saved = db.save_search_result(
                row,
                "Văn bản thử (1/2026/NĐ-CP), Điều 5, Khoản 2, trang PDF 1",
                "Đã lưu để xem lại",
            )
            self.assertEqual(saved, 1)
            self.assertEqual(db.save_search_result(
                row,
                "Văn bản thử (1/2026/NĐ-CP), Điều 5, Khoản 2, trang PDF 1",
            ), 0)
            saved_rows = db.saved_search_results()
            self.assertEqual(len(saved_rows), 1)
            self.assertEqual(saved_rows[0]["article"], "Điều 5")

if __name__ == "__main__": unittest.main()
