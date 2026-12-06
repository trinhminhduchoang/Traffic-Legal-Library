"""Data models (Enumerations and Records) for Traffic Legal Library."""
from dataclasses import dataclass
from enum import Enum


class UnitType(str, Enum):
    """Hierarchical legal unit types."""
    ARTICLE = "article"
    CLAUSE = "clause"
    POINT = "point"


@dataclass
class DocumentRecord:
    """Structured record representing a legal document in the library."""
    id: int
    title: str
    document_number: str = ""
    effective_date: str = ""
    source_path: str = ""

    @classmethod
    def from_row(cls, row):
        """Create a DocumentRecord instance from a dictionary row."""
        return cls(
            id=row["id"],
            title=row["title"],
            document_number=row.get("document_number") or "",
            effective_date=row.get("effective_date") or "",
            source_path=row.get("source_path") or row.get("pdf_path") or "",
        )


@dataclass
class LegalUnitRecord:
    """Structured record representing an Article, Clause, or Point."""
    id: int
    document_id: int
    article: str
    clause: str
    point: str
    heading: str
    content: str
    unit_type: str = UnitType.ARTICLE.value
    start_page: int = 1

    @classmethod
    def from_row(cls, row):
        """Create a DocumentRecord instance from a dictionary row."""
        return cls(
            id=row["id"],
            document_id=row["document_id"],
            article=row.get("article") or "",
            clause=row.get("clause") or "",
            point=row.get("point") or "",
            heading=row.get("heading") or "",
            content=row.get("content") or "",
            unit_type=row.get("unit_type") or UnitType.ARTICLE.value,
            start_page=row.get("start_page") or 1,
        )
