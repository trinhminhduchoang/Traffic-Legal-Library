import tempfile
import unittest
from pathlib import Path
from database.db_manager import Database
from core.pdf_processor import parse_legal_units

class StructureExplorerDataTests(unittest.TestCase):
    def test_document_units_preserve_article_clause_point_hierarchy(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Database(Path(folder) / "library.db")
            pages = ["CHƯƠNG I\nĐiều 1. Quy tắc chung\n1. Người tham gia giao thông phải chấp hành:\na) Tín hiệu đèn giao thông.\n2. Nội dung khác."]
            doc_id = db.add_document({"title": "Văn bản thử nghiệm"}, "sample.pdf", pages)
            document = db.documents()[0]
            page = db.document_pages_with_metadata(doc_id)[0]
            self.assertEqual(document["text_extraction_method"], "text_layer")
            self.assertEqual(document["ocr_page_count"], 0)
            self.assertEqual(page["source_method"], "text_layer")
            self.assertEqual(page["verification_status"], "not_required")
            units = parse_legal_units(pages)
            db.insert_units(doc_id, units)
            stored = db.document_units(doc_id)
            kinds = [row["unit_type"] for row in stored]
            self.assertEqual(kinds, ["article", "clause", "point", "clause"])
            point = next(row for row in stored if row["unit_type"] == "point")
            self.assertEqual(point["article"], "Điều 1")
            self.assertEqual(point["clause"], "1")
            self.assertEqual(point["point"], "a")
            self.assertEqual(point["title"], "Văn bản thử nghiệm")
            self.assertEqual(point["start_page"], 1)

if __name__ == "__main__":
    unittest.main()
