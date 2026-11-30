import tempfile
import unittest
from pathlib import Path

from core.models import (
    AmendmentAction,
    AmendmentLinkRecord,
    DocumentRecord,
    DocumentStatus,
    LegalUnitRecord,
    UnitType,
    VerificationStatus,
)
from database.db_manager import Database


class AmendmentUpdateTests(unittest.TestCase):
    def test_models_enums_and_records(self):
        self.assertEqual(UnitType.ARTICLE.value, "article")
        self.assertEqual(VerificationStatus.VERIFIED.value, "verified")
        self.assertEqual(AmendmentAction.AMENDS.value, "amends")
        self.assertEqual(DocumentStatus.PARTIALLY_AMENDED.value, "partially_amended")

        doc = DocumentRecord(id=1, title="Nghị định 168", document_number="168/2024/NĐ-CP")
        unit = LegalUnitRecord(
            id=10, document_id=1, article="Điều 6", clause="3", point="m",
            heading="", content="Quy định gốc", unit_type=UnitType.POINT.value,
        )
        link = AmendmentLinkRecord(id=5, source_unit_id=20, target_unit_id=10, action=AmendmentAction.AMENDS.value)
        self.assertEqual(doc.legal_status, "unknown")
        self.assertEqual(unit.amendment_status, "none")
        self.assertEqual(link.status, "pending")

    def test_child_clause_inherits_parent_article_and_updates_unit_status(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Database(Path(folder) / "updates.db")
            old_id = db.add_document(
                {"title": "Nghị định 168/2024/NĐ-CP", "number": "168/2024/NĐ-CP"},
                "old.pdf",
                ["Nghị định 168/2024/NĐ-CP"],
            )
            db.insert_units(old_id, [
                {
                    "chapter": "", "article": "Điều 6", "clause": "", "point": "",
                    "heading": "Xử phạt", "content": "Điều 6. Xử phạt", "page": 1, "unit_type": "article",
                },
                {
                    "chapter": "", "article": "Điều 6", "clause": "3", "point": "m",
                    "heading": "", "content": "m) Quy định cũ về chở trẻ em.", "page": 1, "unit_type": "point",
                },
            ])

            new_id = db.add_document(
                {"title": "Nghị định 238/2026/NĐ-CP", "number": "238/2026/NĐ-CP"},
                "new.pdf",
                ["Nghị định 238/2026/NĐ-CP\n168/2024/NĐ-CP"],
            )
            db.insert_units(new_id, [
                {
                    "chapter": "", "article": "Điều 2", "clause": "", "point": "",
                    "heading": "Sửa đổi, bổ sung một số điểm, khoản của Điều 6",
                    "content": "Điều 2. Sửa đổi, bổ sung một số điểm, khoản của Điều 6",
                    "page": 1, "unit_type": "article",
                },
                {
                    "chapter": "", "article": "Điều 2", "clause": "2", "point": "",
                    "heading": "",
                    "content": "2. Sửa đổi, bổ sung điểm m khoản 3 như sau:\n\"m) Quy định mới về chở trẻ em.\"",
                    "page": 1, "unit_type": "clause",
                },
            ])

            inserted = db.suggest_provision_amendments(new_id)
            self.assertEqual(inserted, 2)

            items = db.provision_amendment_items("pending")
            point_link = next(item for item in items if item["target_point"] == "m")
            self.assertEqual(point_link["target_article"], "Điều 6")
            self.assertEqual(point_link["target_clause"], "3")

            db.set_provision_amendment(point_link["id"], "verified", "238/2026/NĐ-CP, Điều 2", "2026-07-01")
            target_unit = db.get_unit(point_link["target_unit_id"])
            self.assertEqual(target_unit["amendment_status"], "amended")

            unit_amends = db.unit_amendments(point_link["target_unit_id"], verified_only=True)
            self.assertEqual(len(unit_amends), 1)
            self.assertIn("Quy định mới về chở trẻ em", unit_amends[0]["source_content"])

            # Resetting to pending clears unit amendment_status when no verified links remain.
            db.set_provision_amendment(point_link["id"], "pending")
            self.assertEqual(db.get_unit(point_link["target_unit_id"])["amendment_status"], "none")


if __name__ == "__main__":
    unittest.main()
