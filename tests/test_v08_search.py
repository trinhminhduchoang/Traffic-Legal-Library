import os
import tempfile
import unittest
from pathlib import Path

from database.db_manager import Database
from core.pdf_processor import extract_pdf, parse_legal_units
from core.simple_query import resolve_simple_query


class AdvancedLegalSearchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.temp.name) / "search.db")
        self.doc_id = self.db.add_document(
            {"title": "Văn bản thử nghiệm về giao thông", "number": "01/2026/VBHN"},
            "source.pdf",
            [
                "Điều 11. Chấp hành báo hiệu đường bộ. Khoản 4 quy định tín hiệu đèn đỏ.",
                "Nội dung trang này có một đoạn chưa được parser nhận diện: vận tải thủy nội địa.",
            ],
        )
        self.red_topic = next(t["id"] for t in self.db.topics() if t["name"] == "Red-light violations")
        self.speed_topic = next(t["id"] for t in self.db.topics() if t["name"] == "Speed limits")
        self.db.insert_units(self.doc_id, [
            {
                "chapter": "Chương II", "article": "Điều 11", "clause": "4", "point": "c",
                "heading": "Chấp hành báo hiệu đường bộ", "content": "c) Tín hiệu đèn màu đỏ là cấm đi.",
                "page": 1, "end_page": 1, "unit_type": "point", "legal_role": "Prohibition",
                "topics": [self.red_topic],
            },
            {
                "chapter": "Chương III", "article": "Điều 12", "clause": "1", "point": "",
                "heading": "Tốc độ và khoảng cách", "content": "Người lái xe phải chấp hành tốc độ tối đa và giữ khoảng cách an toàn.",
                "page": 2, "end_page": 2, "unit_type": "clause", "legal_role": "Obligation",
                "topics": [self.speed_topic],
            },
        ])

    def tearDown(self):
        self.temp.cleanup()

    def test_all_terms_match_vietnamese_content(self):
        results = self.db.search_advanced("tín hiệu đèn đỏ", "all")
        self.assertTrue(results)
        self.assertEqual(results[0]["article"], "Điều 11")
        self.assertTrue(callable(results[0].get))

    def test_search_works_without_vietnamese_diacritics(self):
        results = self.db.search_advanced("tin hieu den do", "all")
        self.assertTrue(results)
        self.assertEqual(results[0]["article"], "Điều 11")

    def test_exact_phrase_mode(self):
        results = self.db.search_advanced("đèn màu đỏ là cấm đi", "phrase")
        self.assertTrue(results)
        self.assertEqual(results[0]["point"], "c")

    def test_any_word_mode(self):
        results = self.db.search_advanced("đèn khoảng cách", "any")
        self.assertGreaterEqual(len(results), 2)

    def test_explicit_legal_reference(self):
        results = self.db.search_advanced("Điều 11 khoản 4 điểm c")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["page_number"], 1)

    def test_compact_legal_reference(self):
        results = self.db.search_advanced("Điều 11(4)(c)")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["point"], "c")

    def test_simple_citizen_query_resolves_to_search_scenario(self):
        scenario = resolve_simple_query("Tôi vừa đi sai chiều")
        self.assertEqual(scenario["topic"], "Wrong-way driving")
        self.assertEqual(scenario["search_query"], "đi ngược chiều")

    def test_simple_query_does_not_treat_unrelated_text_as_scenario(self):
        scenario = resolve_simple_query("Cầu chui nào được phép?")
        self.assertIsNone(scenario)

    def test_topic_filter_requires_verified_link_by_default(self):
        results = self.db.search_advanced("", topic_id=self.red_topic)
        self.assertEqual(results, [])
        pending_unit = next(item["unit_id"] for item in self.db.topic_review_items("pending")
                            if item["topic_name"] == "Red-light violations")
        self.db.set_topic_review(pending_unit, self.red_topic, "verified", "Đã đối chiếu")
        results = self.db.search_advanced("", topic_id=self.red_topic)
        self.assertEqual(len(results), 1)

    def test_topic_filter_can_include_suggestions_when_explicitly_enabled(self):
        results = self.db.search_advanced("", topic_id=self.speed_topic, include_suggested=True)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["article"], "Điều 12")

    def test_unit_type_and_role_filters(self):
        results = self.db.search_advanced("", unit_type="clause", legal_role="Obligation")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["article"], "Điều 12")

    def test_page_fallback_finds_text_outside_parsed_units(self):
        results = self.db.search_advanced("vận tải thủy nội địa")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["entity_type"], "page")
        self.assertEqual(results[0]["page_number"], 2)

    def test_document_filter(self):
        results = self.db.search_advanced("đèn đỏ", document_id=self.doc_id)
        self.assertEqual(len(results), 1)

    def test_search_result_includes_effective_status_and_citation_fields(self):
        self.db.set_document_legal_status(
            self.doc_id, "in_force",
            "Cơ sở dữ liệu văn bản pháp luật", "2026-11-23",
        )
        with self.db.session() as con:
            con.execute(
                "UPDATE documents SET effective_date=?,issue_date=? WHERE id=?",
                ("2026-01-01", "2025-12-31", self.doc_id),
            )
        results = self.db.search_advanced("đèn đỏ")
        self.assertEqual(results[0]["effective_date"], "2026-01-01")
        self.assertEqual(results[0]["issue_date"], "2025-12-31")
        self.assertEqual(results[0]["legal_status"], "in_force")
        self.assertEqual(results[0]["status_source"], "Cơ sở dữ liệu văn bản pháp luật")
        self.assertEqual(results[0]["status_checked_at"], "2026-11-23")

    def test_existing_database_rebuilds_a_missing_search_index(self):
        db_path = Path(self.temp.name) / "search.db"
        with self.db.session() as con:
            con.execute("DROP TABLE legal_search_fts")
        upgraded = Database(db_path)
        results = upgraded.search_advanced("tín hiệu đèn đỏ")
        self.assertTrue(results)
        self.assertEqual(results[0]["article"], "Điều 11")

    def test_non_fts_fallback_keeps_vietnamese_search_modes(self):
        self.db.fts5_available = False
        results = self.db.search_advanced("tin hieu den do", "all")
        self.assertTrue(results)
        self.assertEqual(results[0]["article"], "Điều 11")
        any_results = self.db.search_advanced("đèn khoảng cách", "any")
        self.assertGreaterEqual(len(any_results), 2)

    def test_reference_pdf_can_be_imported_and_searched(self):
        pdf_value = os.environ.get("TRAFFICLAW_TEST_PDF")
        if not pdf_value:
            self.skipTest("Set TRAFFICLAW_TEST_PDF to run the reference-PDF search integration test")
        pdf = Path(pdf_value)
        if not pdf.exists():
            self.skipTest("The configured reference PDF was not found")
        pages = extract_pdf(pdf)
        units = parse_legal_units(pages)
        did = self.db.add_document({"title": "PDF tham chiếu", "number": "55/VBHN-VPQH"}, str(pdf), pages)
        self.db.insert_units(did, units)
        results = self.db.search_advanced("Điều 11 khoản 4 điểm c")
        self.assertTrue(results)
        self.assertEqual(results[0]["page_number"], 11)
        self.assertEqual(results[0]["point"], "c")


if __name__ == "__main__":
    unittest.main()
