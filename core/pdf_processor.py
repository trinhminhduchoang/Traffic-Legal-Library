"""Pure-Python text reader and structural parser for Vietnamese legal documents."""
from datetime import date
from pathlib import Path
import re

from core.simple_query import normalize_text

CHAPTER_RE = re.compile(r"^(?:CHƯƠNG|CHUONG)\s+([IVXLCDM0-9]+)\b", re.I)
ARTICLE_RE = re.compile(r"^(?:Điều|Dieu)\s+(\d+[a-zA-Z]?)\s*[.:]?\s*(.*)$", re.I)
CLAUSE_FOOTNOTE_RE = re.compile(r"^(\d{1,3})[.)](\d{1,3})\s+(.+)$")
CLAUSE_RE = re.compile(r"^(\d{1,3})\s*[.,)]\s+(.+)$")
POINT_FOOTNOTE_RE = re.compile(r"^([a-zđ])[.)](\d{1,3})\s+(.+)$", re.I)
POINT_RE = re.compile(r"^([a-zđ])\s*[.,)]\s+(.+)$", re.I)
FOOTNOTE_RE = re.compile(r"^(\d{1,3})\s+(.+)$")
PAGE_MARKER_RE = re.compile(r"^\s*(?:===|---)\s*(?:TRANG|PAGE)\s+\d+\s*(?:===|---)\s*$", re.I | re.M)
DOCUMENT_NUMBER_RE = re.compile(r"(?<!\d)(\d{1,4})\s*/\s*(\d{4})\s*/\s*n\s*d?\s*-?\s*cp\b", re.I)
AMENDMENT_HINT_RE = re.compile(
    r"được\s+(?:sửa\s+đổi|bổ\s+sung|bãi\s+bỏ|thay\s+thế)|"
    r"sửa\s+đổi,?\s+bổ\s+sung|có\s+hiệu\s+lực\s+kể\s+từ|"
    r"được\s+bãi\s+bỏ|được\s+thay\s+thế",
    re.I,
)


def extract_document_number(text):
    """Extract canonical decree identifier (e.g., 168/2024/NĐ-CP) from text."""
    match = DOCUMENT_NUMBER_RE.search(normalize_text(text))
    if not match:
        return ""
    return f"{int(match.group(1))}/{match.group(2)}/NĐ-CP"


def extract_effective_date(text):
    """Extract the effective date declared in a decree when present."""
    match = re.search(
        r"nghi dinh nay co hieu luc thi hanh tu ngay\s+(\d{1,2})\s+thang\s+(\d{1,2})\s+nam\s+(\d{4})",
        normalize_text(text),
    )
    if not match:
        return ""
    day, month, year = (int(value) for value in match.groups())
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return ""


def extract_text_file(path):
    """Read a UTF-8 text document and split it into page strings cleanly."""
    file_path = Path(path)
    raw_text = None
    for encoding in ("utf-8-sig", "utf-8", "utf-16", "cp1258"):
        try:
            raw_text = file_path.read_text(encoding=encoding)
            break
        except UnicodeDecodeError:
            continue
    if raw_text is None:
        raise ValueError("Không đọc được mã chữ của tệp văn bản. Hãy lưu tệp ở định dạng UTF-8 (.txt).")

    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    matches = list(PAGE_MARKER_RE.finditer(normalized))
    if matches:
        pages = []
        leading = normalized[: matches[0].start()].strip()
        if leading:
            pages.append(leading)
        for index, match in enumerate(matches):
            start = match.end()
            end = matches[index + 1].start() if index + 1 < len(matches) else len(normalized)
            pages.append(normalized[start:end].strip())
    elif "\f" in normalized:
        pages = [part.strip() for part in normalized.split("\f")]
        while pages and not pages[-1]:
            pages.pop()
    else:
        stripped = normalized.strip()
        pages = [stripped] if stripped else []

    if not any(pages):
        raise ValueError("Tệp văn bản không có nội dung.")
    return pages


def _is_amendment_footnote(line):
    match = FOOTNOTE_RE.match(line)
    return bool(match and AMENDMENT_HINT_RE.search(match.group(2)))


def parse_legal_units(pages, return_report=False):
    """Parse Chapter -> Article -> Clause -> Point units while keeping exact source text."""
    units = []
    chapter = article = article_title = clause = point = ""
    buffer = []
    start_page = end_page = 1
    current_type = "article"
    active_note = None
    report = {"pages_processed": len(pages), "chapters": 0, "articles": 0, "clauses": 0, "points": 0}

    def flush():
        nonlocal buffer
        content = "\n".join(buffer).strip()
        if content:
            units.append({
                "chapter": chapter,
                "article": article,
                "clause": clause,
                "point": point,
                "heading": article_title,
                "content": content,
                "page": start_page,
                "end_page": end_page,
                "unit_type": current_type,
            })
        buffer = []

    def begin(kind, page_no, line, new_clause=None, new_point=None):
        nonlocal start_page, end_page, current_type, clause, point
        current_type = kind
        start_page = end_page = page_no
        if new_clause is not None:
            clause = new_clause
        if new_point is not None:
            point = new_point
        buffer.append(line)

    for page_no, page_text in enumerate(pages, 1):
        active_note = None
        for raw in page_text.splitlines():
            line = raw.strip()
            if not line:
                continue
            detect_line = re.sub(r"^[|_·.,;:—-]+\s*(?=[0-9a-zA-ZđĐ])", "", line)
            if detect_line == str(page_no):
                continue

            # Keep footnote annotations out of the main provision body.
            if _is_amendment_footnote(detect_line):
                active_note = True
                continue
            if active_note and not CHAPTER_RE.match(detect_line) and not ARTICLE_RE.match(detect_line):
                if not CLAUSE_RE.match(detect_line) and not POINT_RE.match(detect_line):
                    continue
                active_note = None

            m_ch = CHAPTER_RE.match(detect_line)
            m_art = ARTICLE_RE.match(detect_line)
            m_cf = CLAUSE_FOOTNOTE_RE.match(detect_line)
            m_c = CLAUSE_RE.match(detect_line)
            m_pf = POINT_FOOTNOTE_RE.match(detect_line)
            m_p = POINT_RE.match(detect_line)

            if m_ch:
                flush()
                chapter = line
                article = article_title = clause = point = ""
                report["chapters"] += 1
                continue
            if m_art:
                flush()
                article = f"Điều {m_art.group(1)}"
                article_title = m_art.group(2).strip()
                clause = point = ""
                begin("article", page_no, line)
                report["articles"] += 1
                continue
            if article and m_cf:
                flush()
                begin("clause", page_no, line, new_clause=m_cf.group(1), new_point="")
                report["clauses"] += 1
                continue
            if article and m_c:
                flush()
                begin("clause", page_no, line, new_clause=m_c.group(1), new_point="")
                report["clauses"] += 1
                continue
            if article and clause and m_pf:
                flush()
                begin("point", page_no, line, new_point=m_pf.group(1).lower())
                report["points"] += 1
                continue
            if article and clause and m_p:
                flush()
                begin("point", page_no, line, new_point=m_p.group(1).lower())
                report["points"] += 1
                continue

            if buffer:
                buffer.append(line)
                end_page = page_no
            elif article:
                begin("article", page_no, line)

    flush()
    report["units_total"] = len(units)
    return (units, report) if return_report else units
