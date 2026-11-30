import unittest
import os
import tempfile
from pathlib import Path
import pymupdf
from PIL import Image
from core.pdf_processor import parse_legal_units, extract_pdf
from core.topic_classifier import classify_units

class ParserTests(unittest.TestCase):
    def test_extract_pdf_accepts_selectable_text(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "text.pdf"
            with pymupdf.open() as document:
                page = document.new_page()
                page.insert_text((72, 72), "This is a searchable legal document with enough selectable text for reliable local analysis and full-text search.")
                document.save(path)
            pages = extract_pdf(path)
            self.assertIn("searchable legal document", pages[0])

    def test_extract_pdf_rejects_scan_with_only_signature_text(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "scan.pdf"
            image_path = Path(folder) / "scan.png"
            Image.new("RGB", (800, 1100), "white").save(image_path)
            with pymupdf.open() as document:
                for page_number in range(4):
                    page = document.new_page(width=600, height=825)
                    page.insert_image(page.rect, filename=str(image_path))
                    if page_number == 0:
                        page.insert_text((20, 30), "Ky so dien tu")
                document.save(path)
            with self.assertRaisesRegex(ValueError, "PDF scan"):
                extract_pdf(path)

    def test_nested_structure_and_page_span(self):
        pages=["CHƯƠNG II\nĐiều 8. Xử phạt hành vi vi phạm\n1. Người điều khiển xe:\na) Không chấp hành đèn tín hiệu;\nb) Đi ngược chiều.\n2. Hành vi khác.",
               "c) Nội dung tiếp theo của khoản 2."]
        units=parse_legal_units(pages)
        self.assertTrue(any(u["unit_type"]=="point" and u["point"]=="a" for u in units))
        self.assertTrue(any(u["unit_type"]=="point" and u["point"]=="c" and u["page"]==2 for u in units))
        self.assertTrue(any(u["clause"]=="2" and u["unit_type"]=="clause" for u in units))

    def test_flattened_superscript_clause_footnote(self):
        pages=["Điều 10. Quy tắc chung\n1. First clause.\n3.8 Khi chở trẻ em dưới 10 tuổi...\n\n8 Khoản này được sửa đổi, bổ sung theo Luật số 118/2025/QH15."]
        units,report=parse_legal_units(pages,return_report=True)
        target=next(u for u in units if u["clause"]=="3")
        self.assertEqual(target["footnote_refs"],["8"])
        self.assertIn("3.8 Khi chở trẻ em",target["content"])
        self.assertEqual(target["amendment_status"],"note_detected_unverified")
        self.assertIn("Luật số 118/2025/QH15",target["amendment_notes"][0]["text"])
        self.assertEqual(report["footnote_references_linked"],1)

    def test_footnote_is_not_mixed_into_legal_text(self):
        units=parse_legal_units(["Điều 11. Signals\n4.8 Traffic lights:\nc) Red means stop.\n8 Khoản này được sửa đổi, bổ sung theo quy định..."])
        target=next(u for u in units if u["clause"]=="4")
        self.assertNotIn("Khoản này được sửa đổi",target["content"])
        self.assertTrue(target["amendment_notes"])


    def test_one_unit_can_link_to_multiple_topics(self):
        units=[{"heading":"","content":"Tín hiệu đèn đỏ và hành vi đi ngược chiều.","topics":[]}]
        topics=[{"id":1,"name":"Red-light violations"},{"id":2,"name":"Wrong-way driving"}]
        classified=classify_units(units,topics)
        self.assertEqual(set(classified[0]["topics"]),{1,2})

    def test_exception_not_misclassified_as_wrong_way_violation(self):
        units=[{"heading":"", "content":"Xe ưu tiên được phép đi vào đường ngược chiều trong trường hợp khẩn cấp."}]
        topics=[{"id":1,"name":"Wrong-way driving"}]
        classified=classify_units(units,topics)
        self.assertEqual(classified[0]["topics"],[])
        self.assertEqual(classified[0]["legal_role"],"Exception / permission")

    def test_speed_limit_synonyms(self):
        units=[{"heading":"", "content":"Người lái xe phải chấp hành quy định về tốc độ."}]
        topics=[{"id":1,"name":"Speed limits"}]
        self.assertEqual(classify_units(units,topics)[0]["topics"],[1])

    def test_avoiding_oncoming_vehicle_is_not_wrong_way_driving(self):
        units=[{"heading":"", "content":"Phải giảm tốc độ khi tránh xe đi ngược chiều."}]
        topics=[{"id":1,"name":"Wrong-way driving"}]
        self.assertEqual(classify_units(units,topics)[0]["topics"],[])

    def test_actual_uploaded_pdf_page_10(self):
        pdf_value=os.environ.get('TRAFFICLAW_TEST_PDF')
        if not pdf_value: self.skipTest('Set TRAFFICLAW_TEST_PDF to run the reference-PDF integration test')
        pdf=Path(pdf_value)
        if not pdf.exists(): self.skipTest('The configured reference PDF was not found')
        pages=extract_pdf(pdf)
        units,report=parse_legal_units(pages,return_report=True)
        target=next(u for u in units if u["article"]=="Điều 10" and u["clause"]=="3")
        self.assertIn('3.8 Khi chở trẻ em',target['content'])
        self.assertIn('8',target['footnote_refs'])
        self.assertTrue(target['amendment_notes'])
        self.assertGreater(report['articles'],0)

if __name__=='__main__': unittest.main()
