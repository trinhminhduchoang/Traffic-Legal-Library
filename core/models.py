"""Data models (Enumerations and Records) for TrafficLaw Library."""
from dataclasses import dataclass
from enum import Enum


class UnitType(str, Enum):
    """Hierarchical legal unit types."""
    ARTICLE = "article"
    CLAUSE = "clause"
    POINT = "point"


class VerificationStatus(str, Enum):
    """Review state for suggested links and amendments."""
    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"


class AmendmentAction(str, Enum):
    """Types of legal changes made by an amending decree."""
    AMENDS = "amends"
    REPLACES = "replaces"
    SUPPLEMENTS = "supplements"
    REPEALS = "repeals"


class DocumentStatus(str, Enum):
    """Overall legal validity status of a document."""
    UNKNOWN = "unknown"
    ACTIVE = "active"
    PARTIALLY_AMENDED = "partially_amended"
    REPLACED = "replaced"
    EXPIRED = "expired"


@dataclass
class DocumentRecord:
    """Structured record representing a legal document in the library."""
    id: int
    title: str
    document_number: str = ""
    effective_date: str = ""
    pdf_path: str = ""
    legal_status: str = DocumentStatus.UNKNOWN.value

    @classmethod
    def from_row(cls, row):
        return cls(
            id=row["id"],
            title=row["title"],
            document_number=row["document_number"] or "",
            effective_date=row["effective_date"] or "",
            pdf_path=row["pdf_path"] or "",
            legal_status=row["legal_status"] or DocumentStatus.UNKNOWN.value,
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
    amendment_status: str = "none"
    start_page: int = 1

    @classmethod
    def from_row(cls, row):
        return cls(
            id=row["id"],
            document_id=row["document_id"],
            article=row["article"] or "",
            clause=row["clause"] or "",
            point=row["point"] or "",
            heading=row["heading"] or "",
            content=row["content"] or "",
            unit_type=row["unit_type"] or UnitType.ARTICLE.value,
            amendment_status=row["amendment_status"] or "none",
            start_page=row["start_page"] or 1,
        )


@dataclass
class AmendmentLinkRecord:
    """Structured record linking an amending provision to an older provision."""
    id: int
    source_unit_id: int
    target_unit_id: int
    action: str
    status: str = VerificationStatus.PENDING.value
    evidence: str = ""
    source_reference: str = ""
    effective_date: str = ""

    @classmethod
    def from_row(cls, row):
        return cls(
            id=row["id"],
            source_unit_id=row["source_unit_id"],
            target_unit_id=row["target_unit_id"],
            action=row["action"],
            status=row["status"] or VerificationStatus.PENDING.value,
            evidence=row["evidence"] or "",
            source_reference=row["source_reference"] or "",
            effective_date=row["effective_date"] or "",
        )
